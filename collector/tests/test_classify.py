"""판정 로직 테스트. 문장은 실제 기사가 아니라 기사 유형을 본떠 새로 쓴 것이다.

    python3 -m pytest collector/tests -q
"""
import json
from types import SimpleNamespace

import pytest

from collector.gazetteer import Gazetteer
from collector.pipeline import classify
from collector.rules import detect_hazards, judge

PUB = 'Tue, 08 Dec 2026 10:00:00 +0900'


@pytest.fixture(scope='module')
def gaz():
    return Gazetteer()


def names(gaz, codes):
    return [gaz.name_of(c) for c in codes]


# ── 시군구 사전 ──
def test_unique_name_and_stem(gaz):
    assert names(gaz, gaz.find('경북 문경 산북면에 비 피해').codes) == ['경상북도 문경시']
    assert names(gaz, gaz.find('문경시 산북면').codes) == ['경상북도 문경시']


def test_same_name_needs_sido(gaz):
    f = gaz.find('중구 일대 도로가 잠겼다')
    assert f.codes == [] and '중구' in f.ambiguous
    assert names(gaz, gaz.find('인천 중구 도로가 잠겼다').codes) == ['인천광역시 중구']
    assert names(gaz, gaz.find('부산 해운대구와 중구').codes) == ['부산광역시 해운대구', '부산광역시 중구']


def test_name_inside_other_name(gaz):
    # '강서구' 안의 '서구'는 따로 잡지 않는다.
    assert names(gaz, gaz.find('서울 강서구 주택 침수').codes) == ['서울특별시 강서구']


def test_common_words_are_not_places(gaz):
    assert gaz.find('내년 예산 편성과 음성 안내').codes == []
    assert names(gaz, gaz.find('충남 예산군 농가').codes) == ['충청남도 예산군']


def test_gwangju(gaz):
    assert gaz.find('광주 서구 침수').codes == ['24020']
    assert names(gaz, gaz.find('경기 광주 곤지암').codes) == ['경기도 광주시']


def test_town_named_like_other_city(gaz):
    # 서귀포시 남원읍은 전북 남원시가 아니다.
    assert gaz.find('서귀포시 남원읍 감귤 농가 우박 피해').codes == ['39020']


def test_incheon_new_names(gaz):
    assert gaz.find('영종구 해안도로').codes == ['23010']


def test_resolve(gaz):
    assert gaz.resolve('경상북도', '문경시') == '37' + gaz.resolve('경북', '문경')[2:]
    assert gaz.resolve('대구광역시', '중구') is not None
    assert gaz.resolve(None, '중구') is None          # 동명 지자체는 시도가 있어야 한다
    assert gaz.resolve('경상남도', '고성군') != gaz.resolve('강원특별자치도', '고성군')


# ── 규칙 ──
def test_metaphor_is_not_hazard():
    assert detect_hazards('신작 영화 흥행 돌풍, 취업 한파 속 채용 늘려') == []


def test_damage_report_is_likely(gaz):
    r = judge('포항서 하천 범람·주택 침수 잇따라…주민 20명 대피',
              '경북 포항시에 밤사이 120㎜ 넘는 폭우가 쏟아져 주택 10채가 침수됐고 주민들이 대피했다.', gaz)
    assert r.verdict == 'likely' and '호우' in r.hazards
    assert names(gaz, r.region_codes) == ['경상북도 포항시']


def test_forecast_is_rejected(gaz):
    r = judge('[날씨] 강원 산지 대설특보…내일까지 최대 30㎝ 폭설 예상',
              '기상청은 시설물 피해가 우려된다며 대비해 달라고 당부했다.', gaz)
    assert r.verdict == 'reject'


def test_budget_is_rejected(gaz):
    r = judge('문경시, 상습 침수지구 정비사업 국비 190억 확보',
              '집중호우 때마다 침수 피해가 우려되는 지구를 정비해 재해를 예방한다.', gaz)
    assert r.verdict == 'reject'


