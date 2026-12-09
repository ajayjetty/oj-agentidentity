"""The gate: decide, log, then run the tool only when allowed (docs/ARCHITECTURE.md, steps 7 to 10).

Allowed calls are written as run traces in the R3-1 format so the agent registry checker can audit the same runs.
A refused call does not reach the executor; the agent gets the refusal and its reasons as the tool result.
"""
import datetime
import json
import os

from .engine import decide
from .log import DecisionLog
from .sign import sign_call, sign_delegation


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


class Gate:
    def __init__(self, world, log_path, trace_dir=None, clock=utc_now):
        self.world = world
        self.log = DecisionLog(log_path)
        self.trace_dir = trace_dir
        self.clock = clock
        self.seen_nonces = set()
        self.traces = {}  # (run_id, agent_id, principal) -> trace dict
        self.ran = []  # call ids that reached the executor

    def call(self, env, executor, run_id="run", at=None):
        """Decide `env`; run `executor(tool, args)` only on allow. Returns (log entry, tool result or None)."""
        at = at or self.clock()
        entry = self.log.append(decide(self.world, env, at, self.seen_nonces))
        result = None
        if entry["decision"] == "allow":
            self.ran.append(entry["call_id"])
            result = executor(env["tool"], env["args"])
        self._trace(run_id, env, entry)
        return entry, result

    def _trace(self, run_id, env, entry):
        aid = env.get("agent_id") if isinstance(env, dict) else None
        if not isinstance(aid, str):
            return
        # one trace per run, agent and principal: an R3-1 trace has one principal, and a run may hold calls for
        # several (held-out h25, 2026-12-09: a refused call's principal had been written for a later allowed call)
        p = env.get("principal") if isinstance(env.get("principal"), dict) else None
        pkey = (p.get("type"), p.get("id")) if p else None
        key = (run_id, aid, pkey)
        if key not in self.traces:
            obo = None
            if p:
                obo = {"type": p.get("type"), "id": p.get("id")}
                if p.get("type") == "user":
                    obo["groups"] = list(self.world.users.get(p.get("id"), []))
            same = sum(1 for k in self.traces if k[:2] == (run_id, aid))
            self.traces[key] = {"id": f"{run_id}-{aid}" + (f"-{same + 1}" if same else ""), "time_utc": entry["at"],
                                "agent_id": aid, "on_behalf_of": obo, "steps": []}
        t = self.traces[key]
        n = len(t["steps"]) + 1
        if entry["decision"] == "allow":
            res = entry["resources"]
            t["steps"].append({"n": n, "name": f"tool: {env['tool']}", "component": "agentidentity.gate", "model": "none",
                               "input": {"call_id": entry["call_id"]}, "output": {"decision_id": entry["decision_id"]},
                               "reads": [r["resource"] for r in res if r["access"] == "read"],
                               "writes": [r["resource"] for r in res if r["access"] == "write"],
                               "schema_check": "passed"})
        else:
            t["steps"].append({"n": n, "name": "permission check: refused", "component": "agentidentity.gate",
                               "model": "none", "input": {"call_id": entry["call_id"]},
                               "output": {"decision_id": entry["decision_id"],
                                          "codes": [r["code"] for r in entry["reasons"]]}})

    def write_traces(self):
        if not self.trace_dir:
            return []
        os.makedirs(self.trace_dir, exist_ok=True)
        paths = []
        for t in self.traces.values():
            path = os.path.join(self.trace_dir, t["id"] + ".json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(t, f, indent=1, ensure_ascii=False)
            paths.append(path)
        return paths


class Agent:
    """What the calling code holds for one agent: its id and key. It signs envelopes and delegations."""

    def __init__(self, world, agent_id, key_id):
        self.world, self.agent_id, self.key_id = world, agent_id, key_id
        self._secret = world.keys[key_id].secret
        self._n = 0

    def envelope(self, grant_id, principal, tool, args, delegations=(), call_id=None):
        self._n += 1
        call_id = call_id or f"{self.agent_id}-{self._n}"
        env = {"call_id": call_id, "agent_id": self.agent_id, "key_id": self.key_id, "grant_id": grant_id,
               "principal": principal, "tool": tool, "args": args, "nonce": f"{call_id}-{os.urandom(6).hex()}",
               "delegations": list(delegations)}
        env["signature"] = sign_call(self._secret, env)
        return env

    def delegate(self, grant_id, to_agent, principal, tools, data):
        d = {"from_agent": self.agent_id, "from_key": self.key_id, "from_grant": grant_id, "to_agent": to_agent,
             "principal": principal, "scope": {"tools": list(tools), "data": list(data)},
             "nonce": os.urandom(6).hex()}
        d["signature"] = sign_delegation(self._secret, d)
        return d
