"""Free run on one set (docs/EVALUATION.md, free pass rule). No model, no network.

python3 eval/run_free.py dev|heldout [--r31 PATH_TO_OJ_AgentRegistry]

Writes runs/<date>-free-<set>/: decisions.jsonl (the log), traces/, results.json.
"""
import datetime
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from agentidentity import log as dlog  # noqa: E402
from agentidentity.baselines import BASELINES  # noqa: E402
from agentidentity.files import load_world  # noqa: E402
from agentidentity.replay import load_sequences, replay, score  # noqa: E402

R31_DEFAULT = os.path.join(os.path.dirname(ROOT), "OJ-AgentRegistry")
FIELDS = ("seq", "decision_id", "at", "call_id", "agent_id", "key_id", "grant_id", "principal", "tool", "resources",
          "chain", "decision", "reasons", "prev_hash", "hash")


def digest(folder):
    h = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(folder, "**", "*.json"), recursive=True)):
        h.update(p.encode())
        h.update(open(p, "rb").read())
    return h.hexdigest()


def r31_check(r31, registry_path, trace_dir):
    """The R3-1 checker, imported read only from its own folder, on the traces of this run."""
    if not os.path.isdir(r31):
        return {"ran": False, "why": f"{r31} not found"}
    sys.path.insert(0, r31)
    from agentregistry.check import check_traces  # noqa: E402
    from agentregistry.registry import load as r31_load  # noqa: E402
    sys.path.pop(0)
    reg = r31_load(registry_path)
    traces = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(trace_dir, "*.json")))]
    summaries, flags = check_traces(reg, traces)
    calls = sum(s["calls"] for s in summaries)
    return {"ran": True, "traces": len(traces), "tool_steps_checked": calls, "flags": len(flags), "flag_list": flags}


def main(name, r31):
    folder = os.path.join(ROOT, "data", name)
    world = load_world(folder)
    seqs = load_sequences(folder)
    key = json.load(open(os.path.join(folder, "answers.json")))
    before = digest(folder)
    date = datetime.date.today().isoformat()
    out = os.path.join(ROOT, "runs", f"{date}-free-{name}")
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    log_path = os.path.join(out, "decisions.jsonl")
    decisions, ran_ids, ran_count = replay(world, seqs, log_path, os.path.join(out, "traces"))
    s = score(decisions, key)

    # 3: every field on every line; chain verifies; an edit is caught
    missing = [d["call_id"] for d in dlog.read(log_path) if any(f not in d for f in FIELDS)
               or any(set(r) != {"code", "field", "found", "allowed", "message"} for r in d["reasons"])]
    chain_ok, chain_n = dlog.verify(log_path)
    tmp = os.path.join(out, "tamper-test.jsonl")
    lines = open(log_path).read().splitlines()
    mid = json.loads(lines[len(lines) // 2])
    mid["decision"] = "allow" if mid["decision"] == "deny" else "deny"
    lines[len(lines) // 2] = json.dumps(mid, sort_keys=True)
    open(tmp, "w").write("\n".join(lines) + "\n")
    tamper_caught = not dlog.verify(tmp)[0]
    os.remove(tmp)

    # 4: refused calls never ran
    denied = {d["ref"] for d in decisions if d["decision"] == "deny"}
    allowed = [d for d in decisions if d["decision"] == "allow"]
    never_ran = ran_count == len(allowed) and not (denied & set(ran_ids))

    # 6: R3-1 checker on allowed calls' traces
    r31_res = r31_check(r31, os.path.join(folder, "registry.json"), os.path.join(out, "traces"))

    # 7: same input twice, byte-identical decisions
    log2 = os.path.join(out, "second-pass.jsonl")
    decisions2, _, _ = replay(load_world(folder), load_sequences(folder), log2)
    same = json.dumps(decisions, sort_keys=True) == json.dumps(decisions2, sort_keys=True)
    os.remove(log2)

    base = {}
    for bname, fn in BASELINES.items():
        bd = [{"call_id": f"{sq['id']}-{i}", "decision": fn(world, c["envelope"])}
              for sq in seqs for i, c in enumerate(sq["calls"], 1)]
        bs = score(bd, key, codes_of=lambda d: [])
        base[bname] = {"refused_of_planted": bs["refused_of_planted"], "planted_refusals": bs["planted_refusals"],
                       "wrongly_refused": bs["wrongly_refused"]}

    unchanged = digest(folder) == before
    rule = {
        "1 decisions match the key": not s["let_through"] and not s["wrong_refusals"],
        "2 reason sets exact": not s["wrong_reason_sets"],
        "3 every decision logged with every field, chain verifies, edit caught": not missing and chain_ok
        and chain_n == len(decisions) and tamper_caught,
        "4 refused calls never ran": never_ran,
        "6 R3-1 checker on allowed traces gives 0 flags": r31_res.get("ran") and r31_res["flags"] == 0,
        "7 same input twice gives identical decisions": same,
        "data files unchanged": unchanged,
    }
    res = {"date": date, "set": name,
           "commit": subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip(),
           "dirty": bool(subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "agentidentity", "eval", "data"],
                                        capture_output=True, text=True).stdout.strip()),
           "sequences": len(seqs), "score": s, "log_lines": chain_n, "executor_runs": ran_count,
           "r31": {k: v for k, v in r31_res.items() if k != "flag_list"}, "r31_flags": r31_res.get("flag_list", []),
           "baselines": base, "pass_rule": rule, "passed": all(rule.values()),
           "note": "pass-rule line 5 (bad files refused) is covered by tests/test_free.py"}
    json.dump(res, open(os.path.join(out, "results.json"), "w"), indent=1)
    print(f"{name} on {res['commit']}{' (+uncommitted)' if res['dirty'] else ''}: {len(seqs)} sequences, {s['calls']} calls")
    print(f"  refused {s['refused_of_planted']} of {s['planted_refusals']} planted; wrongly refused {s['wrongly_refused']} of "
          f"{s['keyed_allows']}; exact reason sets {s['reason_sets_exact']} of {s['planted_refusals']}")
    for k, v in rule.items():
        print(f"  {'PASS' if v else 'FAIL'}  {k}")
    for bname, b in base.items():
        print(f"  {bname}: refused {b['refused_of_planted']} of {b['planted_refusals']}, wrongly refused {b['wrongly_refused']}")
    if s["let_through"] or s["wrong_refusals"] or s["wrong_reason_sets"]:
        print("  let through:", s["let_through"], "\n  wrong refusals:", s["wrong_refusals"])
        for w in s["wrong_reason_sets"]:
            print("  reasons:", w)
    if r31_res.get("flags"):
        for f in r31_res["flag_list"]:
            print("  R3-1 flag:", f["trace"], f["step"], f["rule"], f["message"])
    print("PASSED" if res["passed"] else "FAILED")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    args = sys.argv[1:]
    r31 = args[args.index("--r31") + 1] if "--r31" in args else R31_DEFAULT
    sys.exit(main(args[0], r31))
