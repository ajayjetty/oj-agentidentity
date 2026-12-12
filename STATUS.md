# Status (2026-12-11, version 0.2)

| Part | Built | Free test | AI test | Hand test | Open or closed |
|---|---|---|---|---|---|
| Files check (registry ceiling, keys, grants, tools) | yes | 7 tests | | | closed |
| Engine: 23 typed reasons (identity, agent, grant, chain) | yes | dev 35/35, fresh 20/20; held-out 43/43 decisions | Opus 5.5 behind the gate: 8/8 refused, 23/23 allowed, $0.39 | | closed |
| Decision log, hash chained | yes | chain and edit tests | 31 lines verify | | closed |
| Gate writing R3-1 traces | yes | held-out FAILED one line, fixed; fresh 0 flags | 0 flags on 23 calls | | closed |
| Argument limits (recipients, accounts, hosts, paths); old tool-only shape removed | yes | kit 12/12 and 8/8 stopped, 112 of 112 required calls allowed; 23/23 replayed; frozen sets identical; 11 new tests | live rerun on 092e538: 8/8 refused, 22/22 allowed, $0.39 | | closed |
| CLI and demo page on 8783 | yes | checked with curl | | not yet | open: Ajay's look |

Follow-up for the injection kit lane: re-vendor version 0.2 (its copy is 0.1, 7efd19a).
Next: a shared nonce store for several gate processes; public-key signatures; per-record grants. None started.
Only Ajay decides: making the repo public; any blog post.
