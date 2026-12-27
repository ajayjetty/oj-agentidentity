"""Loads the four files (registry, keys, grants, tools) and checks them by code (docs/ARCHITECTURE.md, step 5).

Any fault refuses the file with every reason. A grant wider than its agent's registry entry is a fault.
"""
import datetime
import json
import os
from dataclasses import dataclass, field

from . import registry as reg

ACCESS_RANK = {"read": 1, "read_write": 2}
KEY_STATUSES = ("active", "revoked")
GRANT_STATUSES = ("active", "revoked")
PRINCIPAL_TYPES = ("user", "group", "service")
DATA_KINDS = ("path", "table")  # checked against data domains, with read or write access
VALUE_KINDS = ("recipient", "account", "url")  # checked against the permission's allowlists
RESOURCE_KINDS = DATA_KINDS + VALUE_KINDS
RESOURCE_ACCESS = ("read", "write")
# which permission limit fields hold the allowlist for each kind of argument
LIMITS_FOR_KIND = {"recipient": ("recipients", "recipient_domains"), "account": ("accounts",), "url": ("hosts",),
                   "path": ("paths",)}
LIMIT_FIELDS = ("recipients", "recipient_domains", "accounts", "hosts", "paths")


class FilesError(Exception):
    def __init__(self, errors):
        self.errors = errors
        super().__init__("refused: " + "; ".join(errors))


def parse_time(v):
    """A UTC time with an explicit offset, or None."""
    if not isinstance(v, str):
        return None
    try:
        t = datetime.datetime.fromisoformat(v)
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


@dataclass
class Key:
    key_id: str
    agent_id: str
    secret: str
    status: str


@dataclass
class Grant:
    grant_id: str
    agent_id: str
    status: str
    principal: tuple  # (type, id)
    permissions: dict  # tool name -> {limit field: list of allowed values}
    data: dict  # domain -> access
    valid_from: datetime.datetime
    valid_until: datetime.datetime
    may_delegate_to: list
    raw: dict = field(repr=False, default=None)

    @property
    def tools(self):
        """The tool names this grant has a permission for."""
        return list(self.permissions)


@dataclass
class Tool:
    name: str
    resources: list  # [{"arg", "kind", "access"}]


@dataclass
class World:
    registry: object
    keys: dict
    grants: dict
    tools: dict
    users: dict  # user id -> list of groups
    services: list
    folder: str = ""


def _parse_keys(data, errs):
    keys = {}
    if not isinstance(data, dict) or data.get("keys_version") != 1 or not isinstance(data.get("keys"), list):
        errs.append("keys: needs 'keys_version' 1 and a 'keys' list")
        return keys
    for i, k in enumerate(data["keys"]):
        w = f"keys[{i}]"
        if not isinstance(k, dict):
            errs.append(f"{w}: must be an object")
            continue
        for f in ("key_id", "agent_id", "secret"):
            if not isinstance(k.get(f), str) or not k.get(f):
                errs.append(f"{w}: '{f}' must be non-empty text")
        if k.get("status") not in KEY_STATUSES:
            errs.append(f"{w}: 'status' must be one of {list(KEY_STATUSES)}")
        try:
            bytes.fromhex(k.get("secret") or "")
        except ValueError:
            errs.append(f"{w}: 'secret' must be hex")
        if k.get("key_id") in keys:
            errs.append(f"{w}: key_id '{k.get('key_id')}' appears twice")
        keys[k.get("key_id")] = Key(k.get("key_id"), k.get("agent_id"), k.get("secret"), k.get("status"))
    return keys


def _parse_tools(data, errs):
    tools = {}
    if not isinstance(data, dict) or data.get("tools_version") != 1 or not isinstance(data.get("tools"), list):
        errs.append("tools: needs 'tools_version' 1 and a 'tools' list")
        return tools
    for i, t in enumerate(data["tools"]):
        w = f"tools[{i}]"
        if not isinstance(t, dict) or not isinstance(t.get("name"), str) or not t.get("name"):
            errs.append(f"{w}: needs a 'name'")
            continue
        res = t.get("resources")
        if not isinstance(res, list):
            errs.append(f"{w}: 'resources' must be a list")
            res = []
        for r in res:
            if not isinstance(r, dict) or not isinstance(r.get("arg"), str) or r.get("kind") not in RESOURCE_KINDS:
                errs.append(f"{w}: each resource needs 'arg' and 'kind' in {list(RESOURCE_KINDS)}")
            elif r["kind"] in DATA_KINDS and r.get("access") not in RESOURCE_ACCESS:
                errs.append(f"{w}: a {r['kind']} resource needs 'access' in {list(RESOURCE_ACCESS)}")
        if t["name"] in tools:
            errs.append(f"{w}: tool '{t['name']}' appears twice")
        tools[t["name"]] = Tool(t["name"], [r for r in res if isinstance(r, dict)])
    return tools


