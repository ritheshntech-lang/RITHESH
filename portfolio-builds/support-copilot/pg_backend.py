"""Optional pgvector scoring for the exact same synthetic corpus."""

from contextlib import closing
from copilot import CORPUS, vector


def literal(values):
    return "[" + ",".join(f"{v:.9g}" for v in values) + "]"


class PgVectors:
    def __init__(self, dsn, allowed_ids=None):
        self.dsn = dsn
        self.allowed_ids = tuple(d["id"] for d in CORPUS) if allowed_ids is None else tuple(allowed_ids)
        if not self.allowed_ids or len(set(self.allowed_ids)) != len(self.allowed_ids):
            raise ValueError("pgvector scope must contain unique document IDs")
        if not set(self.allowed_ids) <= {d["id"] for d in CORPUS}:
            raise ValueError("unknown pgvector document ID")

    def connect(self):
        import psycopg
        return psycopg.connect(self.dsn, connect_timeout=3)

    def seed(self):
        # Run only in a scratch database you control. No existing rows are deleted.
        with closing(self.connect()) as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
            cur.execute("CREATE TABLE IF NOT EXISTS portfolio_support_vectors (id text PRIMARY KEY, embedding vector(256) NOT NULL)")
            cur.executemany(
                "INSERT INTO portfolio_support_vectors (id, embedding) VALUES (%s, %s::vector) ON CONFLICT (id) DO UPDATE SET embedding=excluded.embedding",
                [(d["id"], literal(vector(d["title"] + " " + d["text"]))) for d in CORPUS],
            )

    def scores(self, embedding):
        with closing(self.connect()) as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, 1 - (embedding <=> %s::vector) FROM portfolio_support_vectors WHERE id = ANY(%s)",
                (literal(embedding), list(self.allowed_ids)),
            )
            result = dict(cur.fetchall())
        if set(result) != set(self.allowed_ids):
            raise RuntimeError("pgvector corpus is incomplete; seed the demo database")
        return result


if __name__ == "__main__":
    import os
    PgVectors(os.environ["COPILOT_PG_DSN"]).seed()
