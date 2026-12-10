"""Optional localhost FastAPI entry point."""
import os
from fastapi import FastAPI
from pydantic import BaseModel, Field
from typing import Literal
from copilot import Search
from pg_backend import PgVectors

app = FastAPI(title="Support Engineer Copilot")
dsn = os.environ.get("COPILOT_PG_DSN")
search = Search(vector_backend=PgVectors(dsn) if dsn else None)
use_graph = os.environ.get("COPILOT_LANGGRAPH") == "1"


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500, pattern=r"\S")
    mode: Literal["vector", "hybrid"] = "hybrid"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask")
def ask(request: Question):
    return search.run(request.question, request.mode, use_graph)