def test_no_region_is_rejected(gaz):
    r = judge('폭우로 7명 사망', '에콰도르 해안 도시에 폭우가 쏟아져 인명 피해가 잇따랐다.', gaz)
    assert r.verdict == 'reject'


def test_headline_nouns_go_to_llm(gaz):
    r = judge('120㎜ 폭우에 영덕 저수지 둑 유실…포항 하천 범람', '#경북_영덕 #저수지', gaz)
    assert r.verdict in ('uncertain', 'likely')


def test_strict_mode_needs_strong_words(gaz):
    t, d = '홍성군 대설 현장 점검', '충남 홍성군수가 대설 대응 상황을 살폈다. 피해 접수는 3건.'
    assert judge(t, d, gaz, strict=True).verdict == 'reject'


# ── LLM 단계(가짜 클라이언트) ──
class FakeClient:
    def __init__(self, payload, stop_reason='end_turn'):
        msg = SimpleNamespace(stop_reason=stop_reason, model='fake-model', stop_details=None,
                              content=[SimpleNamespace(type='text', text=json.dumps(payload, ensure_ascii=False))])
        self.calls = []
        create = lambda **kw: self.calls.append(kw) or msg
        self.messages = SimpleNamespace(create=create)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=create))


ITEM = {'title': '경북 <b>호우</b> 피해…문경·의성 주택 침수', 'pubDate': PUB, 'originallink': 'https://example.com/a',
        'description': '경북 문경시 산북면과 의성군 단촌면에서 주택이 침수되고 도로가 유실됐다. 대구 중구는 비 예보.'}


def llm_payload(**kw):
    base = {'actual_damage': True, 'hazard_types': ['호우'], 'event_date': '2026-12-07',
            'summary': '주택이 물에 잠기고 도로가 끊김', 'evidence': '주택 침수·도로 유실',
            'regions': [{'sido': '경상북도', 'sigungu': '문경시'}, {'sido': '경상북도', 'sigungu': '의성군'}]}
    base.update(kw)
    return base


def test_llm_regions_are_validated(gaz):
    payload = llm_payload(regions=[{'sido': '경상북도', 'sigungu': '문경시'},
                                   {'sido': '경상북도', 'sigungu': '안동시'},      # 글에 없는 곳: 버림
                                   {'sido': '대구광역시', 'sigungu': '중구'}])     # 글에 있음
    j = classify(ITEM, gaz, client=FakeClient(payload))
    assert j.method == 'llm' and j.actual_damage
    assert names(gaz, j.region_codes) == ['경상북도 문경시', '대구광역시 중구']
    assert any('안동시' in r for r in j.reasons)
    assert j.event_date == '2026-12-07' and j.summary


def test_llm_request_shape(gaz):
    fc = FakeClient(llm_payload())
    classify(ITEM, gaz, client=fc)                       # 기본 모델(Haiku): fallbacks 없음
    kw = fc.calls[0]
    assert kw['model'] == 'claude-haiku-5-5'
    assert kw['output_config']['format']['type'] == 'json_schema'
    assert 'fallbacks' not in kw
    classify(ITEM, gaz, client=fc, model='claude-opus-5-5')
    kw = fc.calls[1]
    assert kw['fallbacks'] == 'default' and 'server-side-fallback-2026-07-01' in kw['betas']


def test_llm_says_no_damage(gaz):
    j = classify(ITEM, gaz, client=FakeClient(llm_payload(actual_damage=False, regions=[], summary=None)))
    assert not j.actual_damage and j.region_codes == [] and j.summary is None


def test_llm_region_from_town_name_is_dropped(gaz):
    # '서귀포시 남원읍'을 LLM이 '남원시'로 답해도 전북 남원시로 세지 않는다.
    item = dict(ITEM, title='서귀포 우박 피해', description='제주 서귀포시 남원읍 감귤 농가가 우박 피해를 입었다.')
    j = classify(item, gaz, client=FakeClient(llm_payload(hazard_types=['우박'], regions=[
        {'sido': '전북특별자치도', 'sigungu': '남원시'}, {'sido': '제주특별자치도', 'sigungu': '서귀포시'}])))
    assert names(gaz, j.region_codes) == ['제주특별자치도 서귀포시']


