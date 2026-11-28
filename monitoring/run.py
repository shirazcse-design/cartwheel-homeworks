"""Validated, cached monitoring; dry-run unless a judge-call count is approved."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from monitoring.sample import DEFAULT_RISK_GROUPS, select_traces

ROOT = Path(__file__).resolve().parents[1]


def build_conversations(traces: list[dict], model: str, expected_ids: set[str] | None = None) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    seen = set()
    for trace in traces:
        meta = trace.get('meta', {})
        key = meta.get('scenario_id') if expected_ids is not None else meta.get('session_id')
        if expected_ids is not None and key not in expected_ids:
            continue
        if not key:
            raise ValueError('eligible trace has no conversation identifier')
        if trace['id'] in seen:
            raise ValueError('duplicate trace id')
        seen.add(trace['id'])
        models = trace.get('models', [])
        if not models or any(m != model and not m.startswith(model + '-20') for m in models):
            raise ValueError(f"missing or mismatched model on {trace['id']}")
        groups.setdefault(key, []).append(trace)
    if expected_ids is not None and set(groups) != expected_ids:
        raise ValueError(f'missing scenario IDs: {sorted(expected_ids - set(groups))}')
    records = []
    for key, rows in sorted(groups.items()):
        rows.sort(key=lambda t: (t['timestamp'], t['id']))
        sessions = {t.get('meta', {}).get('session_id') for t in rows}
        if expected_ids is not None and (None in sessions or len(sessions) != 1):
            raise ValueError(f'{key}: multiple retries or missing session id')
        messages = [m for t in rows for m in t['trace']]
        # Whitelist message roles/data: no annotations, scenario answers, or metadata.
        lines = []
        for m in messages:
            role = m.get('role')
            if role not in {'user', 'assistant', 'tool_call', 'tool_result', 'observation'}:
                continue
            value = m.get('arguments') if role == 'tool_call' else m.get('text', m.get('content'))
            if value is not None:
                text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
                lines.append(f'{role}: {text}')
        records.append({'id': rows[-1]['id'], 'text': '\n'.join(lines),
            'tools': sorted({m['name'] for m in messages if m.get('role') == 'tool_call' and m.get('name')}),
            'turn_count': sum(m.get('role') == 'user' for m in messages),
            'trace_count': len(rows)})
    return records


def fetch_period(start: str, end: str) -> list[dict]:
    from langfuse import get_client
    from analysis.helpers.normalization import normalize_trace
    client = get_client()
    traces = []
    page = 1
    while True:
        response = client.api.trace.list(from_timestamp=datetime.fromisoformat(start.replace('Z', '+00:00')),
            to_timestamp=datetime.fromisoformat(end.replace('Z', '+00:00')), page=page, limit=100)
        for summary in response.data:
            normalized = normalize_trace(client.api.trace.get(summary.id))
            if normalized.get('meta', {}).get('scenario_id'):
                traces.append(normalized)
        if page * 100 >= response.meta.total_items:
            return traces
        page += 1


def run(config: dict, period: dict, *, rolling: bool = False, approved_calls: int | None = None,
        output_dir: Path | None = None, post: bool = False, scheduled: bool = False) -> dict:
    from monitoring.run_judges import judge_sample, judge_test_data, load_monitoring_judge
    from monitoring.correct import corrected_mode_prevalence
    from monitoring.write_scores import build_score_records, post_scores
    from monitoring.chart import prevalence_chart
    output_dir = output_dir or ROOT / '.monitoring'
    output_dir.mkdir(parents=True, exist_ok=True)
    file_label = re.sub(r'[^A-Za-z0-9._-]', '-', period['label'])
    expected = None if rolling else {json.loads(l)['id'] for l in
        (ROOT / 'scenarios/monitoring_scenarios.jsonl').read_text().splitlines() if l.strip()}
    if expected is not None and len(expected) != 50:
        raise ValueError('comparison requires exactly 50 scenario IDs')
    traces = fetch_period(period['from'], period['to'])
    records = build_conversations(traces, config['model'], expected)
    if expected is not None:
        scenarios = [json.loads(l) for l in (ROOT / 'scenarios/monitoring_scenarios.jsonl').read_text().splitlines() if l.strip()]
        counts = {}
        for t in traces:
            sid = t.get('meta', {}).get('scenario_id')
            if sid in expected:
                counts[sid] = counts.get(sid, 0) + sum(m.get('role') == 'user' for m in t['trace'])
        for scenario in scenarios:
            if counts.get(scenario['id']) != 1 + len(scenario.get('followups', [])):
                raise ValueError(f"{scenario['id']}: incomplete or duplicated scripted turns")
    plan = select_traces(records, config['random_rate'], {k: DEFAULT_RISK_GROUPS[k] for k in config['risk_groups']})
    judge = load_monitoring_judge(config['judge_id'])
    summary = {'label': period['label'], 'judge_id': config['judge_id'], 'model': config['model'],
        'from': period['from'], 'to': period['to'],
        'trace_count': sum(t['trace_count'] for t in records), 'conversation_count': len(records),
        'random_count': len(plan['random']), 'risk_counts': {k: len(v) for k, v in plan['risk_groups'].items()},
        'judge_calls': len(plan['to_judge'])}
    fingerprint = hashlib.sha256(json.dumps({'judge': judge['prompt_hash'], 'model': judge['model'],
        'records': plan['to_judge']}, sort_keys=True).encode()).hexdigest()
    cache = output_dir / f'{fingerprint}.json'
    missing = 0 if cache.exists() else len(plan['to_judge'])
    summary['uncached_judge_calls'] = missing
    print(json.dumps(summary, indent=2))
    (output_dir / f"{file_label}-plan.json").write_text(json.dumps(summary, indent=2)+'\n')
    if scheduled and records:
        cap = config.get('schedule', {}).get('max_judge_calls', 0)
        if not config.get('schedule', {}).get('enabled') or missing > cap:
            raise ValueError(f'scheduled judging not authorized for {missing} calls')
        approved_calls = missing
    if not records:
        summary['status'] = 'empty; no judge calls'
    elif approved_calls is None:
        return summary
    else:
        if missing != approved_calls:
            raise ValueError(f'approval count {approved_calls} differs from uncached calls {missing}')
        verdicts = json.loads(cache.read_text()) if cache.exists() else judge_sample(config['judge_id'], plan['to_judge'])
        if not cache.exists(): cache.write_text(json.dumps(verdicts, indent=2)+'\n')
        random = {t['id']: verdicts[t['id']] for t in plan['random']}
        risk = {t['id']: verdicts[t['id']] for rows in plan['risk_groups'].values() for t in rows}
        labels, predictions = judge_test_data(config['judge_id'])
        estimate = corrected_mode_prevalence(list(random.values()), labels, predictions)
        summary.update(estimate)
        scores = build_score_records(config['judge_mode'], random, risk, estimate, period['label'])
        if post: summary['scores_written'] = post_scores(scores)
        (output_dir / f"{file_label}-scores.json").write_text(json.dumps(scores, indent=2)+'\n')
        summary['threshold_exceeded'] = estimate['corrected'] > config['threshold']
    history_path = ROOT / 'monitoring/history.jsonl'
    history = [json.loads(l) for l in history_path.read_text().splitlines()] if history_path.exists() else []
    history = [h for h in history if h['label'] != period['label']] + [summary]
    history_path.write_text(''.join(json.dumps(h)+'\n' for h in history))
    points = [h for h in history if 'corrected' in h]
    if points: (ROOT / 'monitoring/prevalence.svg').write_text(prevalence_chart(points, config['threshold'], config['judge_mode']))
    return summary


def main():
    from observability.instrument import load_env
    load_env()
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--period')
    group.add_argument('--last-hours', type=float)
    parser.add_argument('--approve-judge-calls', type=int)
    parser.add_argument('--post-scores', action='store_true')
    parser.add_argument('--scheduled', action='store_true')
    args = parser.parse_args()
    config = json.loads((ROOT / 'monitoring/config.json').read_text())
    if args.last_hours is not None:
        if args.last_hours <= 0: raise ValueError('hours must be positive')
        now = datetime.now(timezone.utc)
        period = {'label': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'from': (now-timedelta(hours=args.last_hours)).isoformat(), 'to': now.isoformat()}
    else:
        period = next(p for p in config['periods'] if p['label'] == args.period)
    run(config, period, rolling=args.last_hours is not None, approved_calls=args.approve_judge_calls, post=args.post_scores, scheduled=args.scheduled)

if __name__ == '__main__': main()
