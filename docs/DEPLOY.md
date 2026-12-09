# Running it on your own servers

Needs Python 3.9 or later; standard library only; no network; no model.

1. Put `registry.json` (the OJ Agent Registry file), `keys.json`, `grants.json` and `tools.json` in one folder.
2. `python3 -m agentidentity check <folder>` refuses the files with every reason until they are right.
3. In the code that runs your agents, load the world once (`agentidentity.files.load_world`), create one
   `Gate(world, "decisions.jsonl")`, and send every tool call through `gate.call(envelope, executor)`.
   `agentidentity.gate.Agent` signs envelopes and hand-offs with the agent's key.
4. Keys: keep the secrets in your vault and write `keys.json` at start from it; never commit real secrets.
5. With a local or open model as the agent, nothing changes: the gate never reads what the model says, only the
   typed call. The free tests pass with no model at all.

One gate per process keeps its own set of seen nonces; several gate processes need a shared nonce store (not built,
see SCALING.md).
