"""Build HW9 Part A offline. Estimates are explicit, never provider invoices."""
import ast
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'profile/results'
WRAPPER = ('\n\n--- Trace to evaluate ---\n\nFirst write a critique of the trace against the criterion. '
           'Use specific evidence from the provided trace. Then return result '
           'as exactly Pass when the named failure is absent, or Fail when present.')


def read(name):
    return json.loads((ROOT / name).read_text())


def site(name, function, call):
    tree = ast.parse((ROOT / name).read_text())
    fn = next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == function)
    node = next(n for n in ast.walk(fn) if isinstance(n, ast.Call) and ast.unparse(n.func) == call)
    return f'{name}:{node.lineno}'


def tokens(text):
    # Deliberate heuristic, not tokenization by either provider.
    return math.ceil(len(text) / 4)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sources = ['traces/support_traces.json', 'analysis/state/hw5_trace_inputs.json', 'monitoring/history.jsonl',
               'analysis/state/judges/unsupported_policy_claim-v3.json']
    export = read(sources[0])
    observations = {}
    for trace in export['traces']:
        for obs in trace.get('observations', []):
            if isinstance(obs, dict) and obs.get('type') == 'GENERATION':
                key = obs['id']
                if key in observations:
                    assert observations[key] == obs, 'Conflicting duplicate observation'
                observations[key] = obs
    by_model = {}
    for obs in observations.values():
        model = obs.get('model') or 'unknown'
        item = by_model.setdefault(model, {'calls': 0, 'input': 0, 'output': 0, 'cached': 0, 'cost': 0.0})
        usage = obs.get('usage', {})
        assert usage.get('input') is not None and usage.get('output') is not None
        assert obs.get('calculatedTotalCost') is not None
        item['calls'] += 1
        # usage.input includes cache reads; usageDetails.input may exclude them.
        item['input'] += int(usage['input'])
        item['output'] += int(usage['output'])
        item['cached'] += int(obs.get('usageDetails', {}).get('input_cached_tokens') or 0)
        item['cost'] += float(obs['calculatedTotalCost'])
    rows = []
    for model, item in sorted(by_model.items()):
        rows.append(['customer_conversation', site('server/app.py', 'post_message', 'Runner.run'),
                     'HW3 support export; measured API usage and saved Langfuse generation costs; observation-ID deduplicated; server attribution from scenario-runner architecture',
                     model, item['calls'], item['input'], item['output'], round(item['cost'], 6)])
    inputs = {r['trace_id']: json.dumps(r['trace'], ensure_ascii=False) for r in read('analysis/state/hw5_trace_inputs.json')}
    hw5_calls = hw5_in = hw5_out = 0
    for version in range(3):
        name = f'analysis/state/judges/unsupported_factual_claim-v{version}.json'
        sources.append(name)
        judge = read(name)
        assert judge['model'] == 'gpt-4o-mini'
        for batch, predictions in judge['predictions'].items():
            for tid, prediction in predictions.items():
                assert tid in inputs, f'Missing judge input {tid}'
                critique = judge['critiques'][batch][tid]
                hw5_calls += 1
                hw5_in += tokens(judge['prompt_text'] + WRAPPER + inputs[tid])
                hw5_out += tokens(json.dumps({'critique': critique, 'result': 'Pass' if prediction else 'Fail'}))
    rows.append(['judge', site('analysis/helpers/scale.py', '_run_docetl_map', 'pipeline.run'),
                 'ESTIMATE: HW5 v0-v2 saved prediction records; ceil(characters/4), reconstructed input and saved critique/output; calls are logical verdicts, retries/cache hits unknown; standard uncached pricing',
                 'gpt-4o-mini', hw5_calls, hw5_in, hw5_out, round((hw5_in*.15+hw5_out*.60)/1e6, 6)])
    history = [json.loads(line) for line in (ROOT / 'monitoring/history.jsonl').read_text().splitlines() if line.strip()]
    periods = {r['label']: r for r in history if r['label'] in {'before', 'after'}}
    assert set(periods) == {'before', 'after'}
    calls = sum(r['judge_calls'] for r in periods.values())
    prompt = read('analysis/state/judges/unsupported_policy_claim-v3.json')['prompt_text']
    avg_chars = mean(len(text) for text in inputs.values())
    per_input = tokens(prompt + WRAPPER) + math.ceil(avg_chars / 4)
    est_in, est_out = calls * per_input, calls * 200
    rows.append(['judge', site('monitoring/run_judges.py', 'judge_sample', 'pipeline.run'),
                 'ESTIMATE: HW7 before/after logical judge calls only; input=frozen prompt + wrapper + mean HW5 input size (surrogate); output=assumed 200 tokens/verdict; retries/cache unknown; excludes later 50-call Actions run and access test; standard uncached pricing',
                 'claude-opus-4-6', calls, est_in, est_out, round((est_in*5+est_out*25)/1e6, 6)])
    with (OUT / 'costs.csv').open('w', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['cost_category','call_site','purpose','model','calls','input_tokens','output_tokens','cost_usd'])
        writer.writerows(rows)
    audit = {'scope':'Selected HW3 export, saved HW5 v0-v2 verdicts, and HW7 before/after periods; not all account usage or an invoice.',
             'pricing_checked':'2026-12-11',
             'prices_per_million_tokens_usd':{'gpt-4o-mini':{'input':.15,'output':.60},'claude-opus-4-6':{'input':5,'output':25}},
             'price_sources':['https://developers.openai.com/api/docs/models/gpt-4o-mini','https://platform.claude.com/docs/en/models/opus-4-6/overview'],
             'customer_cached_input_tokens':sum(v['cached'] for v in by_model.values()),
             'hw7_input_surrogate_mean_characters':round(avg_chars,2),
             'estimated_judge_cost_omissions':['Provider/schema overhead','Actual retry requests','Actual caching and cache-write charges','Unretained judge executions'],
             'attribution':'Call sites are application entry points invoking SDK/DocETL, not directly observed stack traces. Lines reflect this checkout.',
             'sources_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in sources}}
    (OUT/'costs-audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    for r in rows:print(f'{r[0]} | {r[1]} | {r[3]} | {r[4]} calls | ${r[-1]:.6f}')
    print('Saved profile/results/costs.csv and costs-audit.json. No API calls.')

if __name__ == '__main__':
    main()
