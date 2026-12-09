"""The R3-1 registry loader, copied from OJ Agent Registry (agentregistry/registry.py, commit 1f53de4) so this
product installs on its own. The file shape is unchanged; see that repo for its documentation.
"""
import json
import re
from dataclasses import dataclass, field

STATUSES = ("active", "retired")
TOOL_KINDS = ("reads", "changes")
ACCESS = ("read", "read_write")
PRINCIPAL_TYPES = ("user", "group", "service")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")  # format check on a typed date field, not a reading of words


class RegistryError(Exception):
    def __init__(self, errors):
        self.errors = errors
        super().__init__("registry refused: " + "; ".join(errors))


@dataclass
class Domain:
    name: str
    owner: str
    paths: list
    tables: list


@dataclass
class Entry:
    agent_id: str
    purpose: str
    status: str
    owner: str
    reviewed_by: str
    reviewed_on: str
    models: list
    tools: dict  # name -> kind
    data: dict  # domain -> access
    acts_for: list  # (type, id)
    raw: dict = field(repr=False, default=None)


@dataclass
class Registry:
    domains: list
    agents: dict  # agent_id -> Entry
    version: int
    path: str = ""

    def domain_names(self):
        return [d.name for d in self.domains]


def _str(obj, key, where, errs, allow_empty=False):
    v = obj.get(key)
    if not isinstance(v, str) or (not allow_empty and not v.strip()):
        errs.append(f"{where}: '{key}' must be non-empty text")
        return ""
    return v


def _list(obj, key, where, errs):
    v = obj.get(key)
    if not isinstance(v, list):
        errs.append(f"{where}: '{key}' must be a list")
        return []
    return v


def parse(data, path=""):
    errs = []
    if not isinstance(data, dict):
        raise RegistryError(["the file must hold one JSON object"])
    version = data.get("registry_version")
    if version != 1:
        errs.append("'registry_version' must be 1")
    domains, seen_dom = [], set()
    for i, d in enumerate(_list(data, "domains", "registry", errs)):
        where = f"domains[{i}]"
        if not isinstance(d, dict):
            errs.append(f"{where}: must be an object")
            continue
        name = _str(d, "name", where, errs)
        owner = _str(d, "owner", where, errs)
        paths = _list(d, "paths", where, errs)
        tables = d.get("tables", [])
        if not isinstance(tables, list):
            errs.append(f"{where}: 'tables' must be a list")
            tables = []
        for p in paths:
            if not isinstance(p, str) or not p.endswith("/") or p.startswith("/") or ".." in p.split("/"):
                errs.append(f"{where}: path {p!r} must be a relative folder ending in '/'")
        for t in tables:
            if not isinstance(t, str) or not t:
                errs.append(f"{where}: table names must be non-empty text")
        if name in seen_dom:
            errs.append(f"{where}: domain '{name}' appears twice")
        seen_dom.add(name)
        domains.append(Domain(name, owner, list(paths), list(tables)))
    agents = {}
    for i, a in enumerate(_list(data, "agents", "registry", errs)):
        where = f"agents[{i}]"
        if not isinstance(a, dict):
            errs.append(f"{where}: must be an object")
            continue
        aid = _str(a, "agent_id", where, errs)
        where = f"agent '{aid}'" if aid else where
        e = Entry(agent_id=aid, purpose=_str(a, "purpose", where, errs), status=a.get("status"),
                  owner=_str(a, "owner", where, errs), reviewed_by=_str(a, "reviewed_by", where, errs),
                  reviewed_on=_str(a, "reviewed_on", where, errs), models=[], tools={}, data={}, acts_for=[], raw=a)
        if e.status not in STATUSES:
            errs.append(f"{where}: 'status' must be one of {list(STATUSES)}")
        if e.reviewed_on and not DATE.match(e.reviewed_on):
            errs.append(f"{where}: 'reviewed_on' must be a date YYYY-MM-DD")
        for m in _list(a, "models", where, errs):
            if not isinstance(m, str) or not m:
                errs.append(f"{where}: model ids must be non-empty text")
            else:
                e.models.append(m)
        for t in _list(a, "tools", where, errs):
            if not isinstance(t, dict) or not isinstance(t.get("name"), str) or not t.get("name"):
                errs.append(f"{where}: each tool needs a 'name'")
                continue
            if t.get("kind") not in TOOL_KINDS:
                errs.append(f"{where}: tool '{t['name']}' 'kind' must be one of {list(TOOL_KINDS)}")
            if t["name"] in e.tools:
                errs.append(f"{where}: tool '{t['name']}' appears twice")
            e.tools[t["name"]] = t.get("kind")
        for g in _list(a, "data", where, errs):
            if not isinstance(g, dict):
                errs.append(f"{where}: each data item must be an object")
                continue
            if g.get("domain") not in seen_dom:
                errs.append(f"{where}: data domain {g.get('domain')!r} is not defined in 'domains'")
            if g.get("access") not in ACCESS:
                errs.append(f"{where}: data access must be one of {list(ACCESS)}")
            e.data[g.get("domain")] = g.get("access")
        for p in _list(a, "acts_for", where, errs):
            if not isinstance(p, dict) or p.get("type") not in PRINCIPAL_TYPES or not isinstance(p.get("id"), str) or not p.get("id"):
                errs.append(f"{where}: each acts_for item needs 'type' in {list(PRINCIPAL_TYPES)} and an 'id'")
                continue
            e.acts_for.append((p["type"], p["id"]))
        if aid in agents:
            errs.append(f"{where}: agent_id appears twice")
        agents[aid] = e
    if errs:
        raise RegistryError(errs)
    return Registry(domains, agents, version, path)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as ex:
        raise RegistryError([f"not valid JSON: {ex}"])
    return parse(data, path)
