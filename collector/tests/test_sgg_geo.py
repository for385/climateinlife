from collector.gazetteer import Gazetteer
from collector.sgg_geo import build_geo, kmap, load_geo, point_in

GAZ = Gazetteer()
K = kmap()
G = build_geo(K)


def code(sido, name):
    return next(c for c, r in GAZ.regions.items() if r.sido_short == sido and r.name == name)


def test_neighbors():
    nb = G[code('전북', '고창군')]['nb']
    assert code('전북', '부안군') in nb and code('전남', '영광군') in nb and code('강원', '속초시') not in nb


def test_interior_inside():
    assert [c for c, g in G.items() if not point_in(c, g['ix'], g['iy'], K)] == []


def test_all_regions():
    assert len(G) == 229 and load_geo() == G
