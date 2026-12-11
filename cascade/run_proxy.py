"""HW9 proxy access check. Defaults to an offline plan; never calls the oracle."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from analysis.helpers.normalization import normalize_trace

ROOT = Path(__file__).resolve().parents[1]
MODEL = "gpt-6-luna"
ORACLE = "analysis/state/judges/unsupported_factual_claim-v1.json"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def prepare(selected_id=None):
    oracle = json.loads((ROOT / ORACLE).read_text())
    split = json.loads((ROOT / "analysis/state/splits.json").read_text())
    ids = split["unsupported_factual_claim"]["dev"]
    records = json.loads((ROOT / "analysis/state/hw5_trace_inputs.json").read_text())
    trace = next(normalize_trace(r) for r in records if r["trace_id"] == (selected_id or ids[0]))
    prompt = (oracle["prompt_text"] + "\n\n--- Trace to evaluate ---\n"
              + trace["text"] + "\n\n"
              "First write a critique of the trace against the criterion. "
              "Use specific evidence from the provided trace. Then return result "
              "as exactly Pass when the named failure is absent, or Fail when present."
              "\nAlso state confidence in your verdict as a number from 0 to 1.")
    return trace["trace_id"], prompt, oracle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--access-check", action="store_true")
    parser.add_argument("--approve-calls", type=int, default=0)
    args = parser.parse_args()
    trace_id, prompt, oracle = prepare()
    output = ROOT / "cascade/results/access-check.json"
    identity = {"model": MODEL, "reasoning_effort": "none", "trace_id": trace_id,
                "prompt_sha256": digest(prompt), "oracle_path": ORACLE,
                "oracle_prompt_sha256": digest(oracle["prompt_text"]),
                "max_completion_tokens": 1024}
    if not args.access_check:
        print(json.dumps({**identity, "mode": "offline_plan", "planned_judge_calls": 1,
                          "agent_case_runs": 0, "new_oracle_calls": 0,
                          "minimum_agreement": "pending human choice"}, indent=2))
        return
    if args.approve_calls != 1:
        parser.error("The access check requires explicit --approve-calls 1.")
    if output.exists():
        raise SystemExit("Access-check result already exists; refusing another paid call.")
    from observability.instrument import load_env
    from openai import OpenAI
    load_env()
    schema = {"type": "object", "properties": {
        "critique": {"type": "string"},
        "result": {"type": "string", "enum": ["Pass", "Fail"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1}},
        "required": ["critique", "result", "confidence"], "additionalProperties": False}
    response = OpenAI(max_retries=0).chat.completions.create(
        model=MODEL, reasoning_effort="none", max_completion_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_schema", "json_schema": {
            "name": "proxy_verdict", "strict": True, "schema": schema}})
    # Save the complete returned evidence before parsing, including refusals or truncation.
    record = {**identity, "response": response.model_dump(mode="json")}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(record, indent=2) + "\n")
    choice = response.choices[0]
    if choice.finish_reason != "stop" or choice.message.refusal:
        raise SystemExit(f"Response saved for inspection: {output}")
    verdict = json.loads(choice.message.content)
    assert verdict["result"] in ("Pass", "Fail")
    assert 0 <= verdict["confidence"] <= 1
    print(json.dumps({"saved": str(output), "verdict": verdict,
                      "usage": response.usage.model_dump()}, indent=2))


if __name__ == "__main__":
    main()
