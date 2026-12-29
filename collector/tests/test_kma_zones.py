from pathlib import Path

from collector.gazetteer import Gazetteer
from collector.kma_zones import build_table, load_extra, load_table, parse_zone_lines

GAZ = Gazetteer()
ZONES = parse_zone_lines((Path(__file__).parent / 'fixtures_kma_zones.txt').read_text(encoding='utf-8'))
T = build_table(ZONES, GAZ, load_extra())


def code(sido, name):
    return next(c for c, r in GAZ.regions.items() if r.sido_short == sido and r.name == name)


def test_subzone_rolls_up():
    assert T['L1022110'] == [code('강원', '속초시')]          # 속초시평지


def test_split_city():
    assert T['L1083010'] == [code('경남', '하동군')]          # 하동군북부


def test_same_name_resolved_by_province():
    assert T['L1022210'] == [code('강원', '고성군')]          # 강원 고성군평지(경남 고성군 아님)


def test_seoul_region():
    assert code('서울', '송파구') in T['L1100100'] and code('서울', '마포구') not in T['L1100100']


def test_island():
    assert T['L1072100'] == [code('경북', '울릉군')]
    assert T['L1014200'] == [code('인천', '옹진군')]


def test_province_union():
    assert {code('강원', '속초시'), code('강원', '양구군')} <= set(T['L1020000'])


def test_every_leaf_mapped():
    parents = {z['up'] for z in ZONES.values()}
    leaves = [z for z in ZONES if z not in parents and z.startswith('L')]
    assert [z for z in leaves if not T.get(z)] == []


def test_committed_table_matches():
    assert load_table() == T
