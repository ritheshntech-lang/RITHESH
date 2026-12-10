"""Train/evaluate a baseline or run deterministic few-shot prompting."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen
from dataset import LABELS, load

def words(text):
    # ASCII lexing is appropriate only for this synthetic English fixture.
    return re.findall(r"[a-z]+", text.casefold())

class NaiveBayes:
    def fit(self, rows):
        self.by_label = {label: Counter() for label in LABELS}
        self.docs = Counter()
        for r in rows:
            self.by_label[r["label"]].update(words(r["text"]))
            self.docs[r["label"]] += 1
        self.vocab = set().union(*(c.keys() for c in self.by_label.values()))
        return self

    def predict(self, text):
        toks = Counter(w for w in words(text) if w in self.vocab)
        total = sum(self.docs.values()) + len(LABELS)
        def score(label):
            counts = self.by_label[label]
            denom = sum(counts.values()) + len(self.vocab)
            return math.log((self.docs[label] + 1) / total) + sum(
                n * math.log((counts[word] + 1) / denom) for word, n in toks.items())
        return max(LABELS, key=score)

def metrics(rows, predictions):
    if not rows or len(rows) != len(predictions):
        raise ValueError("metrics require one prediction per row")
    conf = {label: {p: 0 for p in (*LABELS, "invalid")} for label in LABELS}
    for row, predicted in zip(rows, predictions):
        conf[row["label"]][predicted if predicted in LABELS else "invalid"] += 1
    f1 = {}
    for label in LABELS:
        tp = conf[label][label]
        fp = sum(conf[other][label] for other in LABELS if other != label)
        fn = sum(conf[label].values()) - tp
        f1[label] = round(2 * tp / (2 * tp + fp + fn), 5) if (2 * tp + fp + fn) else 0.0
    return {"samples": len(rows), "accuracy": round(sum(conf[x][x] for x in LABELS) / len(rows), 5),
            "macro_f1": round(sum(f1.values()) / len(f1), 5),
            "invalid_outputs": sum(c["invalid"] for c in conf.values()), "f1_by_label": f1,
            "confusion_expected_rows": conf}

def prompt_messages(train, text):
    definitions = {"billing": "charges, payments, receipts and refunds",
                   "access": "logging in, permissions and authentication",
                   "delivery": "physical shipments, tracking or parcels",
                   "service": "application availability, errors or performance"}
    messages = [{"role": "system", "content": "Classify a synthetic English support ticket. Output only the exact label, nothing else. " +
                 "; ".join(f"{k}: {v}" for k, v in definitions.items())}]
    for label in LABELS:
        row = next(x for x in train if x["label"] == label)
        messages += [{"role": "user", "content": row["text"]}, {"role": "assistant", "content": label}]
    return messages + [{"role": "user", "content": text}]

def prompt_prediction(train, text, base_url, model):
    headers = {"Content-Type": "application/json"}
    if token := os.environ.get("CLASSIFIER_API_KEY"):
        headers["Authorization"] = f"Bearer {token}"
    request = Request(base_url.rstrip("/") + "/chat/completions", headers=headers, data=json.dumps({
        "model": model, "messages": prompt_messages(train, text), "temperature": 0,
        "max_tokens": 16, "stream": False,
    }).encode())
    with urlopen(request, timeout=45) as result:
        output = json.load(result)["choices"][0]["message"]["content"].strip().casefold()
    return output if output in LABELS else "invalid"

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", default="data")
    p.add_argument("--method", choices=["baseline", "prompt"], default="baseline")
    p.add_argument("--split", choices=["validation", "test"], default="validation")
    p.add_argument("--url", default="http://127.0.0.1:8000/v1")
    p.add_argument("--model")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    train, rows = load(args.data, "train"), load(args.data, args.split)
    if args.method == "baseline":
        predict = NaiveBayes().fit(train).predict
    elif args.model:
        def predict(text):
            return prompt_prediction(train, text, args.url, args.model)
    else:
        p.error("--model is required with --method prompt")
    report = metrics(rows, [predict(r["text"]) for r in rows])
    report.update(method=args.method, split=args.split, dataset="synthetic scenario-family split",
                  model=args.model if args.method == "prompt" else "multinomial-naive-bayes-unit-smoothing")
    rendered = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")

if __name__ == "__main__":
    main()
