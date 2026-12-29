import json
from types import SimpleNamespace

import pytest

from collector.gazetteer import Gazetteer
from collector.today import build_today, check_item, new_events

GAZ = Gazetteer()


def ev(code, hz, titles, summary='피해가 잇따름', m=12, d=26, new=True):
    return {'code': code, 'm': m, 'd': d, 'hz': hz, 'summary': summary, 'new': new,
            'articles': [{'title': t, 'press': 'x', 'link': 'https://e.x/' + t, 'm': 12, 'd': 27} for t in titles]}


SITE = {'updated': '2026-12-28 06:00', 'final': False, 'events': [
    ev('35570', '대설', ['고창 42.5㎝ 폭설에 차량 고립·교통사고 잇따라']),           # 전북 고창군
    ev('35570', '대설', ['전라·제주 덮친 폭설…고창 46.8㎝, 눈길 추돌·고립 잇따라']),
    ev('36640', '대설', ['전남 대설·강풍에 소방 출동 57건…빙판길 사고로 6명 부상']),  # 전남
    ev('38550', '호우', ['남해·하동서 계류 어선 전복·침수·침몰 사고 잇따라']),        # 경남, 12월 '호우'는 오분류 의심
    ev('11010', '한파', ['옛 기사'], new=False),
]}


def evs_by_id():
    return {e['id']: e for e in new_events(SITE, GAZ)}


def item(head, body, ids, hz='대설'):
    return {'hazard': hz, 'headline': head, 'body': body, 'event_ids': ids}


def test_new_events_only_new():
    es = new_events(SITE, GAZ)
    assert [e['id'] for e in es] == ['e0', 'e1', 'e2', 'e3'] and es[0]['sigungu'] == '고창군'


def test_numbers_must_be_in_cited_titles():
    ok, why = check_item(item('고창 폭설 42.5~46.8㎝…차량 고립', '눈이 크게 쌓이면서 차량 고립과 추돌 사고가 이어졌다.', ['e0', 'e1']), evs_by_id(), GAZ, 12)
    assert ok and not why
    _, why = check_item(item('고창 폭설 50㎝…차량 고립', '눈이 크게 쌓였다.', ['e0', 'e1']), evs_by_id(), GAZ, 12)
    assert '50' in why
    # 숫자는 맞아도 다른 사건(전남)의 숫자를 고창 근거로 쓰면 탈락
    _, why = check_item(item('고창 폭설로 6명 부상', '빙판길 사고가 이어졌다.', ['e0']), evs_by_id(), GAZ, 12)
    assert '6' in why


def test_no_dates_or_region_counts():
    _, why = check_item(item('고창 폭설', '지난 26일부터 눈이 쌓였다.', ['e0']), evs_by_id(), GAZ, 12)
    assert '날짜' in why
    _, why = check_item(item('호남 폭설', '3개 시군에서 피해가 났다.', ['e0', 'e2']), evs_by_id(), GAZ, 12)
    assert '날짜' in why or '개수' in why


def test_regions_must_match_cited_events():
    _, why = check_item(item('담양 폭설 피해', '차량 고립이 이어졌다.', ['e0']), evs_by_id(), GAZ, 12)
    assert '담양' in why
    _, why = check_item(item('경북 폭설 피해', '차량 고립이 이어졌다.', ['e0']), evs_by_id(), GAZ, 12)
    assert '경북' in why
    ok, _ = check_item(item('호남 폭설에 빙판길 사고', '전남에서는 소방 출동 57건이 이어졌고 6명이 다쳤다.', ['e0', 'e2']), evs_by_id(), GAZ, 12)
    assert ok


def test_severe_words_need_support():
    _, why = check_item(item('전남 빙판길 사고로 사망', '6명이 다쳤다.', ['e2']), evs_by_id(), GAZ, 12)
    assert '사망' in why
    ok, _ = check_item(item('전남 빙판길 사고 잇따라', '6명이 다쳤다.', ['e2']), evs_by_id(), GAZ, 12)
    assert ok


