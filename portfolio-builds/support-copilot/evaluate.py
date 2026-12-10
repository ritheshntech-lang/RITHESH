"""Run the same fixed synthetic evaluation for both retrieval modes."""
import json
from copilot import ROOT, Search


def evaluate():
    rows = json.loads((ROOT / "eval_queries.json").read_text(encoding="utf8"))
    search = Search()
    results = {}
    for mode in ("vector", "hybrid"):
        recall = correct = abstained = reciprocal = 0
        for question, expected in rows:
            ranked = [x["doc"]["id"] for x in search.rank(question, mode)]
            ans = search.run(question, mode)
            picked = ans["citations"][0]["id"] if ans["citations"] else None
            correct += picked == expected
            if expected:
                recall += expected in ranked[:3]
                reciprocal += 1/(ranked.index(expected)+1) if expected in ranked else 0
            else:
                abstained += ans["status"] == "handoff"
        supported = sum(e is not None for _,e in rows)
        results[mode] = {"correct_answers_or_handoffs":f"{correct}/{len(rows)}", "recall_at_3": f"{recall}/{supported}", "reciprocal_rank_mean": round(reciprocal/supported,4), "unsupported_abstained": f"{abstained}/{len(rows)-supported}"}
    return results


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
