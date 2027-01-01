"""Synthetic, exact extractive evidence receipts, not signatures or authorization."""
from dataclasses import asdict, dataclass
import hashlib
import json


@dataclass(frozen=True, slots=True)
class EvidenceReceipt:
    document_id: str
    revision: str
    digest_sha256: str
    title: str
    passage: str

    def to_dict(self):
        # The local reference is immutable; its serialized representation is ordinary JSON.
        return asdict(self)


def issue_receipt(document):
    """Bind exact UTF-8 source fields; never normalize whitespace or infer revisions."""
    if type(document) is not dict or any(
        type(document.get(field)) is not str or not document[field].strip()
        for field in ("id", "revision", "title", "text")
    ):
        raise ValueError("incomplete source evidence")
    canonical = json.dumps(
        {key: document[key] for key in ("id", "revision", "title", "text")},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    return EvidenceReceipt(
        document["id"], document["revision"], hashlib.sha256(canonical).hexdigest(),
        document["title"], document["text"],
    )


def verify_exact_receipt(response, expected):
    """Check an answered response against a separately trusted, fixed reference.

    Handoff is not evidence. This is strict equality for this one-passage
    extractive fixture, not a semantic answer-quality or security assessment.
    """
    if (type(expected) is not EvidenceReceipt or type(expected.passage) is not str
            or not expected.passage.strip()):
        return False
    if type(response) is not dict or response.get("status") != "answered":
        return False
    if type(response.get("answer")) is not str or response["answer"] != expected.passage:
        return False
    citations = response.get("citations")
    if type(citations) is not list or len(citations) != 1 or type(citations[0]) is not dict:
        return False
    citation = citations[0]
    if (citation.get("id") != expected.document_id
            or citation.get("title") != expected.title
            or citation.get("source") != "runbooks.json#" + expected.document_id):
        return False
    receipt = citation.get("receipt")
    return type(receipt) is dict and receipt == expected.to_dict()
