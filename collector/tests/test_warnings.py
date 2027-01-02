from datetime import datetime, timedelta, timezone

from collector.warnings import active_warnings, parse_rows, replay

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=KST)
SAMPLE = """#START7777
#      TM_FC,        TM_EF,        TM_IN, STN,   REG_ID, WRN, LVL, CMD, GRD, CNT,   RPT, =
202612261500, 202612261500, 202612261428, 159, L1083010,   W,   2,   3,  00,    ,      , =
202612261541, 202612262358, 202612261540, 156, L1181820,   S,   1,   1,  00,    ,      , =
#7777END
"""


def r(wrn, lvl, cmd, fc='202612281000', ef=None, reg='L1'):
    return {'fc': datetime.strptime(fc, '%Y%m%d%H%M').replace(tzinfo=KST),
            'ef': datetime.strptime(ef or fc, '%Y%m%d%H%M').replace(tzinfo=KST),
            'reg': reg, 'wrn': wrn, 'lvl': lvl, 'cmd': cmd}


def test_parse_rows():
    rows = parse_rows(SAMPLE)
    assert len(rows) == 2 and rows[0]['reg'] == 'L1083010' and rows[0]['cmd'] == 3 and rows[1]['lvl'] == 1
    assert rows[1]['ef'] == datetime(2026, 12, 26, 23, 58, tzinfo=KST)


def test_issue_then_clear():
    s = replay({}, [r('W', 3, 1, '202612280900'), r('W', 3, 3, '202612281500')], NOW)
    assert active_warnings(s) == []


def test_issue_stays():
    assert active_warnings(replay({}, [r('C', 3, 1)], NOW)) == [('L1', 'C', 3)]


def test_escalation_order_independent():
    for rows in ([r('S', 2, 6), r('S', 3, 6)], [r('S', 3, 6), r('S', 2, 6)]):
        assert active_warnings(replay({'L1|S': [2]}, rows, NOW)) == [('L1', 'S', 3)]


def test_downgrade_turns_off():
    for rows in ([r('S', 3, 6), r('S', 2, 6)], [r('S', 2, 6), r('S', 3, 6)]):
        assert active_warnings(replay({'L1|S': [3]}, rows, NOW)) == [('L1', 'S', 2)]   # 경보는 꺼지고 주의보로


def test_future_effective_ignored():
    assert active_warnings(replay({}, [r('C', 3, 1, ef='202612300600')], NOW)) == []


def test_sea_fog_preliminary_dropped():
    assert active_warnings({'S1324020|V': [3], 'L3|W': [1], 'L2|F': [3]}) == []


def test_watch_included():
    assert active_warnings({'L1|W': [2], 'L2|C': [3]}) == [('L1', 'W', 2), ('L2', 'C', 3)]


def test_heat_major():
    assert active_warnings({'L1|H': [4]}) == [('L1', 'H', 4)]


# ── 화면 데이터 ──
from collector.gazetteer import Gazetteer
from collector.kma_zones import load_table
from collector.sgg_geo import kmap, load_geo, point_in
from collector.warnings import site_data

GAZ = Gazetteer()
TABLE, GEO, K = load_table(), load_geo(), kmap()
ASOF = datetime(2026, 12, 29, 9, 0, tzinfo=KST)


def code(sido, name):
    return next(c for c, r in GAZ.regions.items() if r.sido_short == sido and r.name == name)


def zone(sido, name):     # 그 시군구 하나만 가리키는 가장 짧은 구역 코드(상위 시·군 구역)
    c = code(sido, name)
    return min((z for z, v in TABLE.items() if v == [c]), key=lambda z: (z[-2:] != '00', z))


def sd(active):
    return site_data(active, TABLE, GEO, GAZ, ASOF)


def test_group_connected():
    d = sd([(zone('전북', '고창군'), 'S', 3), (zone('전북', '부안군'), 'S', 3)])
    assert len(d['groups']) == 1 and set(d['groups'][0]['codes']) == {code('전북', '고창군'), code('전북', '부안군')}
    assert d['groups'][0]['hz'] == '대설' and d['asof'] == '2026-12-29 09:00'


