# Homework 9: Reducing cost

**Student:** Shiraz Ahmed
**Date:** December 11, 2026
**Selected agent:** HW8 final, GPT-4o-mini
**Cascade decision:** Reject for deployment

## Outcome and evaluation scope

I completed the cost profile, a token-reduction experiment, a prompt-caching experiment, a judge cascade, and the score/cost frontier. Neither agent change demonstrated lower cost while preserving the HW8 baseline score. I selected the HW8 final configuration and rejected the cascade because it added cost without improving test agreement with human labels.

Agent experiments used the same seven HW8 **development** cases, with one trial per case: `e-001`, `e-003`, `e-004`, `e-006`, `e-007`, `e-008`, and `e-010`. No HW8 held-out agent cases were rerun. These development cases have no expected writes, so `write_pass_5` is **not measured**, not zero and not a demonstrated pass. Agent evaluation used code checks and made no judge calls.

The cascade separately used the existing HW5 split: 40 development conversations and 39 test conversations. It reused saved oracle verdicts and human labels. The minimum acceptable agreement and threshold were approved before the test check.

## Part A: Find where cost comes from

[Cost table](../results/costs.csv) · [Audit](../results/costs-audit.json) · [Reproducible script](../scripts/build_costs.py)

| Category | Call site | Model | Calls or logical verdicts | Input tokens | Output tokens | Cost USD | Evidence |
|---|---|---|---:|---:|---:|---:|---|
| Customer conversation | `server/app.py:254` | gpt-4o-mini-2024-07-18 | 605 | 739,921 | 50,112 | $0.128124 | API usage and saved generation costs |
| Judge: HW5 versions v0–v2 | `analysis/helpers/scale.py:259` | gpt-4o-mini | 159 | 1,066,676 | 23,441 | $0.174066 | Estimated from reconstructed prompts, inputs, and saved critiques |
| Judge: HW7 before/after | `monitoring/run_judges.py:127` | claude-opus-4-6 | 29 | 83,346 | 5,800 | $0.561730 | Estimated with surrogate input size and assumed output length |

Customer cost scales with user conversations; judge cost scales with evaluation frequency. They describe different workloads and should be budgeted separately. Within the selected evidence, the largest customer call site is the server message handler, and the largest judge call site is HW7 monitoring. These totals do not establish their relative per-conversation efficiency.

The customer export contains 305 traces across 250 scenarios. The script deduplicates GENERATION observation IDs and does not add parent-span or trace totals. Customer call-site attribution follows the application entry point; these are not recorded provider stack traces.

HW5 and HW7 did not retain exact token usage for these selected judge runs. HW5 uses `ceil(characters/4)` on reconstructed input and saved output. HW7 substitutes the mean HW5 input size and assumes 200 output tokens per verdict. These are explicit estimates, not invoices. The HW7 row excludes the separate later 50-call Actions run and access check because comparable evidence was unavailable. Reference predictions supplied by the course are not counted as student-paid calls. Historical retries and cache effects are unknown. Full assumptions and source hashes are in the audit.

## Part B: Make the agent use fewer tokens

[Comparison and human decision](../results/part-b-comparison.json)

Expensive customer traces contained long order-list answers. I tested one prompt change asking for concise replies and compact order rows while preserving policy citations and required information. This was committed before running the seven development cases with GPT-4o-mini.

| Metric | HW8 final baseline | Fewer-tokens experiment |
|---|---:|---:|
| Development score | 4/7 (57.1%) | 5/7 (71.4%) |
| `write_pass_5` | Not measured | Not measured |
| Input tokens | 14,455 | 23,224 |
| Cached input tokens | 1,152 | 12,288 |
| Output tokens | 724 | 1,091 |
| Originally reported cost / 100 conversations | $0.037181 | $0.059117 |
| Common-price cost / 100 conversations | $0.035946 | $0.045951 |
| Median latency | 4.7381 s | 5.6491 s |

**Decision: revert.** The model produced more input and output tokens despite the brevity instruction. Cost and median latency increased. A request for shorter replies does not guarantee fewer total tokens, because the full tool/conversation trajectory also contributes to usage. The observed score improved, but the experiment did not satisfy the cost-or-latency keep rule. Repricing both runs with the same cache discount does not reverse that conclusion.

Saved runs:

- [HW8 final development result](../../optimize/results/development-final-gpt-4o-mini-20261210-070427.json)
- [Fewer-tokens development result](../../optimize/results/development-fewer-tokens-gpt-4o-mini-20261211-080504.json)

## Part C: Reorder the prompt for caching

[Comparison and human decision](../results/part-c-comparison.json) · [Wording-preservation verification](../results/part-c-reorder-verification.json)

