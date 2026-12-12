"""Commands. python3 -m agentidentity <command> ...

  check   FOLDER                          load registry, keys, grants and tools; print every fault
  decide  FOLDER ENVELOPE.json [--at T] [--log PATH]   decide one signed call and append it to the log
  replay  FOLDER [--log PATH]             replay a set's sequences through one gate (and score if it has a key)
  log     PATH                            print the decision log as plain sentences
  verify  PATH                            check the log's hash chain
  migrate-grants OLD.json TOOLS.json NEW.json   convert a version 0.1 grants file ('tools' list) to 'permissions';
                                          refuses any tool that takes a recipient, account or URL until limits are added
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


def migrate_grants(old_path, tools_path, new_path):
    from .files import VALUE_KINDS
    old = json.load(open(old_path))
    tools = {t["name"]: t for t in json.load(open(tools_path))["tools"]}
    if os.path.exists(new_path):
        print(f"{new_path} exists; choose a new file (nothing is overwritten)")
        return 1
    problems = []
    for g in old.get("grants", []):
        if "tools" not in g:
            continue
        for t in g["tools"]:
            kinds = {r.get("kind") for r in tools.get(t, {}).get("resources", [])}
            if kinds & set(VALUE_KINDS):
                problems.append(f"grant {g.get('grant_id')}: {t} takes a {', '.join(sorted(kinds & set(VALUE_KINDS)))}; "
                                "add its allowed values by hand")
        g["permissions"] = [{"tool": t} for t in g.pop("tools")]
    json.dump(old, open(new_path, "w"), indent=1, ensure_ascii=False)
    print(f"wrote {new_path}")
    for x in problems:
        print("  needs limits: " + x)
    return 0 if not problems else 2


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
        if cmd == "migrate-grants":
            return migrate_grants(args[0], args[1], args[2])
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
