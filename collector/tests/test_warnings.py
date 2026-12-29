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
