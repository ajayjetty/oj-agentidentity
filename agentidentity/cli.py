"""Commands. python3 -m agentidentity <command> ...

  check   FOLDER                          load registry, keys, grants and tools; print every fault
  decide  FOLDER ENVELOPE.json [--at T] [--log PATH]   decide one signed call and append it to the log
  replay  FOLDER [--log PATH]             replay a set's sequences through one gate (and score if it has a key)
  log     PATH                            print the decision log as plain sentences
  verify  PATH                            check the log's hash chain
  serve   [--port 8783]                   the local demo page
"""
import json
import os
import sys

from . import log as dlog
from .files import FilesError, load_world
from .gate import Gate, utc_now


def _opt(args, name, default=None):
    return args[args.index(name) + 1] if name in args else default


def sentence(e):
    head = f"{e['decision_id']} {e['at']}: {e['agent_id']} asked to use {e['tool']} for {e['principal']}"
    if e.get("chain"):
        head += " (handed through " + " > ".join(e["chain"]) + ")"
    if e["decision"] == "allow":
        return head + ". Allowed."
    return head + ". Refused: " + " ".join(r["message"] for r in e["reasons"])


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = args.pop(0)
    try:
        if cmd == "check":
            w = load_world(args[0])
            print(f"OK: {len(w.registry.agents)} agents, {len(w.keys)} keys, {len(w.grants)} grants, {len(w.tools)} tools")
            return 0
        if cmd == "decide":
            w = load_world(args[0])
            env = json.load(open(args[1]))
            gate = Gate(w, _opt(args, "--log", os.path.join(".agentidentity", "decisions.jsonl")))
            entry, _ = gate.call(env, lambda t, a: None, at=_opt(args, "--at") or utc_now())
            print(json.dumps(entry, indent=1))
            return 0 if entry["decision"] == "allow" else 2
        if cmd == "replay":
            from .replay import load_sequences, replay, score
            w = load_world(args[0])
            path = _opt(args, "--log", os.path.join(".agentidentity", "replay.jsonl"))
            decisions, _, runs = replay(w, load_sequences(args[0]), path)
            deny = sum(1 for d in decisions if d["decision"] == "deny")
            print(f"{len(decisions)} calls: {len(decisions) - deny} allowed and run, {deny} refused; log {path}")
            kp = os.path.join(args[0], "answers.json")
            if os.path.exists(kp):
                s = score(decisions, json.load(open(kp)))
                print(f"against the key: refused {s['refused_of_planted']} of {s['planted_refusals']}, wrongly refused "
                      f"{s['wrongly_refused']} of {s['keyed_allows']}, exact reasons {s['reason_sets_exact']}")
            return 0
        if cmd == "log":
            for e in dlog.read(args[0]):
                print(sentence(e))
            return 0
        if cmd == "verify":
            ok, info = dlog.verify(args[0])
            print(f"chain holds: {info} lines" if ok else f"BROKEN: {info}")
            return 0 if ok else 1
        if cmd == "serve":
            from .server import serve
            serve(int(_opt(args, "--port", "8783")))
            return 0
    except FilesError as ex:
        print("Refused:")
        for e in ex.errors:
            print("  " + e)
        return 1
    print(__doc__)
    return 1
