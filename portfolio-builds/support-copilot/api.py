"""Localhost FastAPI demo: server-selected synthetic identity, filter before retrieval."""
import os
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from copilot import CORPUS, Search
from pg_backend import PgVectors

# Fictional principals, selected by the operator at startup, never by the request.
# The same team name in two workspaces tests the combined scope boundary.
FIXTURE_PRINCIPALS = {
    "alpha-support": ("alpha", "support"),
    "alpha-platform": ("alpha", "platform"),
    "beta-support": ("beta", "support"),
}
FIXTURE_ACCESS = {
    "RB-01": {("alpha", "support")},
    "RB-02": {("alpha", "support")},
    "RB-03": {("alpha", "platform")},
    "RB-04": {("alpha", "platform")},
    "RB-05": {("beta", "support")},
    "RB-06": {("alpha", "support")},
    "RB-07": {("alpha", "support")},
    "RB-08": {("alpha", "platform")},
    "RB-09": {("alpha", "platform")},
    "RB-10": {("alpha", "platform")},
}


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=500, pattern=r"\S")
    mode: Literal["vector", "hybrid"] = "hybrid"


def create_app(fixture_principal=None, dsn=None, use_graph=False):
    """Bind a demo to trusted server-side fixture configuration, not real authentication."""
    app = FastAPI(title="Support Engineer Copilot")
    scope = FIXTURE_PRINCIPALS.get(fixture_principal)
    scoped_docs = [
        doc for doc in CORPUS if scope is not None
        and scope in FIXTURE_ACCESS.get(doc["id"], set())
    ]
    search = None
    if scoped_docs:
        ids = [doc["id"] for doc in scoped_docs]
        backend = PgVectors(dsn, allowed_ids=ids) if dsn else None
        # Construct lexical statistics and vectors from permitted rows only.
        search = Search(corpus=scoped_docs, vector_backend=backend)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/ask")
    def ask(request: Question):
        if search is None:
            raise HTTPException(status_code=403, detail="No configured fixture scope.")
        return search.run(request.question, request.mode, use_graph)

    return app


app = create_app(
    fixture_principal=os.environ.get("COPILOT_FIXTURE_PRINCIPAL"),
    dsn=os.environ.get("COPILOT_PG_DSN"),
    use_graph=os.environ.get("COPILOT_LANGGRAPH") == "1",
)
