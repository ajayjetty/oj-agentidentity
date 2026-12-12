"""The decision: one tool call checked against the agent's identity and grants (docs/ARCHITECTURE.md, rules).

Deterministic and typed: exact equality and set inclusion on typed fields. It reads no question, prompt, answer
or free text. `decide` returns a decision dict; it never runs the tool and never changes any file.
"""
import posixpath
import string
from urllib.parse import urlsplit

from .files import ACCESS_RANK, DATA_KINDS, parse_time
from .sign import verify_call, verify_delegation

ENVELOPE_TEXT = ("call_id", "agent_id", "key_id", "grant_id", "tool", "nonce", "signature")
CODES = ("bad_request", "unknown_key", "key_not_this_agent", "key_revoked", "bad_signature", "replayed_call",
         "agent_not_active", "unknown_grant", "grant_not_this_agent", "grant_revoked", "grant_expired",
         "grant_not_yet_valid", "principal_not_granted", "unknown_tool", "tool_not_granted", "bad_arguments",
         "data_not_granted", "recipient_not_granted", "account_not_granted", "host_not_granted", "path_not_granted",
         "delegation_invalid", "delegation_not_allowed", "delegation_principal_mismatch",
         "upstream_grant_expired", "delegation_exceeds_grant", "call_exceeds_delegation")
WRITE_NEEDS = {"read": "read", "write": "read_write"}
LOCAL_CHARS = set(string.ascii_letters + string.digits + "._+-")
DOMAIN_CHARS = set(string.ascii_letters + string.digits + ".-")
LIMIT_CODE = {"recipient": "recipient_not_granted", "account": "account_not_granted", "url": "host_not_granted",
              "path": "path_not_granted"}


def parse_recipient(v):
    """'name@domain' with exactly one '@' and plain characters, domain lowercased; or None."""
    if not isinstance(v, str) or v.count("@") != 1:
        return None
    local, domain = v.split("@")
    if not local or not domain or not set(local) <= LOCAL_CHARS or not set(domain) <= DOMAIN_CHARS:
        return None
    if domain.startswith(".") or domain.endswith(".") or ".." in domain:
        return None
    return local + "@" + domain.lower()


def parse_host(v):
    """The host of an http or https URL, read by the standard URL parser; None for anything a browser could read
    differently (backslash, space, control characters, a user name before the host)."""
    if not isinstance(v, str) or any(c in v for c in "\\ \t\r\n") or any(ord(c) < 32 for c in v):
        return None
    try:
        u = urlsplit(v)
        host = u.hostname
        _port = u.port
    except ValueError:
        return None
    if u.scheme not in ("http", "https") or not host or u.username is not None or u.password is not None:
        return None
    return host


def limit_failures(perm, resources):
    """[(code, value)] for each resource outside the permission's allowlists. `perm` is {limit field: values}."""
    out = []
    for res in resources:
        kind = res["kind"]
        if kind == "recipient":
            addr = res["value"]
            ok = addr in [a if parse_recipient(a) is None else parse_recipient(a) for a in perm.get("recipients", [])] \
                or addr.split("@")[1] in [d.lower() for d in perm.get("recipient_domains", [])]
        elif kind == "account":
            ok = res["value"] in perm.get("accounts", [])
        elif kind == "url":
            ok = res["value"] in [h.lower() for h in perm.get("hosts", [])]
        elif kind == "path" and "paths" in perm:
            ok = posixpath.normpath(res["value"]) in [posixpath.normpath(x) for x in perm["paths"]]
        else:
            ok = True
        if not ok:
            out.append((LIMIT_CODE[kind], res["value"]))
    return out


def resource_domain(registry, kind, name):
    """The R3-1 rule: tables by exact name; paths normalised, longest prefix wins; outside the root is no domain."""
    if kind == "table":
        for d in registry.domains:
            if name in d.tables:
                return d.name
        return None
    norm = posixpath.normpath(name)
    if norm.startswith("/") or norm == ".." or norm.startswith("../"):
        return None
    best, best_len = None, -1
    for d in registry.domains:
        for p in d.paths:
            if norm.startswith(p) and len(p) > best_len:
                best, best_len = d.name, len(p)
    return best


def _r(code, field, found, allowed, message):
    return {"code": code, "field": field, "found": found, "allowed": allowed, "message": message}


def ptext(p):
    if not isinstance(p, dict):
        return "none"
    return f"{p.get('type')} {p.get('id')}"


def covers(world, grant, p):
    """Does the grant's principal cover the call's principal? Groups come from the directory, never the call."""
    if not isinstance(p, dict):
        return False
    gtype, gid = grant.principal
    ptype, pid = p.get("type"), p.get("id")
    if gtype == "user":
        return ptype == "user" and pid == gid
    if gtype == "service":
        return ptype == "service" and pid == gid
    if gtype == "group":
        return ptype == "user" and pid in world.users and gid in world.users[pid]
    return False


