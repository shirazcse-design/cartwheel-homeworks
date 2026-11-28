import pytest
from monitoring.run import build_conversations


def trace(tid='a', sid='s', session='session', model='gpt-4o-mini'):
    return {'id': tid, 'timestamp': tid, 'models': [model],
        'meta': {'scenario_id': sid, 'session_id': session},
        'trace': [{'role': 'user', 'text': 'question'},
                  {'role': 'tool_call', 'name': 'get_policy', 'arguments': {'policy_id': 'cw-returns'}},
                  {'role': 'tool_result', 'name': 'get_policy', 'content': {'body': '30 days'}},
                  {'role': 'assistant', 'text': 'answer'}],
        'scenario': {'expected': 'MUST NEVER LEAK'}, 'human_label': 'FAIL'}


def test_conversation_order_final_trace_and_risk_evidence():
    rows = build_conversations([trace('b'), trace('a')], 'gpt-4o-mini', {'s'})
    assert rows[0]['id'] == 'b'
    assert rows[0]['turn_count'] == 2
    assert rows[0]['tools'] == ['get_policy']
    assert '30 days' in rows[0]['text']
    assert 'MUST NEVER LEAK' not in rows[0]['text']
    assert 'FAIL' not in rows[0]['text']


@pytest.mark.parametrize('traces,expected', [([], {'s'}),
    ([trace(), trace('b', session='retry')], {'s'}),
    ([trace(model='different')], {'s'}), ([trace(), trace()], {'s'})])
def test_reject_incomplete_mixed_model_retries_and_duplicate_ids(traces, expected):
    with pytest.raises(ValueError):
        build_conversations(traces, 'gpt-4o-mini', expected)


def test_rolling_groups_sessions_instead_of_scenarios():
    rows = build_conversations([trace(), trace('b', session='new')], 'gpt-4o-mini')
    assert len(rows) == 2


def test_empty_scheduled_window_never_calls_judge(tmp_path, monkeypatch):
    import monitoring.run as module
    import monitoring.run_judges as judges
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    (tmp_path / 'monitoring').mkdir()
    monkeypatch.setattr(module, 'fetch_period', lambda *_: [])
    monkeypatch.setattr(judges, 'load_monitoring_judge', lambda _: {'prompt_hash': 'hash', 'model': 'frozen-model'})
    def forbidden(*args, **kwargs):
        pytest.fail('empty window must not call judge')
    monkeypatch.setattr(judges, 'judge_sample', forbidden)
    config = {'model': 'gpt-4o-mini', 'judge_id': 'reference', 'random_rate': .2,
              'risk_groups': ['policy_lookup'], 'threshold': .15}
    result = module.run(config, {'label': '2026-11-28T19:58:09Z', 'from': 'start', 'to': 'end'},
                        rolling=True, scheduled=True, output_dir=tmp_path / 'out')
    assert result['label'] == '2026-11-28T19:58:09Z'
    assert (tmp_path / 'out/2026-11-28T19-58-09Z-plan.json').exists()
    assert not any(':' in p.name for p in (tmp_path / 'out').iterdir())
    assert result['judge_calls'] == 0
    assert result['conversation_count'] == 0
    assert (tmp_path / 'monitoring/history.jsonl').exists()


def test_server_shutdown_flushes_tracing(monkeypatch):
    import asyncio
    import server.app as server
    import langfuse
    flushed = []
    monkeypatch.setattr(server, 'load_env', lambda: None)
    monkeypatch.setattr(server, 'setup_tracing', lambda: True)
    class Client:
        def flush(self):
            flushed.append(True)
    monkeypatch.setattr(langfuse, 'get_client', lambda: Client())
    async def lifecycle():
        async with server.lifespan(server.app):
            assert flushed == []
    asyncio.run(lifecycle())
    assert flushed == [True]


def test_manual_approval_mismatch_stops_before_judging(tmp_path, monkeypatch):
    import monitoring.run as module
    import monitoring.run_judges as judges
    monkeypatch.setattr(module, 'fetch_period', lambda *_: [trace()])
    monkeypatch.setattr(judges, 'load_monitoring_judge', lambda _: {'prompt_hash': 'hash', 'model': 'frozen-model'})
    def forbidden(*args, **kwargs):
        pytest.fail('mismatched approval must not call judge')
    monkeypatch.setattr(judges, 'judge_sample', forbidden)
    config = {'model': 'gpt-4o-mini', 'judge_id': 'reference', 'random_rate': .2,
              'risk_groups': ['policy_lookup'], 'threshold': .15}
    with pytest.raises(ValueError, match='approval count 50 differs from uncached calls 1'):
        module.run(config, {'label': 'manual', 'from': 'start', 'to': 'end'},
                   rolling=True, approved_calls=50, output_dir=tmp_path)
