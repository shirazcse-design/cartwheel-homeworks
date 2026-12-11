# Homework 9 — Part A cost profile

Reproduce from the repository root, without network access or model calls:

```bash
.venv/bin/python profile/scripts/build_costs.py
```

Outputs: [cost table](results/costs.csv) and [source/assumption audit](results/costs-audit.json).

| Category / selected evidence | Logical model calls | Cost USD | Basis |
|---|---:|---:|---|
| Customer conversations: HW3 support export | 605 | 0.128124 | Measured API token usage and saved Langfuse generation costs |
| Judge: HW5 factual-claim versions v0–v2 | 159 | 0.174066 | Estimated tokens from saved prompts, inputs and critiques |
| Judge: HW7 before/after periods | 29 | 0.561730 | Estimated tokens using a surrogate input size and assumed output length |

## Scope and attribution

The customer export contains 305 traces spanning 250 scenarios. Sum only GENERATION observations, deduplicating observation IDs. Do not add parent span or trace totals to those costs. API `usage.input` includes cache reads; `usageDetails.input` in this export may exclude them. The script records cache-read totals separately in the audit and uses the saved per-generation cost rather than applying the full input price to cached tokens.

Call sites are application entry points into SDK/DocETL inference, not provider HTTP lines or recorded stacks. Customer support calls are attributed to the server message handler using the scenario runner's architecture. HW5 and HW7 judges are attributed to their separate `pipeline.run()` entry points. Source line numbers are found with AST parsing for the current checkout.

Customer and judge totals describe different workloads and sample sizes. They must not be treated as a like-for-like per-conversation price comparison. This is a profile of selected recoverable evidence, not all historical account usage and not an invoice.

## Judge estimates

Exact API usage was not retained in the selected judge records. HW5 input estimates use the frozen prompt, reconstructed input JSON and the known wrapper; output estimates use the saved critique and verdict. Both use `ceil(characters/4)`, a heuristic rather than an exact provider tokenizer. Each saved prediction is counted once per version/batch. That does not establish the number of provider requests: retries and cache hits are unknown.

HW7 before/after history records 15 and 14 logical judge calls. Complete inputs and output critiques for these calls were not retained in committed artifacts. The script estimates input size using the reference judge prompt/wrapper plus the mean serialized HW5 input length, and assumes 200 output tokens per verdict. Different workloads make this a rough surrogate; do not present it as measured spend. The separate later 50-call GitHub Actions execution and one-call access check are excluded because comparable retained usage/input/output records are unavailable in these sources. This exclusion is explicit, not a zero-cost claim. Reference-judge validation predictions were supplied by the course and are not counted as student-paid executions.

Costs assume standard uncached pricing: GPT-4o-mini $0.15/$0.60 and Claude Opus 4.6 $5/$25 per million input/output tokens, checked December 11, 2026. Sources: [OpenAI model pricing](https://developers.openai.com/api/docs/models/gpt-4o-mini) and [Anthropic model pricing](https://platform.claude.com/docs/en/models/opus-4-6/overview). They exclude provider/schema overhead, actual retries, actual caching/cache writes and unretained executions. Estimated historical costs at this price basis may differ from billed amounts.

The audit contains input-file SHA256 hashes so changes to source evidence can be detected. Source datasets stay in their existing locations; no raw traces or secrets are copied into this directory.
