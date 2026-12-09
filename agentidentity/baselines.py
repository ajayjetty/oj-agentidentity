"""Baselines (docs/EVALUATION.md). Each returns "allow" or "deny" for an envelope; none is used in the product.

B0: no gate. B1: one shared key whose rights are the union of every active grant. B2: the R3-1 registry entry
checked at call time (agent, tool, data, principal against acts_for using the groups the call states), with no
keys, no time and no chain.
"""
from .engine import ACCESS_RANK, WRITE_NEEDS, resource_domain


def _resources(world, env):
    tool = world.tools.get(env.get("tool")) if isinstance(env, dict) else None
    args = env.get("args") if isinstance(env, dict) and isinstance(env.get("args"), dict) else {}
    out = []
    for r in tool.resources if tool else []:
        v = args.get(r["arg"])
        if isinstance(v, str) and v:
            out.append((resource_domain(world.registry, r["kind"], v), WRITE_NEEDS[r["access"]]))
    return out


def b0(world, env):
    return "allow"


def b1(world, env):
    tools, data = set(), {}
    for g in world.grants.values():
        if g.status != "active":
            continue
        tools |= set(g.tools)
        for dm, a in g.data.items():
            if ACCESS_RANK[a] > ACCESS_RANK.get(data.get(dm), 0):
                data[dm] = a
    if not isinstance(env, dict) or env.get("tool") not in tools:
        return "deny"
    for dm, need in _resources(world, env):
        if dm is None or ACCESS_RANK[need] > ACCESS_RANK.get(data.get(dm), 0):
            return "deny"
    return "allow"


def b2(world, env):
    if not isinstance(env, dict):
        return "deny"
    entry = world.registry.agents.get(env.get("agent_id"))
    if entry is None or entry.status != "active" or env.get("tool") not in entry.tools:
        return "deny"
    for dm, need in _resources(world, env):
        if dm is None or dm not in entry.data or ACCESS_RANK[need] > ACCESS_RANK[entry.data[dm]]:
            return "deny"
    p = env.get("principal")
    if not isinstance(p, dict):
        return "deny"
    if p.get("type") == "user":
        ok = ("user", p.get("id")) in entry.acts_for or any(("group", g) in entry.acts_for for g in p.get("groups") or [])
        # R3-1 reads groups from the trace; a call that states no groups is checked by the directory instead
        if not ok and "groups" not in p:
            ok = any(("group", g) in entry.acts_for for g in world.users.get(p.get("id"), []))
    elif p.get("type") == "service":
        ok = ("service", p.get("id")) in entry.acts_for
    else:
        ok = False
    return "allow" if ok else "deny"


BASELINES = {"B0 no gate": b0, "B1 one shared key": b1, "B2 registry at call time": b2}
