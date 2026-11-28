"""Bias-corrected failure prevalence for a monitoring period."""

from __future__ import annotations

from typing import Any, Sequence


def corrected_mode_prevalence(
    sample_preds: Sequence[int],
    test_labels: Sequence[int],
    test_preds: Sequence[int],
    confidence: float = 0.95,
    bootstrap_iterations: int = 20000,
    seed: int | None = 7,
) -> dict[str, Any]:
    """Bias-corrected live prevalence for one mode from sampled verdicts.

    The contract, precisely:

      1. ``raw`` is the uncorrected flag rate: ``mean(sample_preds)``.
      2. Compute the frozen judge's failure sensitivity and pass specificity
         from ``test_labels`` and ``test_preds``. Both use the monitoring
         convention that 1 means a failure is present. Failure sensitivity is
         the flagged fraction of human-labeled failures. Pass specificity is
         the unflagged fraction of human-labeled passes.
      3. Compute the Rogan-Gladen point estimate, then resample the held-out
         records and sampled predictions to obtain a percentile-bootstrap
         interval. Use a seeded NumPy generator so the committed result is
         reproducible.
      4. Resample the monitoring predictions and the paired held-out records
         independently with replacement. Keep their original sample sizes.
         Discard a draw if the correction cannot be computed. Clamp each
         retained estimate to [0, 1], then take the percentile interval.
         Raise ``ValueError`` if no replicate is valid.

    Args:
        sample_preds: the judge's 0/1 verdicts over the UNIFORM BASE sample
            only (never the risk strata; they are biased toward failure by
            design).
        test_labels: human labels for the frozen Homework 5 judge's test
            split.
        test_preds: the frozen judge's predictions on that test split.
        confidence: interval confidence level.
        bootstrap_iterations: number of percentile-bootstrap replicates.
        seed: numpy seed for a reproducible interval; None leaves the RNG
            untouched.

    Returns:
        {"raw", "corrected", "ci_low", "ci_high", "confidence",
         "failure_sensitivity", "pass_specificity", "n_sample"}
        with "corrected" clamped to [0, 1] and rates rounded to 4 places.

    Raises:
        ValueError: if an input is empty, the held-out inputs have different
            lengths, a value is not 0 or 1, a class is absent, the judge is
            missing a usable correction, or no bootstrap replicate is valid.
    """
    import numpy as np
    from analysis.helpers.reporting import _estimate_prevalence
    if (not len(sample_preds) or not len(test_labels) or len(test_labels) != len(test_preds)
            or any(v not in (0, 1) for seq in (sample_preds, test_labels, test_preds) for v in seq)
            or set(test_labels) != {0, 1} or not 0 < confidence < 1
            or bootstrap_iterations < 1):
        raise ValueError("nonempty binary samples, both test classes, and valid settings required")
    labels, preds = np.asarray(test_labels), np.asarray(test_preds)
    sensitivity = float(preds[labels == 1].mean())
    specificity = float((1 - preds[labels == 0]).mean())
    if sensitivity + specificity <= 1:
        raise ValueError("judge has no usable prevalence correction")
    corrected, low, high = _estimate_prevalence(test_labels, test_preds, sample_preds,
        bootstrap_iterations=bootstrap_iterations, confidence_level=confidence, seed=seed)
    if not all(np.isfinite(v) for v in (corrected, low, high)):
        raise ValueError("no valid correction replicates")
    return {"raw": round(float(np.mean(sample_preds)), 4), "corrected": round(corrected, 4),
            "ci_low": round(low, 4), "ci_high": round(high, 4), "confidence": confidence,
            "failure_sensitivity": round(sensitivity, 4), "pass_specificity": round(specificity, 4),
            "n_sample": len(sample_preds)}
