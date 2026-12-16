#!/usr/bin/env bash
# Build-time helper: start Neo4j, load the taxi graph, flush it to disk, stop Neo4j.
# The loaded database is baked into the image so `docker run` starts instantly.
set -euo pipefail

PARQUET="${1:?usage: load_graph.sh <parquet-file>}"

neo4j start
echo "Waiting for Neo4j to accept connections..."
sleep 30

if ! python3 -m taxi_graph.loader --parquet "$PARQUET" --attempts 10 --retry-delay 10; then
    echo "Graph load failed" >&2
    neo4j stop || true
    exit 1
fi

sleep 10
echo "Flushing data to disk..."
echo "CALL db.checkpoint();" | cypher-shell -u neo4j -p "$NEO4J_PASSWORD" || echo "Checkpoint skipped"

sleep 5
neo4j stop
sleep 10
echo "Graph baked into image."