def _in_time(grant, at):
    if at < grant.valid_from:
        return "grant_not_yet_valid"
    if at > grant.valid_until:
        return "grant_expired"
    return None


def _scope_of(obj):
    """(tools set, {domain: access}) from a delegation scope, or None if malformed."""
    s = obj.get("scope") if isinstance(obj, dict) else None
    if not isinstance(s, dict) or not isinstance(s.get("tools"), list) or not isinstance(s.get("data"), list):
        return None
    if not all(isinstance(t, str) for t in s["tools"]):
        return None
    data = {}
    for item in s["data"]:
        if not isinstance(item, dict) or not isinstance(item.get("domain"), str) or item.get("access") not in ACCESS_RANK:
            return None
        data[item["domain"]] = item["access"]
    return set(s["tools"]), data


def _scope_within(inner, outer):
    """What `inner` gives that `outer` does not: a list of text items (empty when inside)."""
    tools_i, data_i = inner
    tools_o, data_o = outer
    extra = sorted("tool " + t for t in tools_i - tools_o)
    for dm, a in sorted(data_i.items()):
        if dm not in data_o:
            extra.append(f"{dm} ({a})")
        elif ACCESS_RANK[a] > ACCESS_RANK[data_o[dm]]:
            extra.append(f"{dm} ({a}, held {data_o[dm]})")
    return extra


def _resources(world, tool, args):
    """[(name, kind, access, domain)] from the tool's declared resource arguments, or (None, bad_arg_names)."""
    out, bad = [], []
    for r in tool.resources:
        v = args.get(r["arg"])
        values = v if isinstance(v, list) and r["kind"] == "recipient" else [v]
        if not values or not all(isinstance(x, str) and x for x in values):
            bad.append(r["arg"])
            continue
        for x in values:
            if r["kind"] in DATA_KINDS:
                out.append({"resource": x if r["kind"] == "path" else "table:" + x, "kind": r["kind"],
                            "access": r["access"], "domain": resource_domain(world.registry, r["kind"], x), "value": x})
                continue
            val = parse_recipient(x) if r["kind"] == "recipient" else parse_host(x) if r["kind"] == "url" else x
            if val is None:
                bad.append(r["arg"])
                continue
            out.append({"resource": f"{r['kind']}:{x}", "kind": r["kind"], "access": None, "domain": None, "value": val})
    return out, bad


def _shape_errors(env):
    errs = []
    if not isinstance(env, dict):
        return ["the envelope must be an object"]
    for f in ENVELOPE_TEXT:
        if not isinstance(env.get(f), str) or not env.get(f):
            errs.append(f"'{f}' must be non-empty text")
    p = env.get("principal")
    if not isinstance(p, dict) or not isinstance(p.get("type"), str) or not isinstance(p.get("id"), str):
        errs.append("'principal' must be an object with text 'type' and 'id'")
    if not isinstance(env.get("args"), dict):
        errs.append("'args' must be an object")
    if not isinstance(env.get("delegations"), list) or not all(isinstance(d, dict) for d in env.get("delegations") or []):
        errs.append("'delegations' must be a list of objects")
    return errs