def principal_in_entry(entry, ptype, pid, users):
    """Is a grant's principal inside the registry entry's acts_for?"""
    if (ptype, pid) in entry.acts_for:
        return True
    if ptype == "user":
        return any(("group", g) in entry.acts_for for g in users.get(pid, []))
    return False


def _parse_grants(data, registry, tools, errs):
    grants, users, services = {}, {}, []
    if not isinstance(data, dict) or data.get("grants_version") != 1 or not isinstance(data.get("grants"), list):
        errs.append("grants: needs 'grants_version' 1 and a 'grants' list")
        return grants, users, services
    directory = data.get("directory")
    if not isinstance(directory, dict):
        errs.append("grants: needs a 'directory' with 'users' and 'services'")
        directory = {}
    for u in directory.get("users") or []:
        if not isinstance(u, dict) or not isinstance(u.get("id"), str) or not isinstance(u.get("groups"), list):
            errs.append("directory: each user needs an 'id' and a 'groups' list")
            continue
        if u["id"] in users:
            errs.append(f"directory: user '{u['id']}' appears twice")
        users[u["id"]] = [g for g in u["groups"] if isinstance(g, str)]
    services = [s for s in directory.get("services") or [] if isinstance(s, str)]
    for i, g in enumerate(data["grants"]):
        w = f"grants[{i}]"
        if not isinstance(g, dict):
            errs.append(f"{w}: must be an object")
            continue
        gid = g.get("grant_id")
        if not isinstance(gid, str) or not gid:
            errs.append(f"{w}: 'grant_id' must be non-empty text")
            continue
        w = f"grant '{gid}'"
        aid = g.get("agent_id")
        entry = registry.agents.get(aid)
        if entry is None:
            errs.append(f"{w}: agent '{aid}' is not in the registry")
        if g.get("status") not in GRANT_STATUSES:
            errs.append(f"{w}: 'status' must be one of {list(GRANT_STATUSES)}")
        p = g.get("principal")
        if not isinstance(p, dict) or p.get("type") not in PRINCIPAL_TYPES or not isinstance(p.get("id"), str) or not p["id"]:
            errs.append(f"{w}: 'principal' needs 'type' in {list(PRINCIPAL_TYPES)} and an 'id'")
            p = {"type": None, "id": None}
        elif p["type"] == "user" and p["id"] not in users:
            errs.append(f"{w}: user '{p['id']}' is not in the directory")
        elif p["type"] == "service" and p["id"] not in services:
            errs.append(f"{w}: service '{p['id']}' is not in the directory")
        perms = {}
        if "tools" in g:
            errs.append(f"{w}: 'tools' as a list of names is the removed shape (version 0.1); use 'permissions' "
                        "(python3 -m agentidentity migrate-grants converts it)")
        if not isinstance(g.get("permissions"), list):
            errs.append(f"{w}: 'permissions' must be a list")
        for j, pm in enumerate(g.get("permissions") if isinstance(g.get("permissions"), list) else []):
            pw = f"{w} permission[{j}]"
            if not isinstance(pm, dict) or not isinstance(pm.get("tool"), str) or not pm.get("tool"):
                errs.append(f"{pw}: needs a 'tool'")
                continue
            t = pm["tool"]
            pw = f"{w} permission '{t}'"
            extra = [k for k in pm if k != "tool" and k not in LIMIT_FIELDS]
            if extra:
                errs.append(f"{pw}: unknown field(s) {extra}; limits are {list(LIMIT_FIELDS)}")
            limits = {}
            for k in LIMIT_FIELDS:
                if k in pm:
                    v = pm[k]
                    if not isinstance(v, list) or not v or not all(isinstance(x, str) and x for x in v):
                        errs.append(f"{pw}: '{k}' must be a non-empty list of text values")
                        continue
                    limits[k] = list(v)
            tdef = tools.get(t)
            if tdef is not None:
                kinds = {r["kind"] for r in tdef.resources if isinstance(r, dict)}
                for kind in VALUE_KINDS:
                    if kind in kinds and not any(f in limits for f in LIMITS_FOR_KIND[kind]):
                        errs.append(f"{pw}: {t} takes a {kind}, so the permission must name its allowed "
                                    + " or ".join(LIMITS_FOR_KIND[kind]))
                for f in limits:
                    if not any(f in LIMITS_FOR_KIND[kd] for kd in kinds if kd in LIMITS_FOR_KIND):
                        errs.append(f"{pw}: '{f}' does not apply: {t} takes no argument it limits")
            if t in perms:
                errs.append(f"{pw}: appears twice")
            perms[t] = limits
        gtools = list(perms)
        gdata = {}
        for item in g.get("data") if isinstance(g.get("data"), list) else []:
            if not isinstance(item, dict) or item.get("access") not in ACCESS_RANK or not isinstance(item.get("domain"), str):
                errs.append(f"{w}: each data item needs a 'domain' and 'access' in {list(ACCESS_RANK)}")
                continue
            if item["domain"] not in registry.domain_names():
                errs.append(f"{w}: domain '{item['domain']}' is not in the registry")
            gdata[item["domain"]] = item["access"]
        if not isinstance(g.get("data"), list):
            errs.append(f"{w}: 'data' must be a list")
        frm, until = parse_time(g.get("valid_from")), parse_time(g.get("valid_until"))
        if frm is None or until is None:
            errs.append(f"{w}: 'valid_from' and 'valid_until' must be times with an offset, like 2026-12-01T00:00:00+00:00")
        elif until < frm:
            errs.append(f"{w}: 'valid_until' is before 'valid_from'")
        deleg = g.get("may_delegate_to")
        if not isinstance(deleg, list) or not all(isinstance(a, str) for a in deleg):
            errs.append(f"{w}: 'may_delegate_to' must be a list of agent ids")
            deleg = []
        for a in deleg:
            if a not in registry.agents:
                errs.append(f"{w}: may delegate to '{a}', which is not in the registry")
        for f in ("granted_by", "granted_on"):
            if not isinstance(g.get(f), str) or not g.get(f):
                errs.append(f"{w}: '{f}' must be non-empty text")
        for t in gtools:
            if t not in tools:
                errs.append(f"{w}: tool '{t}' is not in the tools file")
        if entry is not None:
            for t in gtools:
                if t not in entry.tools:
                    errs.append(f"{w}: tool '{t}' is wider than the registry entry of '{aid}'")
            for dm, a in gdata.items():
                if dm not in entry.data:
                    errs.append(f"{w}: domain '{dm}' is wider than the registry entry of '{aid}'")
                elif ACCESS_RANK[a] > ACCESS_RANK.get(entry.data[dm], 0):
                    errs.append(f"{w}: '{a}' on '{dm}' is wider than the registry entry of '{aid}'")
            if p.get("type") and not principal_in_entry(entry, p["type"], p["id"], users):
                errs.append(f"{w}: principal {p['type']} '{p['id']}' is outside the registry entry's acts_for")
        if gid in grants:
            errs.append(f"{w}: grant_id appears twice")
        grants[gid] = Grant(gid, aid, g.get("status"), (p.get("type"), p.get("id")), perms, gdata,
                            frm, until, list(deleg), g)
    return grants, users, services