def test_separate_groups():
    d = sd([(zone('전북', '고창군'), 'S', 3), (zone('강원', '평창군'), 'C', 3), (zone('강원', '정선군'), 'S', 3)])
    assert sorted(g['hz'] for g in d['groups']) == ['대설', '대설', '한파']


def test_icon_on_land():
    d = sd([(zone('경북', n), 'W', 3) for n in ['울진군', '영덕군', '포항시', '경주시']])
    assert all(any(point_in(c, g['x'], g['y'], K) for c in g['codes']) for g in d['groups'])


def test_partial_flag():
    d = sd([('L1083010', 'W', 3)])                       # 하동군북부만
    assert d['byCode'][code('경남', '하동군')] == [{'hz': '강풍', 'lvl': 3, 'partial': True}]
    d = sd([('L1083010', 'W', 3), ('L1083020', 'W', 3)])
    assert d['byCode'][code('경남', '하동군')] == [{'hz': '강풍', 'lvl': 3, 'partial': False}]


def test_hazard_names():
    d = sd([(zone('전북', '고창군'), 'D', 3), (zone('전북', '고창군'), 'Y', 3), (zone('강원', '평창군'), 'O', 3)])
    assert sorted(g['hz'] for g in d['groups']) == ['기타', '해일']
    assert d['byCode'][code('전북', '고창군')] == [{'hz': '기타', 'lvl': 3, 'partial': False}]


def test_unknown_zone_skipped(caplog):
    assert sd([('L9999999', 'W', 3)])['groups'] == [] and 'L9999999' in caplog.text


def test_names_biggest_first():
    d = sd([(zone('전북', '고창군'), 'S', 3), (zone('전북', '부안군'), 'S', 3), (zone('전북', '정읍시'), 'S', 3)])
    assert len(d['groups'][0]['names']) == 3 and set(d['groups'][0]['names']) == {'고창군', '부안군', '정읍시'}


# ── 실행 ──
import json
import urllib.error
from urllib.parse import parse_qs, urlparse

import pytest

import collector.warnings as W

API_OK = ("#START7777\n# h\n"
          "202612290600, 202612290600, 202612290550, 146, " + zone('전북', '고창군') + ",   S,   3,   1,  00,    ,      , =\n"
          "#7777END\n").encode('euc-kr')


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(W, 'STATE', tmp_path / 'state.json')
    monkeypatch.setattr(W, 'DATA_JS', tmp_path / 'warnings.js')
    monkeypatch.setenv('KMA_API_KEY', 'SECRETKEY123')
    return tmp_path


def test_first_run_window_30d(files):
    urls = []
    assert W.main([], fetch=lambda u: urls.append(u) or API_OK) == 0
    q = parse_qs(urlparse(urls[0]).query)
    t1 = datetime.strptime(q['tmfc1'][0], '%Y%m%d%H%M').replace(tzinfo=KST)
    assert timedelta(days=29, hours=23) < datetime.now(KST) - t1 < timedelta(days=30, hours=1)


def test_writes_js_and_state(files):
    assert W.main([], fetch=lambda u: API_OK) == 0
    js = (files / 'warnings.js').read_text(encoding='utf-8')
    assert 'window.CLIMATE_WARNINGS = ' in js
    data = json.loads(js[js.index('=') + 1:].strip().rstrip(';'))
    assert data['groups'][0]['hz'] == '대설'
    st = json.loads((files / 'state.json').read_text())
    assert st['state'] and st['last']
    urls = []
    W.main([], fetch=lambda u: urls.append(u) or API_OK)        # 두 번째: 지난 실행 −1일부터
    t1 = datetime.strptime(parse_qs(urlparse(urls[0]).query)['tmfc1'][0], '%Y%m%d%H%M').replace(tzinfo=KST)
    assert timedelta(hours=23) < datetime.now(KST) - t1 < timedelta(days=1, minutes=5)


def test_api_error_keeps_files(files):
    (files / 'warnings.js').write_text('OLD')

    def boom(u):
        raise urllib.error.HTTPError('https://x', 403, 'Forbidden', {}, None)
    assert W.main([], fetch=boom) == 1
    assert (files / 'warnings.js').read_text() == 'OLD' and not (files / 'state.json').exists()
    assert W.main([], fetch=lambda u: b'{"result":{"status":403}}') == 1


