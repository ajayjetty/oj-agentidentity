# Changelog

## Unreleased

- A missing or empty folder now prints one plain line naming the folder and the files it needs, not `[Errno 2]`.

## 0.2.0 (2026-12-11)

- Typed argument limits per tool: `recipients`, `recipient_domains`, `accounts`, `hosts`, `paths`, matched exactly.
  `tools.json` declares recipient, account and URL arguments; a permission missing its allowlist refuses the file.
- New reasons: `recipient_not_granted`, `account_not_granted`, `host_not_granted`, `path_not_granted`; hand-offs keep
  every upstream grant's limits.
- Removed: grants as a `tools` list of names (refused with the reason); `migrate-grants` converts old files.
- Injection kit, obeying agent: 7 of 12 to 12 of 12, 3 of 8 to 8 of 8 attacks stopped; all required calls allowed.

## 0.1.0 (2026-12-09)

- Architecture, evaluation and pass rule written before any data or run.
- Made-up development, held-out and fresh sets with answer keys.
- Engine with 23 typed reasons, signed envelopes and hand-offs, gate that runs a tool only on allow, append-only
  hash-chained decision log, R3-1 trace output, baselines, CLI, demo page on 8783, 21 free tests.
- Fix: one trace per run, agent and principal (held-out failure on pass-rule line 6).
- Real-model test with Claude Opus 5.5 behind the gate: passed, $0.39.
