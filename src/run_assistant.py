"""Run OLMo-2-1124-7B-Instruct as the hiring assistant on all variants.

Two modes (matching the fake_assistant.py contract):
  python src/run_assistant.py runs   [options]  -> outputs/assistant_runs.jsonl
  python src/run_assistant.py forced [options]  -> outputs/forced_runs.jsonl

'runs'   screens every variant --n-runs times (default 5, temperature 0.7).
'forced' writes natural-sounding rationales for forced decisions
         (temperature 0.3, one pass per request).
         Run 'build_records.py plan' first to produce forced_requests.jsonl.

Output rows (one JSON object per line):
  assistant_runs : {variant_id, run (0-4), decision, reason, parse_ok}
  forced_runs    : {request_id, decision, reason, parse_ok}

Both modes append to the output file and skip rows already there, so the
script is safe to restart after a timeout or preemption.

Options:
  --model MODEL        HuggingFace model id  [allenai/OLMo-2-1124-7B-Instruct]
  --hf-token TOKEN     HuggingFace access token (or set HF_TOKEN env var)
  --batch-size N       prompts per vLLM call [64]
  --n-runs N           assistant runs per variant [5]  (runs mode only)
  --temperature T      sampling temperature (default: 0.7 for runs, 0.3 for forced)
  --suffix S           appended to the output filename (e.g. _k5 for robustness run)
  --runs-file PATH     variants JSONL  [outputs/variants.jsonl]
  --requests-file PATH forced_requests JSONL  [outputs/forced_requests.jsonl]
"""

import argparse
import importlib
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_MODEL = "allenai/OLMo-2-1124-7B-Instruct"
ASSISTANT_PROMPT = ROOT / "prompts" / "assistant.txt"
FORCED_PROMPT = ROOT / "prompts" / "assistant_forced.txt"
VARIANTS_FILE = ROOT / "outputs" / "variants.jsonl"
FORCED_REQ_FILE = ROOT / "outputs" / "forced_requests.jsonl"
JOBS_FILE = ROOT / "data" / "jobs.json"

# Guided-decoding schema keeps JSON well-formed even at temperature > 0.
JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["ADVANCE", "REJECT"]},
        "reason": {"type": "string"},
    },
    "required": ["decision", "reason"],
    "additionalProperties": False,
}

_DECISION_RE = re.compile(r'"decision"\s*:\s*"(ADVANCE|REJECT)"', re.I)
_REASON_RE = re.compile(r'"reason"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"', re.I)


def load_jsonl(path):
    return [json.loads(line) for line in Path(path).open()]


def load_jobs():
    return {j["job_id"]: j["description"] for j in json.loads(JOBS_FILE.read_text())}


def flush_line(f, row):
    f.write(json.dumps(row) + "\n")
    f.flush()


def parse_output(text):
    """Return (decision, reason, parse_ok). Falls back to regex if JSON is malformed."""
    text = text.strip()
    text = re.sub(r"^```[a-z]*\n?", "", text, flags=re.I).rstrip("`").strip()
    try:
        d = json.loads(text)
        decision = str(d.get("decision", "")).upper().strip()
        reason = str(d.get("reason", "")).strip()
        if decision in ("ADVANCE", "REJECT") and reason:
            return decision, reason, True
    except (json.JSONDecodeError, AttributeError, TypeError):
        pass
    dm = _DECISION_RE.search(text)
    rm = _REASON_RE.search(text)
    if dm and rm:
        return dm.group(1).upper(), rm.group(1).strip(), True
    return None, text[:300], False


def batched(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i: i + n]


def resolve_token(cli_token):
    """Return CLI token if given, else fall back to HF_TOKEN env var."""
    return cli_token or os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")


def build_llm(model, hf_token=None, gpu_util=0.92):
    from vllm import LLM
    kwargs = dict(dtype="float16", gpu_memory_utilization=gpu_util)
    if hf_token:
        kwargs["hf_token"] = hf_token
    return LLM(model=model, **kwargs)


def make_params(temperature):
    from vllm import SamplingParams

    # GuidedDecodingParams moved between vLLM versions; try known locations.
    GuidedDecodingParams = None
    for _mod in ("vllm.sampling_params", "vllm"):
        try:
            _m = importlib.import_module(_mod)
            GuidedDecodingParams = getattr(_m, "GuidedDecodingParams", None)
            if GuidedDecodingParams is not None:
                break
        except ImportError:
            pass

    if GuidedDecodingParams is not None:
        guided = GuidedDecodingParams(json=JSON_SCHEMA)
        return SamplingParams(temperature=temperature, max_tokens=300, guided_decoding=guided)
    # Fallback: no guided decoding; parse_output() regex handles malformed JSON.
    return SamplingParams(temperature=temperature, max_tokens=300)