The request consists of stable tool definitions, the rendered system prompt, then conversation messages. A user-specific role/user/store block near the start of the prompt interrupts the shared prefix. I moved that session-context block to the end of `SYSTEM_PROMPT_TEMPLATE`, preserving its wording. This allows a longer shared prefix before the request reaches changing session values. OpenAI caching depends on exact prefix matches and provider eligibility; reuse is not guaranteed.

I added GPT-4o-mini's discounted cached-input price to the runner configuration before both Part C runs.

| Metric | Cache before | Cache after |
|---|---:|---:|
| Development score | 3/7 (42.9%) | 4/7 (57.1%) |
| `write_pass_5` | Not measured | Not measured |
| Input tokens | 13,365 | 17,493 |
| Cached input tokens | 0 | 2,816 |
| Cached fraction | 0% | 16.1% |
| Output tokens | 621 | 808 |
| Cost / 100 conversations | $0.033962 | $0.041394 |
| Median latency | 4.7644 s | 3.9577 s |

**Part C decision: keep the reorder**, because the development score did not drop and observed cache reuse increased. This met Part C's keep rule. However, total input and output usage increased enough that total cost increased. I do not claim the reorder reduced total cost. This local keep decision is distinct from the final cross-configuration selection in Part E.

Saved runs: [cache before](../../optimize/results/development-cache-before-gpt-4o-mini-20261211-094053.json) and [cache after](../../optimize/results/development-cache-after-gpt-4o-mini-20261211-094339.json).

## Part D: Test a judge cascade

[Proxy implementation](../../cascade/run_proxy.py) · [Development evaluator](../../cascade/evaluate_development.py) · [Test checker](../../cascade/check_test.py) · [Threshold table](../../cascade/results/thresholds.csv) · [Test result](../../cascade/results/check.json) · [Human deployment decision](../../cascade/results/deployment-decision.json)

The proxy was **GPT-6 Luna**, with reasoning disabled and a maximum of 1,024 completion tokens. Its standard per-token rates were lower than the GPT-4o-mini oracle's rates. The proxy received the frozen HW5 factual-claim judge prompt and the same normalized trace, plus an instruction to give confidence from 0 to 1. Output contained critique, Pass/Fail verdict, and confidence. Pass remains 1 and Fail remains 0.

The oracle was my best saved HW5 judge, `unsupported_factual_claim-v1`, using GPT-4o-mini. All oracle verdicts were reused; there were **zero new oracle calls**. The oracle is a comparison target, not ground truth. It had weak agreement with held-out human labels, so this experiment is not ready for CI or monitoring.

A cascade always calls the proxy. It keeps the proxy verdict when confidence is at or above the threshold; otherwise it uses the oracle. Higher thresholds can improve oracle agreement while reducing the share handled cheaply by the proxy. Confidence is self-reported, not a calibrated probability.

### Development selection

I approved **95% minimum oracle agreement before calculating thresholds**. One access check was reused as one of the 40 development results; 39 further proxy calls completed the split. The following rows are selected from the full threshold table:

| Threshold | Oracle agreement | Human-label agreement | Proxy share | Estimated cost / 1,000 verdicts |
|---|---:|---:|---:|---:|
| 0.00 | 65.0% | 77.5% | 100% | $0.851866 |
| 0.95 | 65.0% | 77.5% | 100% | $0.851866 |
| 0.99 | 80.0% | 87.5% | 72.5% | $1.139401 |
| **1.00** | **97.5% (39/40)** | **90.0% (36/40)** | **7.5% (3/40)** | **$1.845822** |

**1.00 was the lowest tested qualifying threshold.** I approved freezing it before inspecting the test results. Its configuration fingerprint was saved before test calls. The development oracle-only estimated cost was $1.073145 per 1,000 verdicts.

### One held-out check

| Metric | Frozen test result |
|---|---:|
| Test conversations | 39 |
| Threshold | 1.00, unchanged |
| Oracle agreement | 100% (39/39), zero disagreements |
| Minimum agreement met? | Yes: 100% ≥ 95% |
| Human-label agreement | 71.8% (28/39), 11 disagreements |
| Proxy-handled examples | 0/39 |
| Oracle fallbacks | 39/39 |
| Estimated cascade cost / 1,000 verdicts | $1.923829 |
| Estimated oracle-only cost / 1,000 verdicts | $1.074519 |

**Human decision: reject for deployment because it increases cost without improving accuracy.** Every test example fell back to the oracle, so the cascade copied its verdicts and errors while adding a proxy call. Estimated deployment cost increased by approximately 79%. No threshold tuning followed the test result.

The initial test execution saved 35 responses, then one request timed out before returning usage. After explicit approval, four calls completed the missing examples, including one retry. There are 39 unique saved results from 40 request attempts. Billing for the timed-out request is unknown and excluded from the usage-based cost estimate. See the [execution audit](../../cascade/results/test-execution-audit.json).

