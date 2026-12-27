"""One disposable, run-scoped set of summary relationships alongside the raw graph."""

from contextlib import contextmanager
from uuid import uuid4

from neo4j import Query

from cypher.run import COUNT_QUERIES, MATCHES, QUERIES, compact_profile, connect as driver, load

BUILD = """
MATCH (a:User)-[x:MESSAGE]->(b:User)
WITH a, b, min(x.ts) AS lo, max(x.ts) AS hi, count(*) AS n
CREATE (a)-[:EXTREMA {first_ts:lo, last_ts:hi, messages:n, run_id:$token}]->(b)
RETURN count(*) AS links
"""
EXTREMA = """
MATCH (a:User)-[x:EXTREMA {run_id:$token}]->(b:User)-[y:EXTREMA {run_id:$token}]->(c:User)
WHERE a <> b AND b <> c AND a <> c AND x.first_ts < y.last_ts
"""
COUNT = EXTREMA + "WITH DISTINCT a.id AS src, c.id AS dst RETURN count(*) AS pairs"
PAIRS = EXTREMA + "RETURN DISTINCT a.id AS src, c.id AS dst ORDER BY src, dst"
BOUNDARY = """
UNWIND $first AS t1
WITH min(t1) AS lo, max(t1) AS hi, count(*) AS n,
     max(CASE WHEN t1 < $second THEN 1 ELSE 0 END) AS ordered,
     max(CASE WHEN 1 <= $second - t1 <= 86400 THEN 1 ELSE 0 END) AS bounded
RETURN lo, hi, n, $second AS other_lo, $second AS other_hi,
       ordered = 1 AS strict, bounded = 1 AS day, lo < $second AS extrema
"""


@contextmanager
def connect():
    with driver() as graph, graph.session(database="neo4j") as session:
        client = Graph(session, graph.get_server_info().agent)
        try:
            yield client
        finally:
            if client.summary_created:
                client.run("MATCH ()-[r:EXTREMA {run_id:$token}]->() DELETE r").consume()


class Graph:
    def __init__(self, session, version):
        self.session = session
        self.token = uuid4().hex
        self.version = version
        self.summary_created = False

    def run(self, statement, **params):
        return self.session.run(Query(statement, timeout=120), token=self.token, **params)

    def scalar(self, query):
        return self.run(query).single(strict=True)[0]

    def load(self, path):
        return load(self.session, path)["events"]

    def build(self):
        self.summary_created = True
        return self.scalar(BUILD)

    def export(self, variant):
        query = PAIRS if variant == "extrema" else QUERIES[variant]
        for record in self.run(query):
            yield record["src"], record["dst"]

    def count(self, variant):
        return self.scalar(COUNT if variant == "extrema" else COUNT_QUERIES[variant])

    def profile(self, variant):
        query = COUNT if variant == "extrema" else COUNT_QUERIES[variant]
        profile = self.run("PROFILE " + query).consume().profile
        return {"query": query, "plan": compact_profile(profile)}

    def witnesses(self, variant):
        match = EXTREMA if variant == "extrema" else MATCHES[variant]
        return self.scalar(match + "\nRETURN count(*) AS witnesses")

    def boundary(self, first, second):
        result = self.run(BOUNDARY, first=first, second=second)
        return tuple(result.single(strict=True))