def test_llm_region_from_stopped_stem(gaz):
    # '강화'는 '단속 강화'와 겹쳐 규칙은 못 찾지만, LLM이 강화군이라고 고르면 원문의 '강화'로 인정한다.
    item = dict(ITEM, title='강화에 200㎜ 물폭탄…인천 밤새 비상', description='인천 강화에 밤사이 200㎜ 넘는 비가 내려 도로가 침수됐다.')
    j = classify(item, gaz, client=FakeClient(llm_payload(regions=[{'sido': '인천광역시', 'sigungu': '강화군'}])))
    assert names(gaz, j.region_codes) == ['인천광역시 강화군']
    assert gaz.find('강화도 해안도로 침수').codes == ['23510']


def test_llm_hazard_must_appear_in_text(gaz):
    item = dict(ITEM, title='서귀포 우박에 차량 2대 도랑에 빠져', description='제주 서귀포시 남원읍 감귤 농가와 차량이 우박 피해를 입었다.')
    j = classify(item, gaz, client=FakeClient(llm_payload(hazard_types=['한파', '우박'],
                                                         regions=[{'sido': '제주특별자치도', 'sigungu': '서귀포시'}])))
    assert j.hazard_types == ['우박']


def test_bad_event_date_falls_back_to_published(gaz):
    j = classify(ITEM, gaz, client=FakeClient(llm_payload(event_date='2025-07-01')))
    assert j.event_date == '2026-12-08'


def test_sido_only_report(gaz):
    item = dict(ITEM, title='충남 곳곳 대설 피해…비닐하우스 무너져', description='충남 곳곳에서 비닐하우스가 무너졌다.')
    j = classify(item, gaz, client=FakeClient(llm_payload(hazard_types=['대설'],
                                                         regions=[{'sido': '충청남도', 'sigungu': None}])))
    assert j.actual_damage and j.region_codes == [] and j.province_sidos == ['34']


def test_refusal_falls_back_to_rules(gaz):
    j = classify(ITEM, gaz, client=FakeClient(llm_payload(), stop_reason='refusal'))
    assert j.method == 'rules-fallback'


def test_rules_only_mode(gaz):
    # LLM이 없으면 규칙이 확신한(likely) 기사만 센다.
    sure = dict(ITEM, title='문경 주택 10채 침수돼 주민 대피…피해 속출',
                description='경북 문경시 산북면에서 밤사이 폭우로 주택이 물에 잠겼다.')
    j = classify(sure, gaz, client=None)
    assert j.method == 'rules' and j.actual_damage
    assert names(gaz, j.region_codes) == ['경상북도 문경시']
    unsure = classify(ITEM, gaz, client=None)      # 명사형 제목 + 예보 언급 → uncertain → 세지 않음
    assert unsure.rule_verdict == 'uncertain' and not unsure.actual_damage


# ── 하루 집계 구간(전날 06:00 ~ 당일 06:00 KST) ──
def test_window_end():
    from datetime import datetime
    from collector.run import KST, window_end
    assert window_end(datetime(2026, 12, 9, 6, 7, tzinfo=KST)) == datetime(2026, 12, 9, 6, 0, tzinfo=KST)
    assert window_end(datetime(2026, 12, 9, 5, 59, tzinfo=KST)) == datetime(2026, 12, 8, 6, 0, tzinfo=KST)
    # GitHub 서버(UTC) 시각으로 들어와도 같다: UTC 21:07 = KST 다음날 06:07
    from datetime import timezone
    assert window_end(datetime(2026, 12, 8, 21, 7, tzinfo=timezone.utc)) == datetime(2026, 12, 9, 6, 0, tzinfo=KST)