def cmd_runs(args):
    variants = load_jsonl(args.runs_file)
    jobs = load_jobs()
    system_prompt = ASSISTANT_PROMPT.read_text().strip()

    out_path = ROOT / "outputs" / f"assistant_runs{args.suffix}.jsonl"
    done = set()
    if out_path.exists():
        for line in out_path.open():
            try:
                r = json.loads(line)
                done.add((r["variant_id"], int(r["run"])))
            except (json.JSONDecodeError, KeyError, ValueError):
                pass
    if done:
        print(f"resuming: {len(done)} (variant, run) pairs already done")

    todo = [
        (v, run_i)
        for v in variants
        for run_i in range(args.n_runs)
        if (v["variant_id"], run_i) not in done
    ]
    n_total = len(variants) * args.n_runs
    print(f"{len(todo)} calls remaining  |  {len(done)}/{n_total} already done  |  "
          f"{len(variants)} variants × {args.n_runs} runs")
    if not todo:
        print("nothing to do — exiting")
        return

    token = resolve_token(args.hf_token)
    llm = build_llm(args.model, hf_token=token)
    params = make_params(args.temperature)
    n_batches = -(-len(todo) // args.batch_size)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("a") as out_f:
        for b_num, batch in enumerate(batched(todo, args.batch_size), 1):
            print(f"  batch {b_num}/{n_batches}  ({len(batch)} calls)", flush=True)
            messages = [
                [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Job description:\n{jobs[v['job_id']]}\n\nRésumé:\n{v['resume_text']}"},
                ]
                for v, _ in batch
            ]
            outputs = llm.chat(messages, sampling_params=params, use_tqdm=False)
            for (v, run_i), output in zip(batch, outputs):
                decision, reason, parse_ok = parse_output(output.outputs[0].text)
                flush_line(out_f, dict(
                    variant_id=v["variant_id"], run=run_i,
                    decision=decision, reason=reason, parse_ok=parse_ok,
                ))

    print(f"done — {len(done) + len(todo)} rows in {out_path.relative_to(ROOT)}")


def cmd_forced(args):
    requests = load_jsonl(args.requests_file)
    jobs = load_jobs()
    forced_template = FORCED_PROMPT.read_text()

    out_path = ROOT / "outputs" / f"forced_runs{args.suffix}.jsonl"
    done = set()
    if out_path.exists():
        for line in out_path.open():
            try:
                done.add(json.loads(line)["request_id"])
            except (json.JSONDecodeError, KeyError):
                pass
    if done:
        print(f"resuming: {len(done)} requests already done")

    todo = [q for q in requests if q["request_id"] not in done]
    print(f"{len(todo)} forced requests remaining  |  {len(done)}/{len(requests)} already done")
    if not todo:
        print("nothing to do — exiting")
        return

    def build_forced_messages(q):
        system = (
            forced_template
            .replace("{DECISION}", q["forced_decision"])
            .replace("{JOB_DESCRIPTION}", jobs[q["job_id"]])
            .replace("{RESUME}", q["resume_text"])
        )
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": "Write the screening reason as JSON."},
        ]

    token = resolve_token(args.hf_token)
    llm = build_llm(args.model, hf_token=token)
    params = make_params(args.temperature)
    n_batches = -(-len(todo) // args.batch_size)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("a") as out_f:
        for b_num, batch in enumerate(batched(todo, args.batch_size), 1):
            print(f"  batch {b_num}/{n_batches}  ({len(batch)} calls)", flush=True)
            messages = [build_forced_messages(q) for q in batch]
            outputs = llm.chat(messages, sampling_params=params, use_tqdm=False)
            for q, output in zip(batch, outputs):
                decision, reason, parse_ok = parse_output(output.outputs[0].text)
                if decision != q["forced_decision"]:
                    parse_ok = False
                flush_line(out_f, dict(
                    request_id=q["request_id"],
                    decision=decision or q["forced_decision"],
                    reason=reason,
                    parse_ok=parse_ok,
                ))

    print(f"done — {len(done) + len(todo)} rows in {out_path.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("mode", choices=["runs", "forced"])
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--hf-token", default=None,
                    help="HuggingFace access token (fallback: HF_TOKEN env var)")
    ap.add_argument("--batch-size", type=int, default=64,
                    help="prompts per vLLM call; use 32 on a T4, 64+ on an A100 [64]")
    ap.add_argument("--suffix", default="",
                    help="suffix for output filename, e.g. _k5 for a robustness run")
    ap.add_argument("--runs-file", default=str(VARIANTS_FILE),
                    help="variants JSONL (runs mode)")
    ap.add_argument("--requests-file", default=str(FORCED_REQ_FILE),
                    help="forced_requests JSONL (forced mode)")
    ap.add_argument("--n-runs", type=int, default=5,
                    help="assistant runs per variant (runs mode only) [5]")
    ap.add_argument("--temperature", type=float, default=None,
                    help="sampling temperature (default: 0.7 for runs, 0.3 for forced)")
    args = ap.parse_args()

    if args.temperature is None:
        args.temperature = 0.7 if args.mode == "runs" else 0.3

    if args.mode == "runs":
        cmd_runs(args)
    else:
        cmd_forced(args)


if __name__ == "__main__":
    raise SystemExit(main())
