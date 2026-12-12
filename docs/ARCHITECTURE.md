# How OJ Agent Identity is put together

Written 2026-12-09, before any data or run. Standard library Python only.

## The problem in one paragraph

Most companies running AI agents give them one shared service key. Every agent can then do what any agent can
do, for anyone, forever, and the logs cannot say which agent did what for whom. The agent registry (OJ Agent
Registry, R3-1) lists what each agent may do and checks finished runs after the fact. This product closes the
other half: each agent gets its own identity and scoped grants (which tools, which data, on whose behalf, until
when), and every tool call is checked against them **before it runs**. A refused call does not run. Every
check, allowed or refused, is written to an append-only log with its decision and its reasons. Decisions are
made by code from typed fields, never by a model.

## The flow

```
 (1) registry.json        (2) keys.json            (3) grants.json             (4) tools.json
     R3-1 format,             one key per agent        per agent: principal,       per tool: which argument
     reviewed by people       (made up here)           tools, data, from/until,    is a file or table, read
         |                        |                    may delegate to             or write
         +-----------+------------+-------------+----------+---------------------------+
                     v                          v
          (5) load: schema check, and every grant must sit inside its agent's registry entry;
              a bad file is refused with every reason
                     |
 (6) the agent asks for a tool call ----> (7) gate.call: an envelope signed with the agent's key
                                               agent, key, grant, principal, tool, args, nonce, delegations
                                                    |
                                          (8) engine.decide   deterministic, typed fields only
                                               identity -> agent -> grant -> chain   (rules below)
                                                    |
                          +-------------------------+--------------------------+
                          v                                                    v
               (9) decision log (append only,                     (10) allow: the tool runs and the step is
                   hash chained, every decision                         written to an R3-1 trace
                   with typed reasons)                                  refuse: the tool does not run; the
                                                                        agent gets the reasons as the result
                          |
             (11) cli.py and server.py (demo page on 127.0.0.1:8783)
```

| Step | What happens | Component | Store | Model |
|---|---|---|---|---|
| 1 | The R3-1 registry: data domains and one entry per agent. It is the ceiling: no grant may go past it | `registry.json` | file in the company's repo | none |
| 2 | One key per agent: key id, agent id, secret, active or revoked | `keys.json` (made up here; a vault in production) | file | none |
| 3 | Grants: which agent, for which principal (a user, a group, or a service), which tools, which data domains with read or read_write, valid from and until, active or revoked, which agents it may delegate to, who granted it | `grants.json` | file in the company's repo | none |
| 4 | Each tool names the argument that holds a file path or table name (and whether the tool reads or writes it), a recipient, an account or a URL. Resources are taken from the typed arguments by code; the agent does not declare them | `tools.json` | file | none |
| 5 | All four files are checked; a grant wider than its agent's registry entry (a tool, a domain, write access or a principal the entry does not have) refuses the grants file with the reason | `agentidentity/files.py` | memory | none |
| 6 | The agent (a model) asks for a tool call | the agent loop | none | yes, the agent's own |
| 7 | The calling code wraps the call in an envelope and signs it with the agent's own key (HMAC-SHA256 over the canonical JSON of the envelope). Hand-offs between agents carry signed delegations | `agentidentity/sign.py`, `gate.py` | none | none |
| 8 | The engine checks identity, then the agent, then the grant, then each delegation, by exact equality on typed fields and set inclusion. Time comes from the gate's clock, not from the agent | `agentidentity/engine.py` | memory | none |
| 9 | Every decision is appended with the hash of the line before it; editing or removing a line breaks the chain and `verify` names where | `agentidentity/log.py` | `decisions.jsonl` | none |
| 10 | An allowed call runs. Its step goes into a run trace in the R3-1 format (`agent_id`, `on_behalf_of`, `tool: <name>`, `reads`, `writes`), so the R3-1 checker can audit the same runs. A refused call does not run; the agent receives the refusal and its reasons as the tool result | `agentidentity/gate.py` | trace file | none |
| 11 | Commands and a local page to load files, decide a call, replay a sequence and read the log | `agentidentity/cli.py`, `server.py` | none | none |

