# Layers (ENTERPRISE-STANDARD section 2)

| Layer | How this product does it | Why, and what was rejected |
|---|---|---|
| 1 Ingestion | Reads four JSON files (registry, keys, grants, tools) and signed call envelopes | Agents' calls are already structured; no documents are read |
| 2 Chunking | Not needed: nothing is searched or embedded | |
| 3 Storage | Files in the company's own repo; the decision log is append only; keys and grants are revoked by status, never deleted | Rejected: a database, to keep the install to one folder |
| 4 Typed persistence | Every grant field is typed (principal type and id, tools, domain and access, times with offsets); every reason is typed (code, field, found, allowed) | A decision never parses text |
| 5 Entity resolution | Users and their groups come from one directory in the grants file; the call's own claim of groups is ignored | Rejected: trusting groups sent with the call (a planted case shows why) |
| 6 Ontology | Data domains (OJ RAG shape) map folders and tables to owners; a grant names domains, not files | Per-record rules (this customer's file only) are not built; stated in the README |
| 7 Tool registry | `tools.json` declares which argument of each tool is a file or table and whether it reads or writes | Rejected: letting the agent declare what it touches |
| 8 Search vs retrieval | Not needed | |
| 9 Freshness | Files are read at gate start; a changed grant takes effect on reload | Hot reload is not built |
| 10 Orchestration | Hand-offs carry signed delegations; each hop can only narrow what it holds | Rejected: passing the first agent's key down the chain |
| 11 Guardrails | Every call is decided before it runs; a refused call never reaches the tool; the agent gets the reasons | No model is asked whether a call is allowed |
| 12 Governance | Grants name who granted them and when; the log has every decision; R3-1 audits the same runs | See GOVERNANCE.md |
| 13 Cost | $0 per decision: code only. The paid test is the only model use | |
| 14 Sovereign deployment | Python standard library only, no network, no model | See DEPLOY.md |
