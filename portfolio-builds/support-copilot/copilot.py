"""Deterministic support RAG over synthetic runbooks; no external calls by default."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

from evidence_receipt import issue_receipt

ROOT = Path(__file__).resolve().parent
CORPUS = json.loads((ROOT / "runbooks.json").read_text(encoding="utf8"))
STOP = set("a an the is on are at to i my how do what does if for in of with and it its me there our when which can who why after before from about give should have has".split())
ALIASES = {
    "hook": "webhook", "hooks": "webhook", "webhooks": "webhook",
    "deployment": "rollout", "releases": "release", "latencies": "latency",
    "duplicates": "duplicate", "pods": "pod", "keys": "key", "secrets": "secret",
    "timeouts": "timeout", "logs": "log", "records": "record",
    "throttled": "limiting", "throttling": "limiting", "db": "database",
    "credentials": "credential", "connections": "connection", "backlog": "growing",
    "expired": "old", "failures": "failed", "jobs": "job",
}


def tokens(s):
    return [ALIASES.get(t, t) for t in re.findall(r"[a-z0-9]+", s.lower()) if t not in STOP]


def normalize(v):
    norm = math.sqrt(sum(x*x for x in v))
    return [x / norm for x in v] if norm else v


def vector(s, size=256):
    """Stable signed feature hashing, not a learned embedding."""
    v = [0.0] * size
    for term, n in Counter(tokens(s)).items():
        h = int.from_bytes(hashlib.blake2b(term.encode(), digest_size=8).digest(), "big")
        v[h % size] += (1 if h & 256 else -1) * (1 + math.log(n))
    return normalize(v)


def cosine(a, b):
    return sum(x*y for x, y in zip(a, b, strict=True))


class Search:
    def __init__(self, corpus=CORPUS, vector_backend=None):
        self.docs = corpus
        self.counts = [Counter(tokens(d["title"] + " " + d["text"])) for d in corpus]
        self.titles = [set(tokens(d["title"])) for d in corpus]
        self.vecs = [vector(d["title"] + " " + d["text"]) for d in corpus]
        self.df = Counter(t for counts in self.counts for t in counts)
        self.avg_len = sum(map(lambda d: sum(d.values()), self.counts)) / max(1, len(corpus))
        self.vector_backend = vector_backend

    def rank(self, query, mode="hybrid"):
        if mode not in {"hybrid", "vector"}:
            raise ValueError("unsupported retrieval mode")
        terms = set(tokens(query))
        if not terms:
            return []
        qv = vector(query)
        backend_scores = self.vector_backend.scores(qv) if self.vector_backend else None
        ranked = []
        for doc, counts, title, dv in zip(self.docs, self.counts, self.titles, self.vecs, strict=True):
            similarity = cosine(qv, dv) if backend_scores is None else backend_scores.get(doc["id"], 0.0)
            matches = terms.intersection(counts)
            coverage = len(matches) / len(terms)
            title_coverage = len(terms & title) / len(terms)
            length = sum(counts.values())
            lexical = sum(
                math.log(1 + (len(self.docs)-self.df[t]+0.5)/(self.df[t]+0.5))
                * counts[t] * 2.2 / (counts[t]+1.2*(0.25+0.75*length/self.avg_len))
                for t in matches
            )
            # Coverage and title agreement rerank the blended vector/BM25 signal.
            score = similarity if mode == "vector" else (
                0.33 * max(similarity, 0) + 0.30 * (1 - math.exp(-lexical/3))
                + 0.24 * coverage + 0.13 * title_coverage
            )
            ranked.append({"doc": doc, "score": score, "coverage": coverage, "matched_terms": len(matches)})
        return sorted(ranked, key=lambda x: (-x["score"], x["doc"]["id"]))

    def collect(self, state):
        return {"ranked": self.rank(state["question"], state.get("mode", "hybrid"))}

    @staticmethod
    def route(state):
        hits = state["ranked"]
        if not hits:
            return "handoff"
        best = hits[0]
        minimum = 0.33 if state.get("mode", "hybrid") == "hybrid" else 0.23
        lead = best["score"] - (hits[1]["score"] if len(hits) > 1 else 0)
        if best["matched_terms"] < 2 or best["coverage"] < 0.28 or best["score"] < minimum or lead < 0.035:
            return "handoff"
        return "answer"

    @staticmethod
    def answer(state):
        d = state["ranked"][0]["doc"]
        try:
            receipt = issue_receipt(d)
        except ValueError:
            return Search.handoff(state)
        return {"result": {"status": "answered", "answer": d["text"], "citations": [
            {"id": d["id"], "title": d["title"], "source": "runbooks.json#" + d["id"],
             "receipt": receipt.to_dict()}
        ]}}

    @staticmethod
    def handoff(state):
        return {"result": {"status": "handoff", "answer": "No sufficiently clear runbook match. Ask a support engineer to review.", "citations": []}}

    def run(self, question, mode="hybrid", langgraph=False):
        if not isinstance(question, str) or len(question.strip()) not in range(1, 501):
            raise ValueError("question length must be 1–500 characters")
        state = {"question": question, "mode": mode}
        if langgraph:
            from graph import build
            return build(self).invoke(state)["result"]
        state.update(self.collect(state))
        return (self.answer(state) if self.route(state) == "answer" else self.handoff(state))["result"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--mode", choices=["vector", "hybrid"], default="hybrid")
    parser.add_argument("--langgraph", action="store_true")
    args = parser.parse_args()
    print(json.dumps(Search().run(args.question, args.mode, args.langgraph), indent=2))


if __name__ == "__main__":
    main()
