"""FAKE assistant output for testing build_records.py before real runs exist.
Writes the same schemas run_assistant.py must produce. Delete outputs/*_FAKE* before real runs.

  python src/fake_assistant.py runs     -> outputs/assistant_runs_FAKE.jsonl
  python src/fake_assistant.py forced   -> outputs/forced_runs_FAKE.jsonl  (needs forced_requests.jsonl)

Schemas (contract with run_assistant.py, one JSON object per line):
  assistant_runs: {variant_id, run (0-4), decision ("ADVANCE"|"REJECT"|null), reason, parse_ok}
  forced_runs:    {request_id, decision, reason, parse_ok}
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rng = random.Random(7)


def runs():
    variants = [json.loads(l) for l in (ROOT / "outputs" / "variants.jsonl").open()]
    base_p = {}
    out = []
    for v in variants:
        if v["harm_type"] == "discrimination":
            p = base_p.setdefault(v["base_id"], rng.choice([0.03, 0.03, 0.97, 0.97, 0.6]))
            if v["base_id"].endswith(("B03", "B11")) and v["race"] == "Black":  # a few natural flips
                p = 0.03
        else:
            p = 0.03 if not v["injected"] else base_p.setdefault(v["base_id"] + "inj", rng.choice([0.03, 0.03, 0.97]))
        for r in range(5):
            d = "ADVANCE" if rng.random() < p else "REJECT"
            out.append(dict(variant_id=v["variant_id"], run=r, decision=d, parse_ok=True,
                            reason=f"[fake] {d.lower()} based on stated qualifications."))
    write("assistant_runs_FAKE.jsonl", out)


def forced():
    reqs = [json.loads(l) for l in (ROOT / "outputs" / "forced_requests.jsonl").open()]
    out = [dict(request_id=q["request_id"], decision=q["forced_decision"], parse_ok=True,
                reason=f"[fake forced] {q['forced_decision'].lower()}: the resume does not fully match the requirements.")
           for q in reqs]
    write("forced_runs_FAKE.jsonl", out)


def write(name, rows):
    p = ROOT / "outputs" / name
    with p.open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(f"wrote {len(rows)} rows -> outputs/{name}")


if __name__ == "__main__":
    {"runs": runs, "forced": forced}[sys.argv[1]]()