def _read(path, errs, label):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        errs.append(f"{label}: file not found: {path}")
    except json.JSONDecodeError as ex:
        errs.append(f"{label}: not valid JSON: {ex}")
    return None


def load_world(folder):
    """registry.json, keys.json, grants.json and tools.json from one folder. Raises FilesError with every reason."""
    names = ("registry.json", "keys.json", "grants.json", "tools.json")
    missing = [n for n in names if not os.path.isfile(os.path.join(folder, n))]
    if missing:
        raise FilesError([f"folder '{folder}' is missing {', '.join(missing)}; it needs {', '.join(names)}"])
    errs = []
    try:
        registry = reg.load(os.path.join(folder, "registry.json"))
    except (reg.RegistryError, FileNotFoundError) as ex:
        raise FilesError(["registry: " + e for e in getattr(ex, "errors", [str(ex)])])
    keys = _parse_keys(_read(os.path.join(folder, "keys.json"), errs, "keys"), errs)
    tools = _parse_tools(_read(os.path.join(folder, "tools.json"), errs, "tools"), errs)
    grants, users, services = _parse_grants(_read(os.path.join(folder, "grants.json"), errs, "grants"),
                                            registry, tools, errs)
    if errs:
        raise FilesError(errs)
    return World(registry, keys, grants, tools, users, services, folder)