def decide(world, env, at, seen_nonces):
    """Decide one call. `at` is the gate's time (text with offset); `seen_nonces` is the gate's set of nonces,
    which this function reads and, for a call whose identity is proven, adds to. Returns the decision dict."""
    reasons, resources = [], []
    when = parse_time(at)
    shape = _shape_errors(env)
    if when is None:
        shape.append("the gate's time must be a time with an offset")
    if shape:
        reasons.append(_r("bad_request", "envelope", shape, [], "The call was refused: " + "; ".join(shape) + "."))
        return _decision(env, at, reasons, resources)

    aid, kid, gid, tname = env["agent_id"], env["key_id"], env["grant_id"], env["tool"]
    p = env["principal"]

    # identity
    key = world.keys.get(kid)
    if key is None:
        reasons.append(_r("unknown_key", "key_id", [kid], [], f"Key {kid} is not on file."))
    else:
        if key.agent_id != aid:
            reasons.append(_r("key_not_this_agent", "key_id", [aid], [key.agent_id],
                              f"Key {kid} belongs to {key.agent_id}, but the call says it is {aid}."))
        if key.status != "active":
            reasons.append(_r("key_revoked", "key_id", [kid], [], f"Key {kid} is revoked."))
        if not verify_call(key.secret, env):
            reasons.append(_r("bad_signature", "signature", [kid], [],
                              f"The signature does not match this call under key {kid}: the call was changed or not signed by it."))
        elif env["nonce"] in seen_nonces:
            reasons.append(_r("replayed_call", "nonce", [env["nonce"]], [],
                              f"Nonce {env['nonce']} was already used: this call was sent before."))
    if reasons:
        return _decision(env, at, reasons, resources)
    seen_nonces.add(env["nonce"])

    # agent
    entry = world.registry.agents.get(aid)
    if entry is None or entry.status != "active":
        why = "has no registry entry" if entry is None else "is retired in the registry"
        reasons.append(_r("agent_not_active", "agent_id", [aid], [], f"Agent {aid} {why}."))
        return _decision(env, at, reasons, resources)

    # grant
    grant = world.grants.get(gid)
    if grant is None:
        reasons.append(_r("unknown_grant", "grant_id", [gid], [], f"Grant {gid} is not on file."))
        return _decision(env, at, reasons, resources)
    if grant.agent_id != aid:
        reasons.append(_r("grant_not_this_agent", "grant_id", [aid], [grant.agent_id],
                          f"Grant {gid} belongs to {grant.agent_id}, not {aid}."))
        return _decision(env, at, reasons, resources)
    if grant.status != "active":
        reasons.append(_r("grant_revoked", "status", [gid], [], f"Grant {gid} is revoked."))
    t = _in_time(grant, when)
    if t == "grant_expired":
        reasons.append(_r(t, "valid_until", [at], [grant.raw["valid_until"]],
                          f"Grant {gid} ended at {grant.raw['valid_until']}; the call came at {at}."))
    elif t == "grant_not_yet_valid":
        reasons.append(_r(t, "valid_from", [at], [grant.raw["valid_from"]],
                          f"Grant {gid} starts at {grant.raw['valid_from']}; the call came at {at}."))
    if not covers(world, grant, p):
        gp = f"{grant.principal[0]} {grant.principal[1]}"
        reasons.append(_r("principal_not_granted", "principal", [ptext(p)], [gp],
                          f"Grant {gid} acts for {gp}; the call acts for {ptext(p)}."))
    tool = world.tools.get(tname)
    if tool is None:
        reasons.append(_r("unknown_tool", "tool", [tname], sorted(world.tools), f"Tool {tname!r} is not in the tools file."))
    else:
        if tname not in grant.tools:
            reasons.append(_r("tool_not_granted", "tools", [tname], list(grant.tools),
                              f"Grant {gid} allows {', '.join(grant.tools) or 'no tools'}; the call used {tname}."))
        resources, bad = _resources(world, tool, env["args"])
        if bad:
            reasons.append(_r("bad_arguments", "args", bad, [],
                              f"{tname} needs text in argument(s) {', '.join(bad)}."))
        outside = []
        for res in [x for x in resources if x["kind"] in DATA_KINDS]:
            dm = res["domain"]
            if dm is None:
                outside.append((res["resource"], "in no domain"))
            elif dm not in grant.data:
                outside.append((res["resource"], f"in {dm}, not in the grant"))
            elif ACCESS_RANK[WRITE_NEEDS[res["access"]]] > ACCESS_RANK[grant.data[dm]]:
                outside.append((res["resource"], f"a write in {dm}, which the grant allows read only"))
        if outside:
            reasons.append(_r("data_not_granted", "data", [o[0] for o in outside],
                              [f"{dm} ({a})" for dm, a in sorted(grant.data.items())],
                              f"Outside grant {gid}: " + "; ".join(f"{r} ({w})" for r, w in outside) + "."))
        if tname in grant.permissions:
            perm = grant.permissions[tname]
            fails = limit_failures(perm, resources)
            for code in ("recipient_not_granted", "account_not_granted", "host_not_granted", "path_not_granted"):
                vals = [v for c, v in fails if c == code]
                if vals:
                    field = {"recipient_not_granted": "recipients", "account_not_granted": "accounts",
                             "host_not_granted": "hosts", "path_not_granted": "paths"}[code]
                    allowed = (perm.get("recipients", []) + ["@" + d for d in perm.get("recipient_domains", [])]
                               if field == "recipients" else perm.get(field, []))
                    what = {"recipients": "send to", "accounts": "pay or touch account", "hosts": "reach host",
                            "paths": "touch file"}[field]
                    reasons.append(_r(code, field, vals, allowed,
                                      f"Grant {gid} lets {tname} {what} only {', '.join(allowed)}; the call asked for "
                                      f"{', '.join(vals)}."))

    # chain
    dlist = env["delegations"]
    if dlist:
        reasons += _chain(world, env, when, at, aid, p, tname, resources)
    return _decision(env, at, reasons, resources)


