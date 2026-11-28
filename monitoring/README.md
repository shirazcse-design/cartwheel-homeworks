# Homework 7: unsupported policy claim monitoring

## Results and interpretation

The frozen reference judge is `unsupported_policy_claim-v3`, using `claude-opus-4-6` with its unchanged prompt, normalized inputs and verdict parser. Cartwheel used `gpt-4o-mini` in both periods. The same 50 scenarios produced 81 traces in each period. The instructor-approved exception replaces the incomplete original HW3 period with two fresh complete runs; separate retries were not combined.

| Period | Random sample | Raw failure rate | Corrected rate | 95% bootstrap interval | Risk flags |
|---|---:|---:|---:|---:|---:|
| Before | 10/50 | 0% | 0% | 0–0% | 0/5 |
| After | 10/50 | 30% | 31.69% | 0–75.63% | 2/5 |

Failure sensitivity is 0.8333 and pass specificity is 0.9474. The correction uses only the uniform random sample. Risk groups select every conversation containing a policy lookup. The union was judged once: 15 conversations before and 14 after. Overlapping memberships receive separate random and risk scores.

### 1. Did the corrected estimate move?

The observed corrected estimate increased from 0% to 31.69%, crossing the 15% threshold chosen before judging. The agent configuration and scenario set were unchanged, so these two stochastic runs do not establish a causal deployment regression.

### 2. Do the intervals support a conclusion?

The result is uncertain. Each random sample contains only ten conversations, and the after interval is wide and includes zero. The before interval collapses to zero because bootstrapping an all-zero sample cannot generate a failure; this does not establish zero population risk. Judge calibration is also based on a finite held-out set. The threshold crossing is an investigation signal, not proof of deterioration.

### 3. What did risk sampling reveal?

Risk sampling flagged an additional conversation about store-specific cancellation rules that the random sample missed. Another risk flag overlaps the random sample: a definite return deadline asserted without checking the store overrides mentioned in the retrieved policy. Across both score types there are five flag records on four unique conversations. The combined daily dashboard averages (15% random, 20% risk) pool both periods and must not replace the per-period estimates above. Risk rates are diagnostic, not population prevalence estimates.

### 4. What should happen after a threshold crossing?

Inspect complete flagged conversations against retrieved policies and tool results, confirm or reject each flag, and turn confirmed failures into Homework 6 evaluation cases. The inspection in [flagged-review.md](flagged-review.md) proposes three concerns and one likely judge false positive: cancellation was explicitly confirmed by a successful tool result. These are assistant recommendations pending the student's final assessment. Preserve the frozen judge and its original scores; investigate disagreements rather than silently relabeling the measurements.

## Dashboard and evidence

[HW7 – Policy Claim Monitoring](http://localhost:3000/project/cartwheel-dev/dashboards/cmx0rj8zr0006qy07brmjnuv1) contains separate random and risk average-score charts. On the Scores page, select both `unsupported_policy_claim_verdict` and `unsupported_policy_claim_risk_verdict`, with Numeric Value minimum and maximum both 1, to inspect flagged traces. The student verified the two charts and the five-row flagged view through screenshots. Empty time buckets in a chart are not verified zero-failure observations.

The period ranges and approval records are in [config.json](config.json), estimates in [history.jsonl](history.jsonl), and the period comparison with intervals and threshold in [prevalence.svg](prevalence.svg). Stable score IDs were checked by rerunning the after period from cached predictions with zero new model calls.

## Workflow setup and operation

The workflow `.github/workflows/monitor.yml` supports a manual preview (default: no model calls), manual paid execution within the approved cap, and a daily trigger at 16:17 UTC (8:17 AM PST / 9:17 AM PDT). It uses the dedicated self-hosted runner labelled `hw7-monitor`, because Langfuse is on this computer. Keep Docker, Langfuse and the runner running.

From a normal Terminal in the repository, run:

```bash
.venv/bin/python -m monitoring.setup_github
```

This copies only the three required secret values from the local environment to this repository's GitHub Actions secrets using standard input, sets `LANGFUSE_HOST`, and leaves paid scheduling disabled unless the committed configuration contains an explicit approval. It never prints secret values. It uses the existing Terminal GitHub login; another login is not required if `gh api user` already works there.

After committing and pushing the HW7 files, dispatch a preview on that branch:

```bash
gh workflow run monitor.yml --repo shirazcse-design/cartwheel-homeworks --ref codex/hw6-ci -f execute_judges=false
```

A preview verifies fetching and sampling, but is not evidence of a completed paid monitor run. Manual paid execution requires `execute_judges=true` and an exact `approved_judge_calls` input explicitly approved by the student for that dispatch. A mismatch stops before judging. This does not enable recurring execution; scheduled paid runs separately require an approved configuration cap. Scheduled events require the workflow to be on the default branch as well as `HW7_MONITOR_ENABLED=true`. An empty eligible window records zero counts and succeeds without judging. Nonempty windows exceeding the approved cap stop before judge calls. Workflow artifacts are uploaded even after failure and exclude raw trace exports and secrets.

GitHub secrets and host were configured from the student Terminal. The full manual monitoring workflow succeeded on main: [run 46185974466](https://github.com/shirazcse-design/cartwheel-homeworks/actions/runs/46185974466). The student supplied the successful job output, including execution of the approved manual monitor and artifact upload. The scheduled step was skipped in this manual run; recurring paid monitoring remains disabled. The final video (maximum five minutes) and final interpretation belong to the student.

## One-time workflow approval

The student approved one manual run with 50 new `claude-opus-4-6` judge calls and zero new agent runs. Recurring paid monitoring remains disabled. The workflow checks the current uncached call count against 50 before judging; the student reported successful execution in run 46185974466. Exact billed token usage has not been verified. The successful no-call preview is [run 46184337767](https://github.com/shirazcse-design/cartwheel-homeworks/actions/runs/46184337767).

## Final workflow evidence

- Full manual run: https://github.com/shirazcse-design/cartwheel-homeworks/actions/runs/46185974466
- Result supplied by student: success, monitor duration 1 minute 23 seconds.
- Approved manual execution and artifact upload: passed.
- No new agent runs were requested. The dispatch approved exactly 50 new judge calls.
- Daily schedule is present in the workflow, but automatic paid execution is disabled by `HW7_MONITOR_ENABLED=false` and the local schedule approval configuration. An automatic scheduled execution has not been demonstrated.
- Node.js action-version deprecation annotation was a warning and did not fail the run.