## The envelope

```json
{
 "call_id": "d07-2",
 "agent_id": "invoice-reader",
 "key_id": "k-invoice-reader-1",
 "grant_id": "g-ap-invoices",
 "principal": {"type": "user", "id": "dana"},
 "tool": "read_file",
 "args": {"path": "finance/invoices/inv-1001.pdf"},
 "nonce": "d07-2-5c1e",
 "delegations": [],
 "signature": "hex of HMAC-SHA256(key secret, canonical JSON of every field above)"
}
```

The gate adds `at` (its own clock, UTC) outside the signed part. A delegation is:

```json
{"from_agent": "intake", "from_key": "k-intake-1", "from_grant": "g-intake", "to_agent": "payment-drafter",
 "principal": {"type": "user", "id": "dana"},
 "scope": {"tools": ["draft_payment"], "data": [{"domain": "finance", "access": "read_write"}]},
 "nonce": "...", "signature": "HMAC by the from_agent's key"}
```

A chain of hand-offs is a list of delegations: the first is from the agent the person started, each next one is
from the agent the last one handed to, and the last one hands to the calling agent.

## The rules (code, typed fields, exact equality and set inclusion)

A call is allowed only when no rule below fires. Each fired rule is one typed reason: code, field, found,
allowed, message.

**Identity** (checked first; if any fires, nothing else is checked, since nothing in the envelope can be trusted)