def test_copying_title_rejected_and_length():
    _, why = check_item(item('전남 대설·강풍에 소방 출동 57건…빙판길 사고로 6명 부상', '이어졌다.', ['e2']), evs_by_id(), GAZ, 12)
    assert why
    _, why = check_item(item('전남 빙판길', '가' * 200, ['e2']), evs_by_id(), GAZ, 12)
    assert '길이' in why


def test_off_season_hazard_dropped():
    ok, _ = check_item(item('남해군 항포구 계류 어선 전복·침몰', '정박해 있던 어선이 뒤집히거나 가라앉았다.', ['e3'], hz='호우'), evs_by_id(), GAZ, 12)
    assert ok and ok['hz'] is None


class FakeClient:
    def __init__(self, items):
        self.items = items
        self.messages = SimpleNamespace(create=self.create)
        self.calls = 0

    def create(self, **kw):
        self.calls += 1
        return SimpleNamespace(stop_reason='end_turn', content=[SimpleNamespace(type='text', text=json.dumps({'items': self.items}))])


def test_build_today_one_call_and_filters():
    c = FakeClient([item('고창 폭설 42.5~46.8㎝', '차량 고립과 추돌 사고가 이어졌다.', ['e0', 'e1']),
                    item('고창 100㎝ 폭설', '눈이 쌓였다.', ['e0'])])
    t = build_today(SITE, GAZ, client=c)
    assert c.calls == 1 and t['method'] == 'llm' and t['nEvents'] == 4
    assert [i['title'] for i in t['items']] == ['고창 폭설 42.5~46.8㎝']
    assert 'link' not in json.dumps(t) and 'press' not in json.dumps(t)   # 출처는 내지 않는다


def test_build_today_fallback_and_empty():
    t = build_today(SITE, GAZ, client=FakeClient([item('엉터리 99명 사망', '지어낸 말이다.', ['e0'])]))
    assert t['method'] == 'data' and t['items'] and all(i['hz'] != '호우' for i in t['items'])
    assert build_today({**SITE, 'events': [e for e in SITE['events'] if not e['new']]}, GAZ)['items'] == []
    assert build_today({**SITE, 'final': True}, GAZ)['nEvents'] == 0


def test_snow_damage_prefers_snow_tag():
    """눈길·빙판길 사고는 근거에 대설이 있으면 강풍·한파로 골라도 대설 꼬리표를 단다. 근거에 대설이 없으면 그대로."""
    gaz = Gazetteer()
    title = '눈길에 가압장 들이받아 100여가구 단수···경기도내 28건 소방 출동'
    ev = lambda i, hz: {'id': i, 'code': '31240', 'sido': '경기도', 'sigungu': '화성시', 'sidoShort': '경기', 'hz': hz, 'm': 12, 'd': 27,
                        'summary': '눈길 차량 사고로 가압장 파손', 'titles': [title]}
    evs = {'e0': ev('e0', '강풍'), 'e1': ev('e1', '대설')}
    it = {'hazard': '강풍', 'headline': '화성 가압장 파손에 100여 가구 단수', 'body': '눈길 차량 사고로 가압장이 부서져 100여 가구 물이 끊겼다.', 'event_ids': ['e0', 'e1']}
    out, why = check_item(it, evs, gaz, 12)
    assert out and out['hz'] == '대설', why
    only_wind = {'e0': evs['e0']}
    out, why = check_item({**it, 'event_ids': ['e0']}, only_wind, gaz, 12)
    assert out and out['hz'] == '강풍', why
    calm = {**it, 'hazard': '강풍', 'headline': '화성 강풍에 가압장 파손', 'body': '강풍으로 시설이 부서졌다.'}
    out, why = check_item(calm, evs, gaz, 12)
    assert out and out['hz'] == '강풍', why
