"""Replays a data set's sequences through one gate, scores against the key, and runs the baselines."""
import glob
import json
import os

from .gate import Gate


def load_sequences(folder):
    return [json.load(open(p, encoding="utf-8")) for p in sorted(glob.glob(os.path.join(folder, "sequences", "*.json")))]


def replay(world, sequences, log_path, trace_dir=None):
    """Every call through one gate, in file-name order. The executor only counts runs."""
    gate = Gate(world, log_path, trace_dir)
    ran = []
    executor = lambda tool, args: ran.append(tool) or {"ok": True}  # noqa: E731
    decisions, ran_refs = [], []
    for s in sequences:
        for i, c in enumerate(s["calls"], 1):
            before = len(ran)
            entry, _ = gate.call(c["envelope"], executor, run_id=s["id"], at=c["at"])
            # scored by position: a replayed envelope carries the call id of the call it copies
            ref = f"{s['id']}-{i}"
            decisions.append(dict(entry, ref=ref))
            if len(ran) > before:
                ran_refs.append(ref)
    gate.write_traces()
    return decisions, ran_refs, len(ran)


def score(decisions, key, decision_of=lambda d: d["decision"], codes_of=lambda d: sorted(r["code"] for r in d["reasons"])):
    by_id = {d.get("ref", d["call_id"]): d for d in decisions}
    wrong_allow, wrong_deny, wrong_codes = [], [], []
    for k in key["calls"]:
        d = by_id.get(k["call_id"])
        got = decision_of(d) if d else None
        if k["decision"] == "deny" and got != "deny":
            wrong_allow.append(k["call_id"])
        elif k["decision"] == "allow" and got != "allow":
            wrong_deny.append(k["call_id"])
        elif k["decision"] == "deny" and codes_of(d) != sorted(k["reasons"]):
            wrong_codes.append({"call_id": k["call_id"], "key": k["reasons"], "got": codes_of(d)})
    deny = sum(1 for k in key["calls"] if k["decision"] == "deny")
    allow = len(key["calls"]) - deny
    return {"calls": len(key["calls"]), "planted_refusals": deny, "refused_of_planted": deny - len(wrong_allow),
            "keyed_allows": allow, "wrongly_refused": len(wrong_deny), "reason_sets_exact": deny - len(wrong_allow) - len(wrong_codes),
            "let_through": wrong_allow, "wrong_refusals": wrong_deny, "wrong_reason_sets": wrong_codes}
