from datetime import datetime

from collector import alerts
from collector.alerts import KST, climate_hazard, merge, to_item


def row(dst, msg, t='2026/12/17 07:00:48', sn='1', rg='강원특별자치도 화천군'):
    return {'SN': sn, 'CRT_DT': t, 'MSG_CN': msg, 'RCPTN_RGN_NM': rg, 'DST_SE_NM': dst, 'EMRG_STEP_NM': '안전안내'}


def test_climate_filter():
    assert climate_hazard('호우', '호우경보 발효') == '호우'
    assert climate_hazard('건조', '건조특보 산불 주의') == '기타'
    assert climate_hazard('기타', '고갯길 적설 및 도로결빙 주의') == '대설'
    assert climate_hazard('교통', '대형화물차 추돌사고 발생으로 정체') is None
    assert climate_hazard('기타', '실종자를 찾습니다') is None
    assert climate_hazard('지진', '지진 발생') is None


def test_to_item_keeps_message_as_is():
    it = to_item(row('기타', '고갯길 적설 및 도로결빙 주의 ▲ 감속운전'))
    assert it == {'sn': '1', 't': '2026-12-17 07:00', 'rg': '강원특별자치도 화천군',
                  'msg': '고갯길 적설 및 도로결빙 주의 ▲ 감속운전', 'hz': '대설', 'step': '안전안내'}
    assert to_item(row('교통', '추돌사고')) is None
    assert to_item({'sn': '2', 'crt_dt': '2026-12-17 06:52:01', 'msg_cn': '한파특보 발효', 'dst_se_nm': '한파'})['t'] == '2026-12-17 06:52'


def test_merge_dedupes_sorts_and_drops_old():
    now = datetime(2026, 12, 17, 8, tzinfo=KST)
    old = [{'sn': '1', 't': '2026-12-17 07:00'}, {'sn': '0', 't': '2026-11-01 07:00'}]
    new = [{'sn': '1', 't': '2026-12-17 07:00'}, {'sn': '2', 't': '2026-12-17 07:30'}]
    assert [x['sn'] for x in merge(old, new, now)] == ['2', '1']


def test_no_key_skips(monkeypatch):
    monkeypatch.delenv('SAFETYDATA_SERVICE_KEY', raising=False)
    assert alerts.main() == 0
