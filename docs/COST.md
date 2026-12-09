# Cost

- Each decision: $0. Code only, no model, no network. Measured about 0.06 ms per decision on an Apple M5,
  including the log write (runs/2026-12-09-scaling.txt).
- The product itself never calls a model. The agent behind the gate pays for its own model; the gate adds nothing.
- The only paid run is the real-model test (METRICS.md), which runs a Claude agent through the gate.