def test_key_not_in_logs(files, caplog):
    def boom(u):
        raise urllib.error.HTTPError(u, 401, 'bad', {}, None)
    W.main([], fetch=boom)
    assert 'SECRETKEY123' not in caplog.text


def test_no_key(files, monkeypatch):
    monkeypatch.delenv('KMA_API_KEY')
    assert W.main([], fetch=lambda u: API_OK) == 2


# ── 겹치는 창 재처리 ──
def test_replay_twice_keeps_escalation():
    rows = [r('S', 2, 1, '202612280600'), r('S', 2, 6, '202612281000'), r('S', 3, 6, '202612281000')]
    marks = {}
    s = replay({}, rows, NOW, marks)
    s = replay(s, rows, NOW, marks)             # 다음 실행이 같은 줄을 다시 받음
    assert active_warnings(s) == [('L1', 'S', 3)]


def test_advance_notice_applied_later():
    rows = [r('C', 3, 1, '202612291000', ef='202612291500')]
    marks = {}
    s = replay({}, rows, NOW, marks)            # 12:00: 아직 발효 전
    assert active_warnings(s) == []
    s = replay(s, rows, NOW + timedelta(hours=4), marks)   # 16:00: 같은 줄을 다시 받아 적용
    assert active_warnings(s) == [('L1', 'C', 3)]


def test_older_pending_not_applied_after_newer():
    issue = r('C', 3, 1, '202612291000', ef='202612291500')
    clear = r('C', 3, 3, '202612291100')        # 발효 전에 취소
    marks = {}
    s = replay({}, [issue, clear], NOW, marks)
    s = replay(s, [issue, clear], NOW + timedelta(hours=4), marks)
    assert active_warnings(s) == []


# ── 실제 응답(2026-12) 모양: 변경(6)은 한 줄로 '이 단계로 바뀜' ──
def test_real_downgrade_then_clear():
    rows = [r('C', 3, 1, '202612251100', reg='L1011100'), r('C', 2, 6, '202612261100', reg='L1011100'),
            r('C', 2, 3, '202612271000', reg='L1011100')]
    assert active_warnings(replay({}, rows, NOW)) == []


def test_real_escalate_single_row():
    rows = [r('S', 1, 1, '202612080830'), r('S', 2, 1, '202612090400'), r('S', 3, 6, '202612092000')]
    assert active_warnings(replay({}, rows, NOW)) == [('L1', 'S', 3)]
    rows += [r('S', 2, 6, '202612101500'), r('S', 2, 3, '202612101600')]
    assert active_warnings(replay({}, rows, NOW)) == []


def test_first_run_split_into_chunks(files):
    urls = []
    assert W.main([], fetch=lambda u: urls.append(u) or API_OK) == 0
    spans = [tuple(datetime.strptime(parse_qs(urlparse(u).query)[k][0], '%Y%m%d%H%M') for k in ('tmfc1', 'tmfc2')) for u in urls]
    assert len(spans) == 10                                    # 30일을 3일씩
    assert all(b - a <= timedelta(days=3) for a, b in spans)
    assert all(spans[i][1] == spans[i + 1][0] for i in range(len(spans) - 1))   # 빈틈 없이 이어짐


def test_chunk_error_keeps_files(files):
    n = []

    def half(u):
        n.append(u)
        if len(n) == 4:
            raise urllib.error.HTTPError('https://x', 500, 'err', {}, None)
        return API_OK
    assert W.main([], fetch=half) == 1
    assert not (files / 'state.json').exists() and not (files / 'warnings.js').exists()


def test_duplicate_rows_at_chunk_boundary(files):
    z = zone('전북', '고창군')
    body = ("#START7777\n"
            f"202612280600, 202612280600, 202612280550, 146, {z},   S,   3,   1,  00,    ,      , =\n"
            f"202612281000, 202612281000, 202612280950, 146, {z},   S,   2,   6,  00,    ,      , =\n"
            "#7777END\n").encode('euc-kr')
    assert W.main([], fetch=lambda u: body) == 0               # 10번 모두 같은 줄(경계 중복의 극단)
    js = (files / 'warnings.js').read_text(encoding='utf-8')
    assert '"lvl":3' not in js and '"lvl":2' in js            # 경보→주의보 변경 한 줄이 두 번 와도 경보는 꺼지고 주의보만


