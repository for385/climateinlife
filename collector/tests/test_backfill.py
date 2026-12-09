"""소급 수집 흐름 테스트(네이버 API와 LLM은 가짜)."""
import json

import anthropic
from datetime import datetime

from collector import backfill, run
from collector.gazetteer import Gazetteer
from collector.tests.test_classify import FakeClient, llm_payload


def test_queries_cover_all_regions_and_types():
    qs = backfill.build_queries(Gazetteer())
    assert len(qs) == 229 * 12
    assert '문경시 호우' in qs and '부산 중구 산불' in qs and '인천 중구 황사' in qs
    assert '중구 호우' not in qs          # 동명 지자체는 시도를 붙인다


def _item(title, desc, pub, link):
    return {'title': title, 'description': desc, 'pubDate': pub, 'originallink': link, 'link': link}


def test_backfill_run(tmp_path, monkeypatch):
    monkeypatch.setattr(run, 'DATA', tmp_path / 'data')
    monkeypatch.setattr(run, 'STATE', tmp_path / 'state' / 'state.json')
    monkeypatch.setattr(backfill, 'BACKFILL_STATE', tmp_path / 'state' / 'backfill.json')
    monkeypatch.setattr(backfill, 'build_queries', lambda gaz: ['문경시 호우', '문경시 산불'])
    for k in ('NAVER_HUB_CLIENT_ID', 'NAVER_HUB_CLIENT_SECRET', 'ANTHROPIC_API_KEY'):
        monkeypatch.setenv(k, 'x')
    damage = _item('문경 산북면 주택 침수돼 주민 대피', '경북 문경시 산북면에서 폭우로 주택 10채가 침수됐다.',
                   'Sat, 18 Jul 2026 09:00:00 +0900', 'https://example.com/1')
    budget = _item('문경시 침수 예방 국비 확보', '경북 문경시가 호우 대비 정비사업 국비를 확보했다.',
                   'Mon, 20 Jul 2026 09:00:00 +0900', 'https://example.com/2')
    monkeypatch.setattr(run, 'fetch_query', lambda q, since, until, cid, s: [damage, budget] if '호우' in q else [])
    fc = FakeClient(llm_payload(event_date='2026-07-17', regions=[{'sido': '경상북도', 'sigungu': '문경시'}]))
    monkeypatch.setattr(anthropic, 'Anthropic', lambda: fc)

    assert backfill.main(['--minutes', '5']) == 0
    arts = json.loads((tmp_path / 'data' / 'articles.json').read_text(encoding='utf-8'))
    assert len(arts) == 1 and arts[0]['backfill'] and arts[0]['date'] == '2026-07-17'
    assert len(fc.calls) == 1                 # 예산 기사는 규칙에서 걸러져 LLM을 부르지 않음
    st = json.loads((tmp_path / 'state' / 'backfill.json').read_text(encoding='utf-8'))
    assert st['status'] == {'done': True, 'queries_done': 2, 'queries_total': 2}
    site = (tmp_path / 'data' / 'news.js').read_text(encoding='utf-8')
    assert '"backfill":{"done":true' in site

    # 다시 돌려도 아무것도 하지 않는다
    assert backfill.main([]) == 0 and len(fc.calls) == 1


def test_backfill_stops_on_llm_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(run, 'DATA', tmp_path / 'data')
    monkeypatch.setattr(run, 'STATE', tmp_path / 'state' / 'state.json')
    monkeypatch.setattr(backfill, 'BACKFILL_STATE', tmp_path / 'state' / 'backfill.json')
    monkeypatch.setattr(backfill, 'build_queries', lambda gaz: ['문경시 호우'])
    for k in ('NAVER_HUB_CLIENT_ID', 'NAVER_HUB_CLIENT_SECRET', 'ANTHROPIC_API_KEY'):
        monkeypatch.setenv(k, 'x')
    item = _item('문경 산북면 주택 침수돼 주민 대피', '경북 문경시 산북면에서 폭우로 주택 10채가 침수됐다.',
                 'Sat, 18 Jul 2026 09:00:00 +0900', 'https://example.com/1')
    monkeypatch.setattr(run, 'fetch_query', lambda *a: [item])
    monkeypatch.setattr(anthropic, 'Anthropic', lambda: FakeClient(llm_payload(), stop_reason='refusal'))
    assert backfill.main([]) == 3
    st = json.loads((tmp_path / 'state' / 'backfill.json').read_text(encoding='utf-8'))
    assert st['done'] == [] and st['status']['done'] is False


def test_sites_split_by_year(tmp_path, monkeypatch):
    """1월 1일이 되면 새로 세고, 지난해는 12월 31일까지로 확정해 따로 둔다."""
    monkeypatch.setattr(run, 'DATA', tmp_path / 'data')
    monkeypatch.setattr(run, 'STATE', tmp_path / 'state' / 'state.json')
    gaz = Gazetteer()
    art = lambda d: {'id': d, 'title': 't', 'link': 'l', 'press': 'p', 'published': d, 'published_at': d + 'T09:00:00+09:00',
                     'date': d, 'codes': ['37090'], 'sidos': [], 'hazards': ['호우'], 'summary': 's'}
    arts = [art('2026-07-18'), art('2026-12-31'), art('2027-01-01')]
    start = datetime.fromisoformat('2026-12-01T00:00:00+09:00')
    sites = run.build_sites(arts, start, datetime.fromisoformat('2027-01-01T06:00:00+09:00'), gaz)
    assert sorted(sites) == [2026, 2027]
    old, new = sites[2026], sites[2027]
    assert old['final'] and old['through'] == {'m': 12, 'd': 31} and old['start'] == '2026-12-01'
    assert [(e['m'], e['d']) for e in old['events']] == [(7, 18), (12, 31)]
    assert not new['final'] and new['start'] == '2027-01-01' and new['backfill'] is None
    assert [(e['m'], e['d']) for e in new['events']] == [(1, 1)] and new['through'] == {'m': 1, 'd': 1}
    run.write_site(sites)
    d = tmp_path / 'data'
    assert (d / 'years.js').read_text(encoding='utf-8').endswith('window.CLIMATE_YEARS = [2026, 2027];\n')
    assert '"year":2027' in (d / 'news.js').read_text(encoding='utf-8')
    assert '"year":2026' in (d / 'news-2026.js').read_text(encoding='utf-8')
