# Changelog

## 0.1.0 (2026-12-09)

- Architecture, evaluation and pass rule written before any data or run.
- Made-up development, held-out and fresh sets with answer keys.
- Engine with 23 typed reasons, signed envelopes and hand-offs, gate that runs a tool only on allow, append-only
  hash-chained decision log, R3-1 trace output, baselines, CLI, demo page on 8783, 21 free tests.
- Fix: one trace per run, agent and principal (held-out failure on pass-rule line 6).
- Real-model test with Claude Opus 5.5 behind the gate: passed, $0.39.
