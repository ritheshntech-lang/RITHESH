"""Synthetic tickets only. Entire scenario families stay in a single split."""
import json
from pathlib import Path

LABELS = ("billing", "access", "delivery", "service")
SCENARIOS = {
    "billing": {
        "duplicate": ("charged twice", "two charges on one purchase", "duplicate payment"),
        "receipt": ("invoice missing my tax number", "need a corrected receipt", "billing receipt has a wrong address"),
        "refund": ("refund not on statement", "returned order but no refund", "refund still pending"),
        "renewal": ("why did my plan renew", "charged after subscription renewal", "unexpected subscription bill"),
        "card": ("card charged when checkout failed", "payment declined and balance held", "pending card payment"),
        "transfer": ("bank transfer not credited", "balance ignores my transfer", "deposit deducted but not posted"),
    },
    "access": {
        "password": ("password reset email never arrived", "cannot change the password", "reset link expired"),
        "permissions": ("cannot open the admin page", "permission denied despite manager invite", "my account lacks access"),
        "mfa": ("two-factor code not arriving", "lost my authenticator codes", "login blocked by verification code"),
        "lockout": ("account locked after too many attempts", "cannot log in since yesterday", "sign-in returns account locked"),
        "sso": ("company SSO loops after login", "single sign-on redirects to itself", "SSO won't let the team log in"),
        "role": ("new teammate cannot sign in", "invite says I don't have a role", "add permission to sign in"),
    },
    "delivery": {
        "address": ("parcel sent to old address", "change shipping address", "courier is at wrong building"),
        "late": ("order not delivered after expected date", "shipment marked delayed", "parcel has not arrived"),
        "damaged": ("package arrived damaged", "courier box was broken", "item damaged in shipment"),
        "tracking": ("tracking number does not work", "shipment status stuck", "cannot track my parcel"),
        "partial": ("delivery missing one item", "parcel only had part of the order", "courier delivered one box instead of two"),
        "lost": ("courier marked parcel delivered but no package", "delivery proof shows a different door", "shipping notification says delivered but item absent"),
    },
    "service": {
        "latency": ("dashboard loads slowly", "report page takes thirty seconds", "application performance degraded"),
        "outage": ("dashboard blank for the whole team", "service unavailable", "website gives a 503 error"),
        "export": ("dashboard export crashes", "report download gives an error", "application closes on export"),
        "webhook": ("webhook endpoint returning 500", "integration times out calling API", "API callbacks stopped"),
        "save": ("dashboard refuses to save my changes", "app crashes while saving form", "changes do not persist in the app"),
        "status": ("application responds with server error", "cannot load reports in the app", "service status says degraded"),
    },
}
PREFIXES = ("", "Please help: ", "Team, urgent: ", "Following up: ")

def generate():
    splits = {"train": [], "validation": [], "test": []}
    for label in LABELS:
        for i, (scenario, variants) in enumerate(SCENARIOS[label].items()):
            split = "train" if i < 4 else "validation" if i == 4 else "test"
            for j, phrase in enumerate(variants):
                for k, prefix in enumerate(PREFIXES):
                    splits[split].append({"text": prefix + phrase, "label": label,
                                          "family": f"{label}/{scenario}", "id": f"{label}/{scenario}/{j}/{k}"})
    assert len(set(row["id"] for s in splits.values() for row in s)) == sum(map(len, splits.values()))
    return splits

def save(data_dir):
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in generate().items():
        (data_dir / (split + ".jsonl")).write_text(
            "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8"
        )

def load(directory, split):
    return [json.loads(s) for s in (Path(directory) / (split + ".jsonl")).read_text(encoding="utf-8").splitlines()]

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default="data")
    save(p.parse_args().out)
