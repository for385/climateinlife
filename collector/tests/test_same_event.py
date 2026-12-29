import json
from datetime import datetime
from types import SimpleNamespace

from collector import same_event
from collector.gazetteer import Gazetteer
from collector.run import KST, build_site_data

GAZ = Gazetteer()


def art(i, d, code='38550', hz='호우', pub=None, title=None):
    pub = pub or d
    return {'id': f'a{i}', 'title': title or f'기사{i}', 'link': f'https://e.x/{i}', 'press': 'x',
            'published': pub, 'published_at': pub + 'T09:00:00+09:00', 'date': d,
            'codes': [code], 'sidos': ['48'], 'hazards': [hz], 'summary': f'요약{i}'}


ARTS = [art(1, '2026-12-26'), art(2, '2026-12-27'), art(3, '2026-12-28'), art(4, '2026-12-31'),
        art(5, '2026-12-27', hz='대설')]


def test_candidate_pairs_gap_and_hazard():
    ps = same_event.candidate_pairs(ARTS)
    assert sorted((p['a'], p['b']) for p in ps) == [('2026-12-26', '2026-12-27'), ('2026-12-26', '2026-12-28'),
                                                   ('2026-12-27', '2026-12-28')]


def test_key_ignores_region():
    a, b = art(1, '2026-12-26', code='38550'), art(2, '2026-12-27', code='38550')
    a['codes'] = b['codes'] = ['38550', '38560']
    ps = same_event.candidate_pairs([a, b])
    assert len(ps) == 2 and ps[0]['key'] == ps[1]['key']


def _site(cache):
    return build_site_data(ARTS, datetime(2026, 12, 1, tzinfo=KST), datetime(2026, 12, 31, 6, tzinfo=KST), GAZ,
                           2026, cache)


def test_merge_into_earliest_day():
    ps = {(p['a'], p['b']): p['key'] for p in same_event.candidate_pairs(ARTS)}
    cache = {ps[('2026-12-26', '2026-12-27')]: {'same': True},
             ps[('2026-12-27', '2026-12-28')]: {'same': True},
             ps[('2026-12-26', '2026-12-28')]: {'same': False}}
    evs = [e for e in _site(cache)['events'] if e['hz'] == '호우']
    assert [(e['d'], len(e['articles'])) for e in evs] == [(26, 3), (31, 1)]
    assert evs[0]['summary'] == '요약1'


def test_no_cache_keeps_days():
    evs = [e for e in _site({})['events'] if e['hz'] == '호우']
    assert [e['d'] for e in evs] == [26, 27, 28, 31]


def test_judge_only_new_pairs_and_store():
    calls = []

    class Msgs:
        def create(self, **kw):
            calls.append(kw)
            assert kw['output_config']['format']['type'] == 'json_schema'
            return SimpleNamespace(stop_reason='end_turn', model='m',
                                   usage=SimpleNamespace(input_tokens=10, output_tokens=5),
                                   content=[SimpleNamespace(type='text', text=json.dumps({'same': True, 'reason': '같은 전복'}))])

    client = SimpleNamespace(messages=Msgs())
    cache = {}
    assert same_event.judge_new_pairs(ARTS, cache, client, GAZ, 100) == 3
    assert len(cache) == 3 and all(v['same'] for v in cache.values())
    assert '경남 남해군' in calls[0]['messages'][0]['content']
    assert same_event.judge_new_pairs(ARTS, cache, client, GAZ, 100) == 0   # 다시 묻지 않음


def test_failed_call_not_cached():
    class Msgs:
        def create(self, **kw):
            return SimpleNamespace(stop_reason='refusal', content=[])

    cache = {}
    same_event.judge_new_pairs(ARTS, cache, SimpleNamespace(messages=Msgs()), GAZ, 100)
    assert cache == {}
