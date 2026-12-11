"""Rebuild HW9 Part E offline on one common price basis; preserve source results."""
import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = [
    'optimize/results/development-final-gpt-4o-mini-20261210-070427.json',
    'optimize/results/development-fewer-tokens-gpt-4o-mini-20261211-080504.json',
    'optimize/results/development-cache-before-gpt-4o-mini-20261211-094053.json',
    'optimize/results/development-cache-after-gpt-4o-mini-20261211-094339.json',
]
PRICES = {'input': Decimal('.15'), 'cached_input': Decimal('.075'), 'output': Decimal('.60')}


def dominates(a, b):
    return a['score'] >= b['score'] and a['cost'] <= b['cost'] and (a['score'] > b['score'] or a['cost'] < b['cost'])


def main():
    records = []
    audit = []
    expected_ids = None
    for source in SOURCES:
        data = (ROOT / source).read_bytes()
        run = json.loads(data)
        assert run['split'] == 'development' and run['model'] == 'gpt-4o-mini'
        ids = {case['case_id'] for case in run['cases']}
        expected_ids = ids if expected_ids is None else expected_ids
        assert ids == expected_ids and len(ids) == 7
        inp, cached, output = (run[k] for k in ('input_tokens', 'cached_input_tokens', 'output_tokens'))
        assert 0 <= cached <= inp
        total = ((inp - cached) * PRICES['input'] + cached * PRICES['cached_input'] + output * PRICES['output']) / Decimal(1000000)
        cost = total * 100 / run['evaluated_case_runs']
        records.append({'run': run, 'score': Decimal(str(run['score'])), 'cost': cost})
        audit.append({'source': source, 'sha256': hashlib.sha256(data).hexdigest(),
                      'candidate': run['candidate'], 'input_tokens': inp, 'cached_input_tokens': cached,
                      'output_tokens': output, 'evaluated_case_runs': run['evaluated_case_runs'],
                      'original_reported_cost_per_100_conversations_usd': run['cost_per_100_conversations_usd'],
                      'common_price_cost_per_100_conversations_usd': float(cost)})
    rows = []
    for record in records:
        run = record['run']
        rows.append({'candidate': run['candidate'], 'model': run['model'],
                     'development_score': run['score'], 'write_pass_5': run['write_pass_5'],
                     'cost_per_100_conversations_usd': f"{record['cost']:.6f}",
                     'median_latency_seconds': run['median_latency_seconds'],
                     'frontier_status': 'dominated' if any(dominates(other, record) for other in records) else 'frontier'})
    out = ROOT / 'profile/results'
    with (out / 'frontier.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n"); writer.writeheader(); writer.writerows(rows)
    provenance = {'price_basis': 'Common standard prices checked 2026-12-11; API usage repriced offline. Not an invoice.',
                  'prices_per_million_tokens_usd': {k: str(v) for k, v in PRICES.items()},
                  'price_source': 'https://developers.openai.com/api/docs/models/gpt-4o-mini',
                  'formula': '((input-cached)*0.15 + cached*0.075 + output*0.60)/1000000 * 100/evaluated_case_runs',
                  'dominance': 'Equal or better development score and equal or lower cost; at least one strict improvement. Compare unrounded costs.',
                  'write_pass_5': 'Blank means not measured: these seven cases have no expected writes; it does not mean zero or a pass.',
                  'limitations': 'Seven cases, one trial each. Latency and write_pass_5 do not determine dominance. Retain rejected experiments in the table. Human configuration decision pending.',
                  'sources': audit}
    (out / 'frontier-audit.json').write_text(json.dumps(provenance, indent=2) + '\n')
    for row in rows:
        print(json.dumps(row))


if __name__ == '__main__':
    main()