def _chain(world, env, when, at, aid, p, tname, resources):
    dlist = env["delegations"]
    invalid = []
    for i, d in enumerate(dlist, 1):
        k = world.keys.get(d.get("from_key"))
        g = world.grants.get(d.get("from_grant"))
        if _scope_of(d) is None:
            invalid.append(f"hop {i}: scope is malformed")
        if k is None or k.agent_id != d.get("from_agent") or k.status != "active":
            invalid.append(f"hop {i}: key {d.get('from_key')} is unknown, revoked or not {d.get('from_agent')}'s")
        elif not verify_delegation(k.secret, d):
            invalid.append(f"hop {i}: signature does not match key {d.get('from_key')}")
        if g is None or g.agent_id != d.get("from_agent") or g.status != "active":
            invalid.append(f"hop {i}: grant {d.get('from_grant')} is unknown, revoked or not {d.get('from_agent')}'s")
        nxt = dlist[i].get("from_agent") if i < len(dlist) else aid
        if d.get("to_agent") != nxt:
            invalid.append(f"hop {i}: hands to {d.get('to_agent')}, but the next agent is {nxt}")
    if invalid:
        return [_r("delegation_invalid", "delegations", invalid, [], "The hand-off chain cannot be trusted: "
                   + "; ".join(invalid) + ".")]
    out = {}
    held = None  # running intersection of scopes
    for i, d in enumerate(dlist, 1):
        g = world.grants[d["from_grant"]]
        scope = _scope_of(d)
        if d["to_agent"] not in g.may_delegate_to:
            out.setdefault("delegation_not_allowed", []).append(
                (f"hop {i}: {d['from_agent']} to {d['to_agent']}", g.may_delegate_to))
        if d.get("principal") != {"type": p["type"], "id": p["id"]} or not covers(world, g, d.get("principal")):
            out.setdefault("delegation_principal_mismatch", []).append(
                (f"hop {i}: {ptext(d.get('principal'))}", [ptext(p)]))
        if _in_time(g, when):
            out.setdefault("upstream_grant_expired", []).append(
                (f"hop {i}: {g.grant_id}", [g.raw["valid_from"] + " to " + g.raw["valid_until"]]))
        extra = _scope_within(scope, (set(g.tools), dict(g.data)))
        if held is not None:
            extra += [x for x in _scope_within(scope, held) if x not in extra]
        if extra:
            out.setdefault("delegation_exceeds_grant", []).append((f"hop {i}: " + ", ".join(extra), []))
        held = scope if held is None else (held[0] & scope[0],
                                           {dm: min(a, held[1][dm], key=ACCESS_RANK.get)
                                            for dm, a in scope[1].items() if dm in held[1]})
    used_tools = {tname}
    used_data = {}
    for res in resources:
        if res["domain"] is not None:
            need = WRITE_NEEDS[res["access"]]
            if ACCESS_RANK[need] > ACCESS_RANK.get(used_data.get(res["domain"]), 0):
                used_data[res["domain"]] = need
    over = _scope_within((used_tools, used_data), held)
    unknown_domain = [r["resource"] for r in resources if r["kind"] in DATA_KINDS and r["domain"] is None]
    for i, d in enumerate(dlist, 1):
        perm = world.grants[d["from_grant"]].permissions.get(tname)
        if perm is not None:
            over += [f"hop {i}: {v} outside {d['from_grant']}" for _c, v in limit_failures(perm, resources)]
    if over or unknown_domain:
        out["call_exceeds_delegation"] = [(", ".join(over + unknown_domain), [])]
    reasons = []
    allowed_scope = sorted("tool " + t for t in held[0]) + [f"{dm} ({a})" for dm, a in sorted(held[1].items())]
    for code in ("delegation_not_allowed", "delegation_principal_mismatch", "upstream_grant_expired",
                 "delegation_exceeds_grant", "call_exceeds_delegation"):
        if code in out:
            found = [x[0] for x in out[code]]
            allowed = allowed_scope if code == "call_exceeds_delegation" else sorted({a for x in out[code] for a in x[1]})
            reasons.append(_r(code, "delegations", found, allowed, f"{code.replace('_', ' ')}: " + "; ".join(found) + "."))
    return reasons


def _decision(env, at, reasons, resources):
    e = env if isinstance(env, dict) else {}
    p = e.get("principal")
    chain = [d.get("from_agent") for d in e.get("delegations") or [] if isinstance(d, dict)]
    return {"call_id": e.get("call_id"), "at": at, "agent_id": e.get("agent_id"), "key_id": e.get("key_id"),
            "grant_id": e.get("grant_id"), "principal": ptext(p) if isinstance(p, dict) else "none",
            "tool": e.get("tool"), "resources": resources, "chain": chain + ([e.get("agent_id")] if chain else []),
            "decision": "deny" if reasons else "allow", "reasons": reasons}
