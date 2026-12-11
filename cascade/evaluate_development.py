"""Run only the frozen HW5 development split; resume saved responses without retries."""
import argparse
import csv
import json
import math
from pathlib import Path

from cascade.run_proxy import ROOT, MODEL, ORACLE, digest, prepare

OUT = ROOT / 'cascade/results'


def identity(trace_id, prompt, oracle):
    return {'model': MODEL, 'reasoning_effort': 'none', 'trace_id': trace_id,
            'prompt_sha256': digest(prompt), 'oracle_path': ORACLE,
            'oracle_prompt_sha256': digest(oracle['prompt_text']), 'max_completion_tokens': 1024}


def verdict(record):
    choice = record['response']['choices'][0]
    if choice['finish_reason'] != 'stop' or choice['message'].get('refusal'):
        raise ValueError('Incomplete/refused response; inspect saved evidence before continuing.')
    data = json.loads(choice['message']['content'])
    if data['result'] not in ('Pass', 'Fail') or not 0 <= data['confidence'] <= 1:
        raise ValueError('Invalid proxy output')
    return data


def proxy_cost(record):
    usage = record['response']['usage']
    details = usage.get('prompt_tokens_details') or {}
    reads = details.get('cached_tokens', 0) or 0
    writes = details.get('cache_write_tokens', 0) or 0
    plain = usage['prompt_tokens'] - reads - writes
    if plain < 0:
        raise ValueError('Overlapping cache token accounting requires inspection.')
    # Standard per-million rates, including separately returned cache-write tokens.
    return (plain * .10 + reads * .01 + writes * .125 + usage['completion_tokens'] * .50) / 1e6


def summarize(ids, records, config):
    oracle = json.loads((ROOT / ORACLE).read_text())
    predictions = {k: v for batch in oracle['predictions'].values() for k, v in batch.items()}
    critiques = {k: v for batch in oracle['critiques'].values() for k, v in batch.items()}
    humans = {r['trace_id']: r['label'] for line in
              (ROOT / 'analysis/state/hw5_labels/unsupported_factual_claim.jsonl').read_text().splitlines()
              if (r := json.loads(line))}
    # Oracle usage was not saved. Explicit characters/4 estimate; no oracle API calls.
    oracle_costs = {}
    for tid in ids:
        _, prompt, _ = prepare(tid)
        prompt = prompt.removesuffix('\nAlso state confidence in your verdict as a number from 0 to 1.')
        inp = math.ceil(len(prompt) / 4)
        out = math.ceil(len(json.dumps({'critique': critiques[tid], 'result': 'Pass' if predictions[tid] else 'Fail'})) / 4)
        oracle_costs[tid] = (inp * .15 + out * .60) / 1e6
    parsed = {tid: verdict(records[tid]) for tid in ids}
    thresholds = sorted({i / 20 for i in range(21)} | {v['confidence'] for v in parsed.values()})
    rows = []
    for threshold in thresholds:
        selected = {tid for tid in ids if parsed[tid]['confidence'] >= threshold}
        combined = {tid: int(parsed[tid]['result'] == 'Pass') if tid in selected else predictions[tid] for tid in ids}
        cost = sum(proxy_cost(records[tid]) + (0 if tid in selected else oracle_costs[tid]) for tid in ids)
        rows.append({'threshold': threshold,
                     'agreement_with_oracle': sum(combined[t] == predictions[t] for t in ids) / len(ids),
                     'agreement_with_human_labels': sum(combined[t] == humans[t] for t in ids) / len(ids),
                     'proxy_share': len(selected) / len(ids),
                     'cost_per_1000_verdicts_usd': cost / len(ids) * 1000})
    with (OUT / 'thresholds.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n"); writer.writeheader(); writer.writerows(rows)
    eligible = [r for r in rows if r['agreement_with_oracle'] >= config['minimum_agreement']]
    summary = {'split': 'HW5 development', 'conversations': len(ids),
               'minimum_agreement': config['minimum_agreement'],
               'lowest_qualifying_threshold': eligible[0] if eligible else None,
               'threshold_selection': ('Human-frozen threshold: ' + str(config['threshold'])) if config['threshold'] is not None else 'Pending human approval; config threshold remains unset.',
               'oracle_only_agreement_with_human_labels': sum(predictions[t] == humans[t] for t in ids) / len(ids),
               'oracle_only_estimated_cost_per_1000_verdicts_usd': sum(oracle_costs.values()) / len(ids) * 1000,
               'proxy_total_usage_based_estimated_cost_usd': sum(proxy_cost(r) for r in records.values()),
               'cost_method': 'Proxy API-reported input/cache read/cache write/output tokens at standard rates .10/.01/.125/.50 per million. Oracle input and output estimated by ceil(characters/4), uncached .15/.60 rates. These are estimates, not an invoice. Oracle fallback costs are hypothetical; saved verdicts reused.',
               'price_source': config['price_source'], 'price_checked': config['price_checked'],
               'test_evaluated': False}
    (OUT / 'development-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approve-calls', type=int, default=0)
    parser.add_argument('--summarize-only', action='store_true')
    args = parser.parse_args()
    config = json.loads((ROOT / 'cascade/config.json').read_text())
    if config['minimum_agreement'] is None or (config['threshold'] is not None and not args.summarize_only):
        raise SystemExit('Agreement must be chosen first and threshold must remain unset.')
    ids = json.loads((ROOT / 'analysis/state/splits.json').read_text())['unsupported_factual_claim']['dev']
    records = {}
    pending = []
    for tid in ids:
        _, prompt, oracle = prepare(tid)
        path = OUT / 'development' / f'{tid}.json'
        access = OUT / 'access-check.json'
        source = path if path.exists() else access if access.exists() and json.loads(access.read_text())['trace_id'] == tid else None
        if source:
            record = json.loads(source.read_text())
            if any(record.get(k) != v for k, v in identity(tid, prompt, oracle).items()):
                raise ValueError(f'Saved configuration mismatch: {source}')
            verdict(record); records[tid] = record
        else:
            pending.append((tid, prompt, oracle, path))
    if pending and (args.summarize_only or args.approve_calls != len(pending)):
        raise SystemExit(f'{len(pending)} new calls required. Explicit matching approval required.')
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
            print(f'Saved {len(records)}/{len(ids)} development responses', flush=True)
    summarize(ids, records, config)


if __name__ == '__main__':
    main()
