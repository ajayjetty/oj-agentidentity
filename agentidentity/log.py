"""The decision log: one line per decision, only ever appended (docs/ARCHITECTURE.md, step 9).

The idea is OJ RAG's audit log (ojrag/audit.py): each line carries the hash of the line before it, so editing
or removing any line breaks the chain, and `verify` says where. Lines are never edited or deleted.
"""
import hashlib
import json
import os

GENESIS = "0" * 64


def _hash(entry):
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class DecisionLog:
    def __init__(self, path):
        self.path = path
        self.prev, self.n = GENESIS, 0
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        e = json.loads(line)
                        self.prev, self.n = e["hash"], e["seq"]

    def append(self, decision):
        self.n += 1
        entry = {"seq": self.n, "decision_id": f"dec-{self.n:06d}", **decision, "prev_hash": self.prev}
        entry["hash"] = _hash(entry)
        d = os.path.dirname(self.path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        self.prev = entry["hash"]
        return entry


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def verify(path):
    """(True, n) when the chain holds, else (False, message naming the first broken line)."""
    prev, n = GENESIS, 0
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                return False, f"line {i} is not valid JSON"
            if e.get("prev_hash") != prev:
                return False, f"line {i}: the chain is broken (a line before it was changed, removed or added)"
            if _hash(e) != e.get("hash"):
                return False, f"line {i}: its content was changed after it was written"
            prev, n = e["hash"], n + 1
    return True, n