Proxy costs use returned input, cache-read, cache-write, and output usage at standard per-million rates of $0.10, $0.01, $0.125, and $0.50 respectively. Oracle token counts were not saved, so oracle costs use the declared characters/4 approximation and uncached GPT-4o-mini rates of $0.15/$0.60. Deployment estimates include proxy cost on every example plus oracle cost on fallback examples, even though this homework reused saved oracle verdicts. They are estimates, not account invoices. Successful saved proxy responses total about $0.034075 development plus $0.033123 test, excluding unknown timeout billing.

## Part E: Compare configurations and choose

[Frontier table](../results/frontier.csv) · [Pricing audit](../results/frontier-audit.json) · [Reproducible script](../scripts/build_frontier.py) · [Human final selection](../results/final-selection.json)

All four rows use one common GPT-4o-mini price basis: $0.15 uncached input, $0.075 cached input, and $0.60 output per million tokens. Older HW8/Part B results originally charged all input at full price because their configuration lacked the cached-input rate. I recalculated their costs offline from saved usage; their original results and costs remain preserved. No new agent runs were made.

| Candidate | Model | Development score | `write_pass_5` | Cost / 100 conversations | Median latency | Frontier status |
|---|---|---:|---|---:|---:|---|
| HW8 final | gpt-4o-mini | 4/7 | Not measured | $0.035946 | 4.7381 s | frontier |
| Fewer tokens, reverted | gpt-4o-mini | 5/7 | Not measured | $0.045951 | 5.6491 s | frontier |
| Cache before | gpt-4o-mini | 3/7 | Not measured | $0.033962 | 4.7644 s | frontier |
| Cache after, kept in Part C | gpt-4o-mini | 4/7 | Not measured | $0.041394 | 3.9577 s | dominated |

A row is dominated if another has equal or higher score and equal or lower cost, with at least one strict improvement. HW8 final dominates cache-after: same score and lower cost. Cache-after's lower observed latency does not change the assignment's two-dimensional dominance rule. Rejected experiments remain in the frontier table because they were evaluated configurations.

**Final choice: HW8 final with GPT-4o-mini.** It preserves the baseline development score and costs about 13% less than cache-after on this price basis. Fewer-tokens was slower and more expensive; cache-before scored lower. I rejected the judge cascade.

The selected source version is commit `269b79c301f200578c37bc8da74e117d84d18883`, with prompt fingerprint `5281e5dacaca`. For final submission, `agent/agent.py` was restored byte-for-byte to that selected HW8 version. The Part C reorder and its measurements remain in the experiment history; cached-input pricing and all HW9 evidence are retained.

Seven single-trial development cases provide limited evidence. Run-to-run variability, cache state, and different tool trajectories can affect these comparisons. These results do not demonstrate write reliability or establish statistically reliable improvements.

## Reproduce offline and recalculate one number

From the repository root, using the saved artifacts:

```bash
.venv/bin/python profile/scripts/build_costs.py
.venv/bin/python profile/scripts/build_frontier.py
.venv/bin/python -m cascade.evaluate_development --summarize-only
.venv/bin/python -m cascade.check_test --summarize-only
```

These commands use no model calls. Missing saved proxy results cause an error instead of starting calls in summarize-only mode. Source hashes and the frozen test configuration provide provenance checks.

For the video, recalculate cache-after's cached fraction:

```bash
.venv/bin/python - <<'PY'
import json
from pathlib import Path
p = Path('optimize/results/development-cache-after-gpt-4o-mini-20261211-094339.json')
r = json.loads(p.read_text())
print(f"{r['cached_input_tokens']} / {r['input_tokens']} = "
      f"{r['cached_input_tokens'] / r['input_tokens']:.6f} "
      f"({100 * r['cached_input_tokens'] / r['input_tokens']:.2f}%)")
PY
```

Expected: `2816 / 17493 = 0.160979 (16.10%)`.

## Submission status

Parts A–E and the student's configuration/cascade decisions are documented. The final commit/push and HW9 pull-request link remain pending. The student must record and submit one continuous screen video of at most five minutes showing the expensive customer and judge call sites, Part B results, caching comparison, frozen cascade threshold/test result, frontier and final choice, and one recalculation from saved evidence. Video completion is not claimed here.

## Pricing references

- [GPT-4o-mini pricing](https://developers.openai.com/api/docs/models/gpt-4o-mini)
- [GPT-6 Luna pricing](https://developers.openai.com/api/docs/models/gpt-6-luna)
- [Claude Opus 4.6 pricing](https://platform.claude.com/docs/en/models/opus-4-6/overview)

Prices were checked December 11, 2026. Historical costs and actual invoices can differ from these standard-rate estimates.
