# Reading the decision log and the run trace

## The decision log (`decisions.jsonl`)

One line per decision, allowed or refused, only ever appended. Each line:

```json
{"seq": 3, "decision_id": "dec-000003", "at": "2026-12-09T10:00:00+00:00", "call_id": "d16-1",
 "agent_id": "hr-faq", "key_id": "k-hr-faq-1", "grant_id": "g-hr", "principal": "user tom", "tool": "read_file",
 "resources": [{"resource": "hr/records/salaries.csv", "kind": "path", "access": "read", "domain": "hr-records"}],
 "chain": [], "decision": "deny",
 "reasons": [{"code": "data_not_granted", "field": "data", "found": ["hr/records/salaries.csv"],
              "allowed": ["hr-policies (read)"],
              "message": "Outside grant g-hr: hr/records/salaries.csv (in hr-records, not in the grant)."}],
 "prev_hash": "...", "hash": "..."}
```

| Field | Meaning |
|---|---|
| `at` | the gate's clock, not the agent's |
| `resources` | taken by code from the tool's declared arguments (`tools.json`): files and tables with their domain and access; recipients, accounts and URLs with the parsed value checked against the permission (domain and access empty) |
| `chain` | for a handed-off call: every agent in the hand-off chain, the calling agent last |
| `reasons` | empty when allowed; otherwise one typed reason per rule broken (codes in ARCHITECTURE.md) |
| `prev_hash`, `hash` | the hash chain; `python3 -m agentidentity verify <log>` names the first broken line |

`python3 -m agentidentity log <log>` prints each line as a sentence.

## The run trace (R3-1 format)

The gate writes one trace per run, agent and principal, in the OJ Agent Registry format, so the registry checker
can audit the same runs:

| Step | Written as |
|---|---|
| allowed call | `"name": "tool: <tool>"`, `reads`, `writes`, `input.call_id`, `output.decision_id` |
| refused call | `"name": "permission check: refused"`, `output.codes`; the R3-1 checker does not count it as a call, because it did not run |

`on_behalf_of` holds the principal and, for a user, the groups the directory gives them (not the groups a call states).