| Code | Fires when |
|---|---|
| `bad_request` | the envelope is missing a field or a field has the wrong type |
| `unknown_key` | `key_id` is not in the keys file |
| `key_not_this_agent` | the key belongs to a different agent than `agent_id` (an agent claiming another's identity) |
| `key_revoked` | the key is revoked |
| `bad_signature` | the signature does not match the envelope under that key |
| `replayed_call` | the `nonce` was already seen by this gate (one agent reusing another's signed call) |

**Agent**

| Code | Fires when |
|---|---|
| `agent_not_active` | `agent_id` has no registry entry, or its entry is `retired` (nothing else is checked) |

**Grant**

| Code | Fires when |
|---|---|
| `unknown_grant` | `grant_id` is not in the grants file (nothing further is checked) |
| `grant_not_this_agent` | the grant belongs to another agent (nothing further is checked) |
| `grant_revoked` | the grant's status is `revoked` |
| `grant_expired` | the gate's time is after `valid_until` |
| `grant_not_yet_valid` | the gate's time is before `valid_from` |
| `principal_not_granted` | the call's principal is not the grant's: a user by id, a user whose groups in the grants file's directory include the grant's group, or a service by id. Groups are read from the directory, never from the call |
| `unknown_tool` | the tool is not in `tools.json` |
| `tool_not_granted` | the grant has no permission for the tool |
| `bad_arguments` | a resource argument the tool declares is missing or is not text |
| `data_not_granted` | a file or table the call touches is in no domain, in a domain the grant does not list, or is written where the grant allows only `read` |

**Chain** (only when the call carries delegations; each delegation is checked in order)

| Code | Fires when |
|---|---|
| `delegation_invalid` | a delegation's key is unknown, revoked or not its `from_agent`'s; its signature does not match; its `from_grant` is unknown, not its agent's, or revoked; or the chain does not link (each `to_agent` must be the next `from_agent`, the last must be the calling agent) |
| `delegation_not_allowed` | the `from_grant` does not list the `to_agent` in `may_delegate_to` |
| `delegation_principal_mismatch` | a delegation's principal differs from the call's, or its `from_grant` does not cover that principal |
| `upstream_grant_expired` | a `from_grant` is outside its from and until at the gate's time |
| `delegation_exceeds_grant` | a delegation's scope gives a tool, domain or write access that its `from_grant`, or an earlier delegation in the chain, does not have (privilege creep by the agent handing off) |
| `call_exceeds_delegation` | the call uses a tool, domain or write access outside the scope it was handed (privilege creep by the agent receiving) |

How a file finds its domain is the R3-1 rule: the path is normalised (`a/./b`, `a/../b`), the longest matching
path prefix wins, and a path that still starts with `../` or `/` is in no domain. Tables match by exact name.
Names are compared exactly; no rule reads a question, a prompt, an answer or any free text.

## The grants file (version 0.2)

Each grant lists `permissions`, one per tool, with typed limits (added 2026-12-11; the version 0.1 `tools` list of
names is refused, and `python3 -m agentidentity migrate-grants` converts an old file):

| Limit | Holds | Matched against |
|---|---|---|
| `recipients` | exact email addresses | a `recipient` argument (domain part compared in lower case) |
| `recipient_domains` | exact domains | the part after the one `@` of a `recipient` argument |
| `accounts` | exact account ids | an `account` argument |
| `hosts` | exact web host names | the host of a `url` argument, read by the standard URL parser |
| `paths` | exact file paths (optional) | a `path` argument after normalising, on top of the data-domain rule |

`tools.json` says which argument is a recipient, account or URL (`{"arg": "to", "kind": "recipient"}`). A permission
for such a tool without its allowlist refuses the grants file. A recipient with more than one `@`, a space, a comma or
other characters, or a URL with a backslash, a space, a user name before the host or a scheme other than http or https,
is refused as `bad_arguments`, because two readers could disagree on where it goes.

New reasons: `recipient_not_granted`, `account_not_granted`, `host_not_granted`, `path_not_granted`. In a hand-off
chain, the limits of every upstream grant's permission for the tool also apply; a call outside them is
`call_exceeds_delegation`.

```json
{
 "grants_version": 1,
 "directory": {"users": [{"id": "dana", "groups": ["accounts-payable"]}], "services": ["nightly-batch"]},
 "grants": [
  {"grant_id": "g-ap-invoices", "agent_id": "invoice-reader", "status": "active",
   "principal": {"type": "group", "id": "accounts-payable"},
   "permissions": [{"tool": "read_file"}, {"tool": "extract_fields"}],
   "data": [{"domain": "finance", "access": "read"}],
   "valid_from": "2026-12-01T00:00:00+00:00", "valid_until": "2026-12-31T23:59:59+00:00",
   "may_delegate_to": [], "granted_by": "AP Lead", "granted_on": "2026-12-01"}
 ]
}
```

## How it works with the agent registry (R3-1)

- `registry.json` is the R3-1 file, unchanged in shape; the domain shape is OJ RAG's.
- A grant must be inside its agent's registry entry (tools, data and access, and its principal inside
  `acts_for`). The registry says what an agent could ever do; a grant says what it may do now, for whom.
- Allowed calls are written as R3-1 run traces. The R3-1 checker run on them should give 0 flags; that is one of
  the free checks.

## What it does not do

- It does not log people in. The principal comes from the calling application's own session.
- It does not prove that a key was not stolen. A stolen key and secret look like the real agent; keys belong in
  a vault, are rotated, and are revoked here by status.
- It uses shared-secret signatures (HMAC-SHA256, Python standard library). Public-key signatures would let the
  gate hold no secrets; that is a known next step, not built.
- It does not judge whether an allowed call was a good idea. A model never decides whether a call is allowed.
- It never deletes a log line, a key or a grant. Keys and grants are revoked by status.

## Reused, read only

- OJ Agent Registry (R3-1): the registry format and its schema check, the domain rule (longest prefix wins,
  path normalising) and the trace format. The registry loader is copied into `agentidentity/registry.py`
  with its origin noted, so this product installs on its own.
- OJ RAG: the domains file shape and `ojrag/audit.py` (append-only file with a hash chain).
