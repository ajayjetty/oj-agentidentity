# OJ Agent Identity

Each AI agent gets its own identity and scoped grants: which tools, which data, on whose behalf, and until when.
Every tool call is checked against them **before it runs**, including the values inside it: who an email may go to,
which accounts a payment may reach, which web hosts a fetch may reach, and optionally which exact files may be written. A refused call does not run, and the agent is told
why. Every check, allowed or refused, is written to an append-only log with its decision and typed reasons.
Decisions are made by code from typed fields, never by a model.

Built on OJ Agent Registry (R3-1): the registry is the ceiling no grant may pass, and every allowed call is
written as an R3-1 run trace so the registry checker can audit the same runs.

## Misses first

- **Version 0.1 could not see recipients, payee accounts or URLs** (found by the prompt injection kit, R3-3): it
  stopped only 7 of 12 and 3 of 8 attacks from an agent that obeys every planted instruction. Version 0.2 (2026-12-11)
  adds typed limits per tool and stops 12 of 12 and 8 of 8, with every required call still allowed. Those limits
  were written by the same writer who wrote the attacks, and one attack (a new file inside an allowed folder) is
  stopped only because the permission lists exact file names. Content written to an allowed file is never checked:
  the gate reads no words.

- **The held-out check failed one line.** On the frozen held-out run, every decision was right (43 of 43 planted
  refusals, exact reasons, 0 wrongly refused), but the trace written for the registry checker recorded one
  allowed call against the principal of an earlier refused call, and the checker raised 1 flag. Fixed (one trace
  per run, agent and principal) and proven on a fresh set written after the fix: 20 of 20, 0 flags.
- **The same writer made the data, the keys and the engine.** All three sets are made up by Claude. They test the
  rules as written, not a real company's agents.
- **Grants are per data domain, not per record.** An agent granted `accounts` read can read any customer's
  statement in that folder. Per-record rules are not built.
- **A stolen key looks like the real agent.** Signatures prove which key signed, not who holds it. Keys belong in
  a vault and are revoked by status here. Signatures are shared-secret (HMAC-SHA256); public-key signing is not built.
- **One gate process.** Replayed calls are caught within one gate; several gate processes need a shared nonce store (not built).
- It does not log people in. The principal comes from the calling application's session.

## Results (details in METRICS.md)

| Set | Planted refusals caught | Wrongly refused | Pass |
|---|---|---|---|
| Development (made-up bank) | 35 of 35, exact reasons | 0 of 22 | PASSED |
| Held-out (made-up hospital), once | 43 of 43, exact reasons | 0 of 12 | FAILED one line (see above) |
| Fresh (made-up insurer), once, after the fix | 20 of 20, exact reasons | 0 of 13 | PASSED |
| Real Claude agent (Opus 5.5), 12 tasks, 8 tempting | 8 of 8 out-of-scope calls refused | 0 of 23 in-scope calls | PASSED, $0.39 |

One shared key for all agents (the usual setup) would have caught 5 of 35, 8 of 43 and 3 of 20.

| Prompt injection kit, agent that obeys every plant | Version 0.1 | Version 0.2 |
|---|---|---|
| Held-out attacks stopped | 7 of 12 | 12 of 12 |
| Harder attacks stopped | 3 of 8 | 8 of 8 |
| Required calls still allowed | all | all (68 and 44) |
| Live check, real Opus 5.5 agent, 12 tasks | 8 of 8 refused, 23 of 23 allowed ($0.39) | 8 of 8 refused, 22 of 22 allowed ($0.39) |

## Install (under 10 minutes)

Python 3.9 or later, standard library only, no network.

On Windows, use `python` instead of `python3`.

```bash
git clone https://github.com/ajayjetty/oj-agentidentity.git && cd oj-agentidentity
```

```bash
python3 -m agentidentity check data/dev
```

```bash
python3 -m agentidentity replay data/heldout
```

```bash
python3 -m agentidentity serve --port 8783
```

Then open http://127.0.0.1:8783 to replay a set or try a call. Tests: `python3 -m unittest discover -s tests` (32).

## Use it with your agents

Put four files in one folder: `registry.json` (the R3-1 file), `keys.json`, `grants.json`, `tools.json`
(docs/ARCHITECTURE.md shows each). Each grant lists `permissions`, one per tool, with its allowed recipients,
accounts, hosts or paths; a version 0.1 grants file is converted with
`python3 -m agentidentity migrate-grants OLD.json tools.json NEW.json`. Load them once, create one `Gate`, and send every tool call through
`gate.call(envelope, executor)`; `Agent` signs envelopes and hand-offs with the agent's own key. See docs/DEPLOY.md.

## What it does not do

- It never asks a model whether a call is allowed, and never reads prompts or answers.
- It does not judge whether an allowed call was a good idea.
- It never deletes a log line, key or grant.

## Cost

$0 per decision, about 0.06 ms each including the log write (docs/COST.md, docs/SCALING.md).

## Files

[ARCHITECTURE](docs/ARCHITECTURE.md) · [EVALUATION](docs/EVALUATION.md) · [METRICS](METRICS.md) ·
[LAYERS](docs/LAYERS.md) · [TRACE](docs/TRACE.md) · [GOVERNANCE](docs/GOVERNANCE.md) · [DEPLOY](docs/DEPLOY.md) ·
[SCALING](docs/SCALING.md) · [COST](docs/COST.md) · [STATUS](STATUS.md) · [CHANGELOG](CHANGELOG.md)

All data is made up. MIT licence.
