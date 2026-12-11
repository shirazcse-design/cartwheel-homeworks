# HW9 judge cascade

The proxy is GPT-6 Luna with reasoning disabled. The oracle is the frozen personal HW5 `unsupported_factual_claim-v1` judge (GPT-4o-mini). Pass is 1; Fail is 0. The proxy receives the same normalized HW5 trace and frozen prompt, plus a confidence instruction. Oracle verdicts are reused, with no new oracle calls.

The student chose a minimum oracle agreement of 95% before evaluating development thresholds. The student subsequently froze threshold 1.00 before the held-out check. The frozen configuration is recorded in `results/test-frozen-config.json`. The original HW5 oracle has weak agreement with human labels; this cascade is educational and is not ready for CI or monitoring.

## Reproduce development analysis offline

Run from the repository root:

```bash
.venv/bin/python -m cascade.evaluate_development --summarize-only
```

This reads 40 saved development responses, including the original access check, and recreates `results/thresholds.csv` and `results/development-summary.json`. Missing responses cause an error rather than paid calls. Saved responses must match the exact model, prompt hash, trace ID, and request settings. No test examples are evaluated by this command.

The initial development execution used `--approve-calls 39`, after human approval. It disabled automatic retries and saved each returned response before validating it. Do not rerun paid calls to reproduce the table.

## Cost interpretation

Proxy costs use returned input, cache-read, cache-write, and output token counts. Standard GPT-6 Luna prices checked on 2026-12-11 are $0.10 / $0.01 / $0.125 / $0.50 per million respectively, from https://developers.openai.com/api/docs/models/gpt-6-luna. These rates are estimates of billing, not an invoice.

HW5 did not save oracle token usage. Oracle costs use a declared characters/4 approximation on the prompt, trace, and saved critique/verdict, with uncached GPT-4o-mini prices of $0.15 input and $0.60 output per million. Threshold cost includes every proxy call plus estimated oracle calls for fallback examples; cached saved oracle verdicts do not make the modeled deployment fallback free. Human-label agreement is reported separately from oracle agreement.

The access check is one of the 40 development examples, not a 41st example. A separate test evaluation must wait until the student approves and freezes a threshold.

## Reproduce the held-out check offline

```bash
.venv/bin/python -m cascade.check_test --summarize-only
```

The initial execution used `--approve-calls 39` with explicit human approval. This command evaluates only the fixed threshold, not a grid. It checks the saved configuration fingerprint, reads 39 saved HW5 test responses, and rebuilds `results/check.json`. Missing results fail without paid calls in summarize-only mode. No HW8 agent test cases are run. The frozen threshold must not be changed after viewing test results.

## Human deployment decision

The student rejected the cascade for deployment because it increases cost without improving accuracy. At the frozen threshold 1.00, test oracle agreement was 39/39 (100%), but the proxy handled 0/39 examples. Human-label agreement was 28/39 (71.8%), identical to the oracle. Estimated cost was $1.92 per 1,000 cascade verdicts versus $1.07 for the oracle alone. The completed experiment is retained for HW9. See `results/deployment-decision.json` and `results/check.json`. The timed-out request returned no usage, so its unknown billing is excluded from the cost estimate and documented in `results/test-execution-audit.json`.
