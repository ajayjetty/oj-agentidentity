"""Timing at 1x, 10x and 100x grants and keys (docs/SCALING.md). Made-up copies of the dev world; $0.

python3 eval/scale.py > runs/<date>-scaling.txt
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from agentidentity.files import load_world  # noqa: E402
from agentidentity.replay import load_sequences, replay  # noqa: E402

DEV = os.path.join(ROOT, "data", "dev")


def grown(factor, tmp):
    folder = os.path.join(tmp, f"x{factor}")
    shutil.copytree(DEV, folder)
    g = json.load(open(os.path.join(DEV, "grants.json")))
    k = json.load(open(os.path.join(DEV, "keys.json")))
    base_g, base_k = list(g["grants"]), list(k["keys"])
    for i in range(1, factor):
        for x in base_g:
            y = copy.deepcopy(x)
            y["grant_id"] += f"-c{i}"
            g["grants"].append(y)
        for x in base_k:
            y = copy.deepcopy(x)
            y["key_id"] += f"-c{i}"
            k["keys"].append(y)
    json.dump(g, open(os.path.join(folder, "grants.json"), "w"))
    json.dump(k, open(os.path.join(folder, "keys.json"), "w"))
    return folder, len(g["grants"]), len(k["keys"])


def main():
    tmp = tempfile.mkdtemp()
    seqs = load_sequences(DEV)
    print("factor grants keys load_s calls replay_s per_call_ms")
    for f in (1, 10, 100):
        folder, ng, nk = grown(f, tmp)
        t0 = time.perf_counter()
        w = load_world(folder)
        t1 = time.perf_counter()
        rounds = 20
        n = 0
        t2 = time.perf_counter()
        for r in range(rounds):
            decisions, _, _ = replay(w, seqs, os.path.join(tmp, f"log-{f}-{r}.jsonl"))
            n += len(decisions)
        t3 = time.perf_counter()
        print(f"{f} {ng} {nk} {t1 - t0:.4f} {n} {t3 - t2:.3f} {1000 * (t3 - t2) / n:.3f}")
    shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
