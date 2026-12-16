# NYC Taxi Graph Analytics

[![CI](https://github.com/pavithran-boopathi/nyc-taxi-graph-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/pavithran-boopathi/nyc-taxi-graph-analytics/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Neo4j](https://img.shields.io/badge/Neo4j-2025.08-018bff)
![License](https://img.shields.io/badge/license-MIT-green)

Turn a month of NYC yellow-taxi trips into a graph database, then answer network questions that are awkward in SQL: *what is the fewest-hop route between two zones*, and *which zones are the most central to the trip network*?

The project ships as a single Docker image: Neo4j, the Graph Data Science (GDS) plugin and the loaded graph are all baked in, so one `docker run` gives you a queryable graph.

## What it does

- **Ingests** TLC trip records (Parquet), cleans them with pandas and bulk-loads them into Neo4j.
- **Models** each taxi zone as a `Location` node and each trip as a `TRIP` relationship carrying distance, fare and timestamps.
- **Analyses** the graph with GDS:
  - **Breadth-first search**: the fewest-hop route between two zones.
  - **PageRank**: the most and least central zones, unweighted or weighted by trip distance or fare.

## Architecture

```mermaid
flowchart LR
    A[TLC Parquet<br/>yellow_tripdata_2022-03] --> B[pandas<br/>filter + clean]
    B --> C[CSV staged in<br/>Neo4j import dir]
    C --> D[(Neo4j<br/>LOAD CSV)]
    D --> E[GDS projection]
    E --> F[BFS]
    E --> G[PageRank]
    F --> H[CLI]
    G --> H
```

### Graph model

```
(:Location {name: <TLC zone id>}) -[:TRIP {distance, fare, pickup_dt, dropoff_dt}]-> (:Location)
```

Each trip is its own relationship, so repeated trips between the same two zones are preserved and PageRank can weight them.

## Quick start

Requires Docker.

```bash
git clone https://github.com/pavithran-boopathi/nyc-taxi-graph-analytics.git
cd nyc-taxi-graph-analytics

# Build the image (downloads the data and loads the graph at build time)
docker build -t taxi-graph .

# Start Neo4j
docker run -d --name taxi-graph -p 7474:7474 -p 7687:7687 taxi-graph
```

Give Neo4j about 30 seconds to start, then open the browser UI at <http://localhost:7474> (user `neo4j`, password `taxigraph`).

### Run the analytics

```bash
# Fewest-hop route between two zones
docker exec taxi-graph python3 -m taxi_graph.cli bfs --start 159 --target 247

# Most / least central zones, weighted by trip distance
docker exec taxi-graph python3 -m taxi_graph.cli pagerank --iterations 20 --weight distance

# Unweighted PageRank
docker exec taxi-graph python3 -m taxi_graph.cli pagerank
```

Or call it from Python:

```python
from taxi_graph.analytics import GraphAnalytics

with GraphAnalytics("neo4j://localhost:7687", "neo4j", "taxigraph") as g:
    print(g.bfs(159, 247))
    print(g.pagerank(max_iterations=20, weight_property="distance"))
```

### Explore it yourself

In the Neo4j browser:

```cypher
// Busiest pickup zones
MATCH (l:Location)-[t:TRIP]->()
RETURN l.name AS zone, count(t) AS trips
ORDER BY trips DESC LIMIT 10
```

## Design decisions

- **Bulk `LOAD CSV` instead of row-by-row inserts.** Trips are written to CSV and loaded in a single transaction, which is far faster than one write per trip.
- **Unique constraint on `Location.name`.** It backs the `MERGE` lookups and guarantees one node per zone.
- **Temporary GDS projections.** Every analytics call projects the graph, runs, and drops the projection in a `finally` block, so repeated runs never leave state behind or fail on a leftover graph.
- **Data baked into the image.** The graph is loaded and checkpointed at build time, so containers start with data ready.
- **Idempotent loader.** Running the loader on a populated graph skips the load; use `--reset` to rebuild. The loader also exits non-zero when it can't load, so a failed load fails the Docker build instead of silently producing an empty database.
- **Data cleaning.** Trips are limited to the Bronx zone set and trips with a distance of 0.1 miles or less, or a fare of $2.50 or less, are dropped as likely cancelled rides or meter noise. Thresholds are parameters of `prepare_trips`.

## Project structure

```
.
├── Dockerfile                 # Neo4j + GDS + app, graph loaded at build time
├── docker/load_graph.sh       # build-time loader: start, load, checkpoint, stop
├── requirements.txt
├── src/taxi_graph/
│   ├── loader.py              # Parquet -> cleaned CSV -> Neo4j
│   ├── analytics.py           # BFS and PageRank via GDS
│   └── cli.py                 # command-line interface
├── tests/                     # unit tests for the cleaning logic
└── .github/workflows/ci.yml   # runs the tests on every push
```

## Tests

```bash
pip install -r requirements.txt pytest
pytest
```

The unit tests cover the trip-cleaning logic. The Neo4j and GDS queries are exercised by running the container as shown above.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `NEO4J_PASSWORD` | `taxigraph` (build arg) | Neo4j password. Build with `--build-arg NEO4J_PASSWORD=...` to change it. |
| `NEO4J_URI` | `neo4j://localhost:7687` | Bolt endpoint |
| `NEO4J_USER` | `neo4j` | Neo4j user |

The default password is for local demos only. Don't expose the container's ports to an untrusted network without changing it.

## Data

[NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), yellow taxi, March 2022. The Parquet file is downloaded during the Docker build and is not stored in this repository.

## License

MIT, see [LICENSE](LICENSE).
