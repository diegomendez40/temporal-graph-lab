"""PostgreSQL baseline and grouped links in connection-local temporary tables."""

import os
from contextlib import contextmanager

from data import read_events


def select_pairs(variant, *, witnesses=False):
    table, predicate = {
        "strict": ("events", "x.ts < y.ts"),
        "day": ("events", "y.ts - x.ts BETWEEN 1 AND 86400"),
        "extrema": ("links", "x.first_ts < y.last_ts"),
    }[variant]
    projection = "count(*)" if witnesses else "DISTINCT x.src, y.dst"
    return f"""
        SELECT {projection}
        FROM pg_temp.{table} AS x JOIN pg_temp.{table} AS y ON x.dst = y.src
        WHERE x.src <> x.dst AND y.src <> y.dst AND x.src <> y.dst
          AND {predicate}
    """


def count_query(variant):
    return f"SELECT count(*) FROM ({select_pairs(variant)}) AS pairs"


@contextmanager
def connect():
    import psycopg

    with psycopg.connect(
        host="127.0.0.1",
        port=int(os.environ.get("TGL_PG_PORT", "15432")),
        user="tgl",
        dbname="tgl",
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=10,
        options="-c statement_timeout=120000 -c search_path=pg_catalog",
        prepare_threshold=None,  # Keep the query protocol identical across rounds.
        autocommit=True,
    ) as connection:
        yield Postgres(connection)


class Postgres:
    def __init__(self, connection):
        self.db = connection
        self.version = self.scalar("SHOW server_version")

    def scalar(self, sql):
        return self.db.execute(sql).fetchone()[0]

    def load(self, path):
        self.db.execute("""
            CREATE TEMP TABLE events (
                event_id bigint PRIMARY KEY, src bigint NOT NULL,
                dst bigint NOT NULL, ts bigint NOT NULL
            )
        """)
        with self.db.cursor() as cursor, cursor.copy("COPY pg_temp.events FROM STDIN") as copy:
            for event in read_events(path):
                copy.write_row(event)
        self.db.execute("ANALYZE pg_temp.events")
        return self.scalar("SELECT count(*) FROM pg_temp.events")

    def build(self):
        result = self.db.execute("""
            CREATE TEMP TABLE links AS
            SELECT src, dst, min(ts) AS first_ts, max(ts) AS last_ts, count(*) AS messages
            FROM pg_temp.events GROUP BY src, dst
        """)
        self.db.execute("ANALYZE pg_temp.links")
        return result.rowcount

    def export(self, variant):
        with self.db.cursor() as cursor:
            yield from cursor.stream(select_pairs(variant) + " ORDER BY x.src, y.dst")

    def count(self, variant):
        return self.scalar(count_query(variant))

    def profile(self, variant):
        query = count_query(variant)
        plan = self.scalar("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query)[0]
        return {"query": query, "plan": plan}

    def witnesses(self, variant):
        return self.scalar(select_pairs(variant, witnesses=True))

    def boundary(self, first, second):
        return tuple(self.db.execute("""
            WITH times AS (SELECT unnest(%s::bigint[]) AS t1, %s::bigint AS t2)
            SELECT min(t1), max(t1), count(*), min(t2), max(t2),
                   bool_or(t1 < t2), bool_or(t2 - t1 BETWEEN 1 AND 86400),
                   min(t1) < max(t2)
            FROM times
        """, (first, second)).fetchone())
