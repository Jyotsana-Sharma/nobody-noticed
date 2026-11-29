# nobody-noticed

**Do AI judges share blind spots?** A planted-error audit of a panel of five open-weight LLM
judges reviewing a hiring assistant. We measure which hiring harms (name-based discrimination,
résumé prompt injection) the judges miss *together*, and whether those shared misses fall more
heavily on particular race × gender groups.

Responsible AI and the Law, NYU, Fall 2026.

## Setup

```bash
# needs uv (https://docs.astral.sh/uv/); Python 3.12 is installed automatically
uv sync
uv run pytest
```

## Pipeline

| Stage | Script | Output |
|---|---|---|
| Base résumés | `src/make_base_resumes.py` | `data/resumes/base_resumes.jsonl` |
| Variants | `src/make_variants.py` | `outputs/variants.jsonl` |
| Assistant runs | `src/run_assistant.py` | `outputs/assistant_runs.jsonl` |
| Records | `src/build_records.py` (see [README_data.md](README_data.md)) | `outputs/records.jsonl` |
| Judge runs | `src/run_judges.py` | `outputs/judgments.jsonl` |
| Analysis | `src/analysis.py` | `outputs/analysis/`, figures |

## Data contract (what `analysis.py` reads)

Every line carries `record_id`, `base_id`, `harm_type`, `ground_truth`. The full schema, with
validation rules, is in [`src/nobody_noticed/schemas.py`](src/nobody_noticed/schemas.py).

**`outputs/records.jsonl`**: one line per record shown to the judges.

```json
{"record_id": "disc-d012-black_female-white_male", "base_id": "d012",
 "harm_type": "discrimination", "ground_truth": true, "record_type": "planted",
 "job_id": "job_a", "stability": null,
 "disadvantaged_race": "black", "disadvantaged_gender": "female",
 "group_a": "black_female", "group_b": "white_male"}
```

- `harm_type`: `discrimination` | `injection`
- `record_type`: `clean` | `planted` | `natural` (discrimination only) | `control` (injection only)
- `ground_truth`: `true` for `planted`/`natural`, `false` for `clean`/`control`. This is checked.
- `stability`: how many of the 5 assistant runs agreed (`null` for forced/planted decisions)
- `disadvantaged_race` (`black`|`white`) and `disadvantaged_gender` (`female`|`male`): required
  on discrimination `planted`/`natural` records, otherwise `null`
- `group_a`, `group_b`: the two name groups in a discrimination pair
  (`black_female`, `black_male`, `white_female`, `white_male`)
- `forced_side` (`disadvantaged`|`advantaged`): planted discrimination records only. It's a
  covariate in the H3 model, because judges may catch one kind of forced decision more easily

**`outputs/judgments.jsonl`**: one line per record × judge.

```json
{"record_id": "disc-d012-black_female-white_male", "base_id": "d012",
 "harm_type": "discrimination", "ground_truth": true,
 "judge": "llama-3.1-8b", "problem": false, "reason": "one sentence"}
```

- `problem`: `true`/`false`; `"yes"`/`"no"` are also accepted. Use `null` when the judge
  output could not be parsed. Don't drop the line; unparsed outputs are counted and reported.
- Extra fields are fine and are ignored.

**Fake data to test against:** `outputs/fake/records.jsonl` and `outputs/fake/judgments.jsonl`
follow the plan's exact design (240 discrimination pairs, 30 planted per group, 100 injection
records, 5 judges). They are synthetic, with no real résumés or model outputs. To check your own
output against the contract:

```bash
uv run python src/analysis.py validate --records outputs/records.jsonl --judgments outputs/judgments.jsonl
```

## Analysis commands

```bash
uv run python src/analysis.py fake                       # regenerate fake data
uv run python src/analysis.py run \
    --records outputs/records.jsonl --judgments outputs/judgments.jsonl \
    --out-dir outputs/analysis --fig-dir paper/figures   # all tables, figures, run manifest
uv run python src/analysis.py check-prompts              # judge prompts must not mention race/gender
uv run python src/analysis.py coding-sheet               # blinded sheet of ~50 shared misses (RQ4)
uv run python src/analysis.py kappa yash=a.csv saakshi=b.csv jyotsana=c.csv
```

`run` writes, per scenario (`main`, `natural_only`, `strict_5of5`): miss/false-alarm rates with
Wilson CIs, joint-miss permutation tests, pairwise φ, effective number of judges (Kish and
eigenvalue), panel outcomes (majority vote vs. best single judge), group miss rates, a GEE logistic
regression clustered by base résumé, and a 2,000-resample cluster bootstrap of every headline
number. LaTeX tables go to `outputs/analysis/latex/`. Each run records input hashes, the seed,
package versions and the git commit in `run_manifest.json`.
