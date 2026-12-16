"""Load NYC yellow-taxi trips into Neo4j as a location graph.

Graph model
-----------
(:Location {name: <TLC taxi-zone id>})
    -[:TRIP {distance, fare, pickup_dt, dropoff_dt}]->
(:Location {name: <TLC taxi-zone id>})

Every trip is its own relationship, so parallel edges between two zones are kept.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import pandas as pd
import pyarrow.parquet as pq
from neo4j import GraphDatabase

# TLC taxi-zone IDs that make up the Bronx.
BRONX_ZONES = [
    3, 18, 20, 31, 32, 46, 47, 51, 58, 59, 60, 69, 78, 81, 94, 119, 126, 136,
    147, 159, 167, 168, 169, 174, 182, 183, 184, 185, 199, 200, 208, 212, 213,
    220, 235, 240, 241, 242, 247, 248, 250, 254, 259,
]

PICKUP_TS = "tpep_pickup_datetime"
DROPOFF_TS = "tpep_dropoff_datetime"
COLUMNS = [PICKUP_TS, DROPOFF_TS, "PULocationID", "DOLocationID", "trip_distance", "fare_amount"]

CONSTRAINT_QUERY = """
CREATE CONSTRAINT location_name IF NOT EXISTS
FOR (l:Location) REQUIRE l.name IS UNIQUE
"""

# Doubled braces are literal braces for str.format.
LOAD_QUERY = """
LOAD CSV WITH HEADERS FROM 'file:///{csv_file}' AS row
MERGE (pickup:Location {{name: toInteger(row.PULocationID)}})
MERGE (dropoff:Location {{name: toInteger(row.DOLocationID)}})
CREATE (pickup)-[:TRIP {{
    distance: toFloat(row.trip_distance),
    fare: toFloat(row.fare_amount),
    pickup_dt: datetime(row.tpep_pickup_datetime),
    dropoff_dt: datetime(row.tpep_dropoff_datetime)
}}]->(dropoff)
"""


def prepare_trips(
    trips: pd.DataFrame,
    zones: list[int] = BRONX_ZONES,
    min_distance: float = 0.1,
    min_fare: float = 2.5,
) -> pd.DataFrame:
    """Keep trips that start and end inside ``zones`` and drop obvious noise.

    Trips with a near-zero distance or a tiny fare are removed as data-quality
    artefacts (cancelled rides, meter glitches). Timestamps are rendered in the
    ISO-8601 form that Cypher's ``datetime()`` parses.
    """
    trips = trips[COLUMNS]
    inside = trips["PULocationID"].isin(zones) & trips["DOLocationID"].isin(zones)
    trips = trips[inside]
    trips = trips[(trips["trip_distance"] > min_distance) & (trips["fare_amount"] > min_fare)]
    trips = trips.copy()
    for column in (PICKUP_TS, DROPOFF_TS):
        trips[column] = pd.to_datetime(trips[column]).dt.strftime("%Y-%m-%dT%H:%M:%S")
    return trips


class GraphLoader:
    """Writes prepared trips into Neo4j with a single bulk ``LOAD CSV``."""

    def __init__(self, uri: str, user: str, password: str):
        self.driver = GraphDatabase.driver(uri, auth=(user, password), encrypted=False)
        try:
            self.driver.verify_connectivity()
        except Exception:
            self.driver.close()
            raise

    def close(self) -> None:
        self.driver.close()

    def __enter__(self) -> "GraphLoader":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def load_parquet(self, parquet_path: str, import_dir: str, reset: bool = False) -> None:
        """Filter ``parquet_path``, stage it as CSV in Neo4j's import folder, then load it."""
        trips = prepare_trips(pq.read_table(parquet_path).to_pandas())

        csv_name = os.path.splitext(os.path.basename(parquet_path))[0] + ".csv"
        csv_path = os.path.join(import_dir, csv_name)
        trips.to_csv(csv_path, index=False)
        print(f"Staged {len(trips):,} trips at {csv_path}")

        with self.driver.session() as session:
            if reset:
                session.run("MATCH (n) DETACH DELETE n").consume()
                print("Existing graph cleared")
            else:
                existing = session.run("MATCH ()-[t:TRIP]->() RETURN count(t) AS n").single()["n"]
                if existing:
                    print(f"Graph already holds {existing:,} trips; skipping load (use --reset to reload)")
                    return

            session.run(CONSTRAINT_QUERY).consume()
            summary = session.run(LOAD_QUERY.format(csv_file=csv_name)).consume()
            counters = summary.counters
            print(f"Created {counters.nodes_created:,} locations and "
                  f"{counters.relationships_created:,} trips")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load NYC taxi trips into Neo4j as a graph.")
    parser.add_argument("--parquet", required=True, help="Path to a TLC yellow-taxi parquet file")
    parser.add_argument("--import-dir", default=os.getenv("NEO4J_IMPORT_DIR", "/var/lib/neo4j/import"),
                        help="Neo4j import directory (default: /var/lib/neo4j/import)")
    parser.add_argument("--uri", default=os.getenv("NEO4J_URI", "neo4j://localhost:7687"))
    parser.add_argument("--user", default=os.getenv("NEO4J_USER", "neo4j"))
    parser.add_argument("--attempts", type=int, default=10, help="Connection attempts before giving up")
    parser.add_argument("--retry-delay", type=int, default=10, help="Seconds between attempts")
    parser.add_argument("--reset", action="store_true", help="Delete the existing graph before loading")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    password = os.environ["NEO4J_PASSWORD"]

    for attempt in range(1, args.attempts + 1):
        try:
            print(f"Attempt {attempt}/{args.attempts}: connecting to {args.uri}")
            with GraphLoader(args.uri, args.user, password) as loader:
                loader.load_parquet(args.parquet, args.import_dir, reset=args.reset)
            print("Done.")
            return 0
        except Exception as exc:  # noqa: BLE001 - retry on any startup failure
            print(f"Attempt {attempt} failed: {exc}", file=sys.stderr)
            if attempt < args.attempts:
                time.sleep(args.retry_delay)

    print("Giving up: the graph could not be loaded.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