# ── 주의보도 표시(2026-12-29 결정) ──
def test_groups_carry_level():
    d = sd([(zone('전북', '고창군'), 'S', 2), (zone('강원', '평창군'), 'C', 3)])
    assert sorted((g['hz'], g['lvl']) for g in d['groups']) == [('대설', 2), ('한파', 3)]
    assert d['byCode'][code('전북', '고창군')] == [{'hz': '대설', 'lvl': 2, 'partial': False}]


def test_warning_beats_watch_same_place():
    d = sd([(zone('전북', '고창군'), 'S', 2), (zone('전북', '고창군'), 'S', 3)])
    assert [(g['hz'], g['lvl']) for g in d['groups']] == [('대설', 3)]


def test_watch_and_warning_neighbors_separate_groups():
    d = sd([(zone('전북', '고창군'), 'S', 3), (zone('전북', '부안군'), 'S', 2)])
    assert sorted((g['lvl'], g['codes'][0]) for g in d['groups']) == [(2, code('전북', '부안군')), (3, code('전북', '고창군'))]


def test_partial_warning_rest_watch():
    d = sd([('L1083010', 'W', 3), ('L1083020', 'W', 2)])    # 하동 북부 경보, 남부 주의보
    assert d['byCode'][code('경남', '하동군')] == [{'hz': '강풍', 'lvl': 3, 'partial': True}]


def test_heat_major_is_warning_level():
    d = sd([(zone('전북', '고창군'), 'H', 4)])
    assert d['groups'][0]['lvl'] == 4


def test_ulleung_whole_island_not_partial():
    d = sd([('L1072100', 'W', 2)])      # 울릉도.독도 구역 하나뿐(상위 L1600000은 같은 섬의 시도급 구역)
    assert d['byCode'][code('경북', '울릉군')] == [{'hz': '강풍', 'lvl': 2, 'partial': False}]


def test_ongjin_parent_zone_not_counted():
    d = sd([('L1013600', 'W', 2), ('L1014200', 'W', 2), ('L1014300', 'W', 2)])   # 옹진 세부 구역 셋 다
    assert d['byCode'][code('인천', '옹진군')] == [{'hz': '강풍', 'lvl': 2, 'partial': False}]


def test_fetch_retries_five_times_with_minute_wait(monkeypatch):
    calls, waits = [], []

    def slow(url, timeout):
        calls.append(timeout)
        if len(calls) < 5:
            raise TimeoutError('timed out')
        class R:
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def read(self): return b'ok'
        return R()
    monkeypatch.setattr(W.urllib.request, 'urlopen', slow)
    monkeypatch.setattr(W.time, 'sleep', waits.append)
    assert W._fetch('https://x') == b'ok'
    assert len(calls) == 5 and waits == [60, 60, 60, 60]


def test_fetch_gives_up_after_five(monkeypatch):
    n = []
    monkeypatch.setattr(W.urllib.request, 'urlopen', lambda url, timeout: n.append(1) or (_ for _ in ()).throw(TimeoutError()))
    monkeypatch.setattr(W.time, 'sleep', lambda s: None)
    with pytest.raises(TimeoutError):
        W._fetch('https://x')
    assert len(n) == 5


def test_fetch_retries_server_error(monkeypatch):
    """기상청이 504를 내면 1분 쉬고 다시 받는다. 4xx는 바로 실패."""
    import urllib.error
    from collector import warnings as W
    calls = []

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'ok'

    def fake(url, timeout=60):
        calls.append(url)
        if len(calls) < 3:
            raise urllib.error.HTTPError(url, 504, 'Gateway Timeout', {}, None)
        return R()
    monkeypatch.setattr(W.urllib.request, 'urlopen', fake)
    monkeypatch.setattr(W.time, 'sleep', lambda s: None)
    assert W._fetch('https://x') == b'ok' and len(calls) == 3

    calls.clear()
    def bad(url, timeout=60):
        calls.append(url)
        raise urllib.error.HTTPError(url, 403, 'Forbidden', {}, None)
    monkeypatch.setattr(W.urllib.request, 'urlopen', bad)
    try:
        W._fetch('https://x'); assert False
    except urllib.error.HTTPError as e:
        assert e.code == 403 and len(calls) == 1
