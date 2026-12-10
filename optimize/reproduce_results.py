"""Recompute committed HW8 scores and frontier membership offline; no API calls."""
from __future__ import annotations
import csv
import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent


def main() -> None:
    from optimize.workflow import mark_dominated
    rows = list(csv.DictReader((ROOT / 'results/frontier.csv').open()))
    calculated = []
    print('OFFLINE: saved results only; no model or judge calls.\n')
    for row in rows:
        number = int(row['configuration'])
        data = json.loads((ROOT / f'results/test-configuration-{number}.json').read_text())
        score = mean(case['passes'] / case['runs'] for case in data['cases'])
        assert abs(score - float(row['score'])) <= 0.000001
        assert sum(case['runs'] for case in data['cases']) == data['evaluated_case_runs']
        cost = data['cost_usd'] / data['evaluated_case_runs'] * 100
        # Saved total dollars and normalized costs are rounded independently.
        assert abs(cost - float(row['cost_per_100_conversations_usd'])) < 0.0001
        calculated.append({'configuration': number, 'score': score,
                           'cost_per_100_conversations_usd': float(row['cost_per_100_conversations_usd'])})
        print(f"Configuration {number}: {score:.2%} ({sum(c['passes'] for c in data['cases'])}/{len(data['cases'])}); "
              f"agent cost/100 = ${float(row['cost_per_100_conversations_usd']):.6f}")
    for actual, saved in zip(mark_dominated(calculated), rows):
        assert actual['dominated'] == (saved['dominated'] == 'True')
    print('\nVerified all four scores and frontier membership against frontier.csv.')
    print('This reproduces arithmetic from saved observations, not fresh model behavior.')

if __name__ == '__main__':
    main()
