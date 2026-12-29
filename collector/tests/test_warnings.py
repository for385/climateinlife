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
        assert active_warnings(replay({'L1|S': [3]}, rows, NOW)) == []


def test_future_effective_ignored():
    assert active_warnings(replay({}, [r('C', 3, 1, ef='202612300600')], NOW)) == []


def test_sea_watch_fog_dropped():
    assert active_warnings({'S1324020|V': [3], 'L1|W': [2], 'L2|F': [3]}) == []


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
    assert d['byCode'][code('경남', '하동군')] == [{'hz': '강풍', 'partial': True}]
    d = sd([('L1083010', 'W', 3), ('L1083020', 'W', 3)])
    assert d['byCode'][code('경남', '하동군')] == [{'hz': '강풍', 'partial': False}]


def test_hazard_names():
    d = sd([(zone('전북', '고창군'), 'D', 3), (zone('전북', '고창군'), 'Y', 3), (zone('강원', '평창군'), 'O', 3)])
    assert sorted(g['hz'] for g in d['groups']) == ['기타', '해일']
    assert d['byCode'][code('전북', '고창군')] == [{'hz': '기타', 'partial': False}]


def test_unknown_zone_skipped(caplog):
    assert sd([('L9999999', 'W', 3)])['groups'] == [] and 'L9999999' in caplog.text


def test_names_biggest_first():
    d = sd([(zone('전북', '고창군'), 'S', 3), (zone('전북', '부안군'), 'S', 3), (zone('전북', '정읍시'), 'S', 3)])
    assert len(d['groups'][0]['names']) == 3 and set(d['groups'][0]['names']) == {'고창군', '부안군', '정읍시'}
