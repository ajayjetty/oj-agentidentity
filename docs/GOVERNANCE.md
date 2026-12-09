# Governance

- **Who can do what:** the registry (R3-1) is the ceiling, reviewed by people. Grants sit inside it; a wider grant
  refuses the whole grants file at load. Each grant names who granted it and when.
- **On whose behalf:** each grant names one user, group or service. Groups come from the directory, never from the call.
- **Until when:** each grant has a start and an end with a time zone; the gate's clock decides, not the agent's.
- **Hand-offs:** a grant lists the agents it may hand to; each hop is signed by the agent handing off and can only
  narrow what it holds.
- **Audit trail:** every decision, allowed or refused, is a line in the hash-chained log with typed reasons.
  Allowed calls are also written as R3-1 run traces, so the registry checker can audit the same runs.
- **Retention:** nothing is deleted. Keys and grants are revoked by status; log lines are never edited.
- **Business units:** each data domain has an owner (OJ RAG shape); a grant names domains, so each unit's data is
  granted separately.
