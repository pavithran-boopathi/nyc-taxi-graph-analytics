"""Command-line entry point: ``python -m taxi_graph.cli {bfs,pagerank} ...``"""

from __future__ import annotations

import argparse
import os
import sys

from taxi_graph.analytics import GraphAnalytics


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="taxi_graph", description="Run graph analytics on the taxi-trip graph.")
    parser.add_argument("--uri", default=os.getenv("NEO4J_URI", "neo4j://localhost:7687"))
    parser.add_argument("--user", default=os.getenv("NEO4J_USER", "neo4j"))

    commands = parser.add_subparsers(dest="command", required=True)

    bfs = commands.add_parser("bfs", help="Fewest-hop route between two taxi zones")
    bfs.add_argument("--start", type=int, required=True, help="Pickup zone id")
    bfs.add_argument("--target", type=int, required=True, help="Drop-off zone id")

    rank = commands.add_parser("pagerank", help="Most and least central taxi zones")
    rank.add_argument("--iterations", type=int, default=20, help="Max PageRank iterations (default: 20)")
    rank.add_argument("--weight", choices=["distance", "fare"], default=None,
                      help="Relationship weight property (default: unweighted)")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    password = os.environ["NEO4J_PASSWORD"]

    with GraphAnalytics(args.uri, args.user, password) as analytics:
        if args.command == "bfs":
            result = analytics.bfs(args.start, args.target)
            if not result:
                print(f"No path from zone {args.start} to zone {args.target}")
                return 0
            zones = [str(node["name"]) for node in result[0]["path"]]
            print(f"Fewest-hop route ({len(zones) - 1} hops): " + " -> ".join(zones))
        else:
            result = analytics.pagerank(args.iterations, args.weight)
            if not result:
                print("The graph is empty; load data first.")
                return 1
            top, bottom = result
            print(f"Most central zone:  {top['name']}  (score {top['score']:.6f})")
            print(f"Least central zone: {bottom['name']}  (score {bottom['score']:.6f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
