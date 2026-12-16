"""Graph algorithms over the taxi-trip graph, run with Neo4j Graph Data Science (GDS)."""

from __future__ import annotations

from neo4j import GraphDatabase


class GraphAnalytics:
    """Breadth-first search and PageRank on the ``Location`` / ``TRIP`` graph.

    Each call creates a temporary in-memory GDS projection and always drops it
    afterwards, so the database is left exactly as it was found.
    """

    def __init__(self, uri: str, user: str, password: str):
        self._driver = GraphDatabase.driver(uri, auth=(user, password), encrypted=False)
        try:
            self._driver.verify_connectivity()
        except Exception:
            self._driver.close()
            raise

    def close(self) -> None:
        self._driver.close()

    def __enter__(self) -> "GraphAnalytics":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    @staticmethod
    def _drop(session, graph_name: str) -> None:
        session.run("CALL gds.graph.drop($name, false)", name=graph_name).consume()

    def bfs(self, start_node: int, target_node: int) -> list[dict]:
        """Fewest-hop path between two taxi zones.

        Returns ``[{"path": [{"name": zone}, ...]}]`` or ``[]`` if no path exists.
        """
        graph = "bfsGraph"
        query = """
        MATCH (start:Location {name: $start_node})
        MATCH (target:Location {name: $target_node})
        CALL gds.bfs.stream($graph, {
            sourceNode: id(start),
            targetNodes: [id(target)]
        })
        YIELD path
        RETURN [node IN nodes(path) | {name: node.name}] AS path
        LIMIT 1
        """
        with self._driver.session() as session:
            self._drop(session, graph)
            session.run("CALL gds.graph.project($graph, 'Location', 'TRIP')", graph=graph).consume()
            try:
                result = session.run(query, graph=graph, start_node=start_node, target_node=target_node)
                return [record.data() for record in result]
            finally:
                self._drop(session, graph)

    def pagerank(self, max_iterations: int = 20, weight_property: str | None = None) -> list[dict]:
        """Highest- and lowest-ranked zones as ``[max_node, min_node]``.

        Each item is ``{"name": zone, "score": float}``. ``weight_property`` may be
        ``"distance"`` or ``"fare"`` for weighted PageRank; leave it empty for unweighted.
        Returns ``[]`` if the graph is empty.
        """
        graph = "pageRankGraph"
        with self._driver.session() as session:
            self._drop(session, graph)
            try:
                if weight_property:
                    session.run(
                        """
                        CALL gds.graph.project(
                          $graph,
                          'Location',
                          { TRIP: { properties: [$w], orientation: 'NATURAL' } }
                        )
                        """,
                        graph=graph, w=weight_property,
                    ).consume()
                    query = """
                        CALL gds.pageRank.stream($graph, {
                          maxIterations: $mi,
                          relationshipWeightProperty: $w
                        })
                        YIELD nodeId, score
                        RETURN gds.util.asNode(nodeId).name AS name, score
                    """
                    params = {"graph": graph, "mi": int(max_iterations), "w": weight_property}
                else:
                    session.run("CALL gds.graph.project($graph, 'Location', 'TRIP')", graph=graph).consume()
                    query = """
                        CALL gds.pageRank.stream($graph, { maxIterations: $mi })
                        YIELD nodeId, score
                        RETURN gds.util.asNode(nodeId).name AS name, score
                    """
                    params = {"graph": graph, "mi": int(max_iterations)}

                rows = list(session.run(query, **params))
            finally:
                self._drop(session, graph)

        if not rows:
            return []

        best = max(rows, key=lambda r: r["score"])
        worst = min(rows, key=lambda r: r["score"])
        return [
            {"name": int(best["name"]), "score": float(best["score"])},
            {"name": int(worst["name"]), "score": float(worst["score"])},
        ]
