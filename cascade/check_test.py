"""Check the human-frozen threshold once on HW5 test labels, without tuning."""
import argparse
import json
import math
from datetime import datetime, timezone

from cascade.run_proxy import ROOT, MODEL, ORACLE, digest, prepare
from cascade.evaluate_development import identity, verdict, proxy_cost

OUT = ROOT / 'cascade/results'
FROZEN = OUT / 'test-frozen-config.json'


def summarize(ids, records, frozen):
    oracle = json.loads((ROOT / ORACLE).read_text())
    predictions = {k: v for batch in oracle['predictions'].values() for k, v in batch.items()}
    critiques = {k: v for batch in oracle['critiques'].values() for k, v in batch.items()}
    humans = {r['trace_id']: r['label'] for line in
              (ROOT / 'analysis/state/hw5_labels/unsupported_factual_claim.jsonl').read_text().splitlines()
              if (r := json.loads(line))}
    threshold = frozen['config']['threshold']
    minimum = frozen['config']['minimum_agreement']
    parsed = {tid: verdict(records[tid]) for tid in ids}
    selected = {tid for tid in ids if parsed[tid]['confidence'] >= threshold}
    combined = {tid: int(parsed[tid]['result'] == 'Pass') if tid in selected else predictions[tid] for tid in ids}
    oracle_costs = {}
    for tid in ids:
        _, prompt, _ = prepare(tid)
        prompt = prompt.removesuffix('\nAlso state confidence in your verdict as a number from 0 to 1.')
        inp = math.ceil(len(prompt) / 4)
        out = math.ceil(len(json.dumps({'critique': critiques[tid], 'result': 'Pass' if predictions[tid] else 'Fail'})) / 4)
        oracle_costs[tid] = (inp * .15 + out * .60) / 1e6
    disagreements = [tid for tid in ids if combined[tid] != predictions[tid]]
    human_disagreements = [tid for tid in ids if combined[tid] != humans[tid]]
    cost = sum(proxy_cost(records[t]) + (0 if t in selected else oracle_costs[t]) for t in ids)
    agreement = 1 - len(disagreements) / len(ids)
    result = {'split': 'HW5 test (not HW8 agent test cases)', 'conversations': len(ids),
              'proxy_model': MODEL, 'oracle': ORACLE, 'threshold': threshold,
              'minimum_agreement': minimum, 'agreement_with_oracle': agreement,
              'oracle_disagreements': len(disagreements), 'oracle_disagreement_trace_ids': disagreements,
              'agreement_with_human_labels': 1 - len(human_disagreements) / len(ids),
              'human_disagreements': len(human_disagreements),
              'proxy_count': len(selected), 'oracle_fallback_count': len(ids) - len(selected),
              'proxy_share': len(selected) / len(ids), 'cost_per_1000_verdicts_usd': cost / len(ids) * 1000,
              'oracle_only_agreement_with_human_labels': sum(predictions[t] == humans[t] for t in ids) / len(ids),
              'oracle_only_estimated_cost_per_1000_verdicts_usd': sum(oracle_costs.values()) / len(ids) * 1000,
              'proxy_total_usage_based_estimated_cost_usd': sum(proxy_cost(r) for r in records.values()),
              'meets_agreement_requirement': agreement >= minimum,
              'required_outcome': 'reject' if agreement < minimum else 'agreement requirement met; human deployment decision pending',
              'threshold_changed_after_test': False, 'new_oracle_calls': 0, 'agent_case_runs': 0,
              'cost_method': 'Proxy API-reported input/cache read/cache write/output tokens at standard rates .10/.01/.125/.50 per million. Oracle input and output estimated by ceil(characters/4), uncached .15/.60 rates. Hypothetical deployment cost includes oracle fallback; no oracle calls were made. Not an invoice.',
              'frozen_config_sha256': frozen['config_sha256'],
              'readiness': 'Educational only: HW5 oracle has weak human-label agreement; not ready for CI or monitoring.'}
    (OUT / 'check.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approve-calls', type=int, default=0)
    parser.add_argument('--summarize-only', action='store_true')
    args = parser.parse_args()
    config_text = (ROOT / 'cascade/config.json').read_text()
    config = json.loads(config_text)
    if config['threshold'] != 1.0 or config['minimum_agreement'] != .95 or not config.get('threshold_frozen_at'):
        raise SystemExit('Expected the human-frozen 1.00 threshold and 95% agreement requirement.')
    ids = json.loads((ROOT / 'analysis/state/splits.json').read_text())['unsupported_factual_claim']['test']
    dev = json.loads((ROOT / 'analysis/state/splits.json').read_text())['unsupported_factual_claim']['dev']
    assert len(ids) == 39 and not set(ids).intersection(dev)
    prepared = [(*prepare(tid), OUT / 'test' / f'{tid}.json') for tid in ids]
    records, pending = {}, []
    for tid, prompt, oracle, path in prepared:
        if path.exists():
            record = json.loads(path.read_text())
            if any(record.get(k) != v for k, v in identity(tid, prompt, oracle).items()):
                raise ValueError(f'Saved configuration mismatch: {path}')
            verdict(record); records[tid] = record
        else:
            pending.append((tid, prompt, oracle, path))
    if pending and (args.summarize_only or args.approve_calls != len(pending)):
        raise SystemExit(f'{len(pending)} new calls required; matching explicit approval required.')
    if FROZEN.exists():
        frozen = json.loads(FROZEN.read_text())
        if frozen['config_sha256'] != digest(config_text):
            raise SystemExit('Configuration changed after test was frozen; refusing evaluation.')
    elif args.summarize_only:
        raise SystemExit('No frozen test configuration found.')
    else:
        frozen = {'config': config, 'config_sha256': digest(config_text),
                  'test_ids': ids, 'saved_before_calls_at': datetime.now(timezone.utc).isoformat(),
                  'authorization': 'Human approved 39-call held-out cascade check.'}
        with FROZEN.open('x') as f:
            f.write(json.dumps(frozen, indent=2) + '\n')
    assert frozen['test_ids'] == ids
    if pending:
        from observability.instrument import load_env
        from openai import OpenAI
        load_env(); client = OpenAI(max_retries=0)
        schema = {'type': 'object', 'properties': {'critique': {'type': 'string'},
                  'result': {'type': 'string', 'enum': ['Pass', 'Fail']},
                  'confidence': {'type': 'number', 'minimum': 0, 'maximum': 1}},
                  'required': ['critique', 'result', 'confidence'], 'additionalProperties': False}
        for tid, prompt, oracle, path in pending:
            response = client.chat.completions.create(model=MODEL, reasoning_effort='none', max_completion_tokens=1024,
                messages=[{'role': 'user', 'content': prompt}], response_format={'type': 'json_schema',
                'json_schema': {'name': 'proxy_verdict', 'strict': True, 'schema': schema}})
            record = {**identity(tid, prompt, oracle), 'response': response.model_dump(mode='json')}
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('x') as f:
                f.write(json.dumps(record, indent=2) + '\n')
            verdict(record); records[tid] = record
            print(f'Saved {len(records)}/{len(ids)} test responses', flush=True)
    summarize(ids, records, frozen)


if __name__ == '__main__':
    main()
