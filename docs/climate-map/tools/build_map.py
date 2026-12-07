"""KOSTAT 2018 시군구 TopoJSON -> 기초지자체(229) SVG 경로 데이터(JS).

일반구는 상위 시로 합치고, 2018 이후 변경(군위군 대구 편입, 인천 남구->미추홀구,
강원·전북 특별자치도 명칭)을 반영한다. 인천 2026-07 개편은 경계 자료가 없어 미반영.
울릉군은 왼쪽으로 148 옮겨 인셋 상자에 넣는다.
사용: python3 -I build_map.py <in.json> <out.js>
"""
import json, math, sys

src, out = sys.argv[1], sys.argv[2]
t = json.load(open(src))
geoms = t['objects']['skorea_municipalities_2018_geo']['geometries']
sx, sy = t['transform']['scale']; tx, ty = t['transform']['translate']

SIDO = {'11': '서울특별시', '21': '부산광역시', '22': '대구광역시', '23': '인천광역시', '24': '광주광역시',
        '25': '대전광역시', '26': '울산광역시', '29': '세종특별자치시', '31': '경기도', '32': '강원특별자치도',
        '33': '충청북도', '34': '충청남도', '35': '전북특별자치도', '36': '전라남도', '37': '경상북도',
        '38': '경상남도', '39': '제주특별자치도'}
SIDO_SHORT = {'11': '서울', '21': '부산', '22': '대구', '23': '인천', '24': '광주', '25': '대전', '26': '울산',
              '29': '세종', '31': '경기', '32': '강원', '33': '충북', '34': '충남', '35': '전북', '36': '전남',
              '37': '경북', '38': '경남', '39': '제주'}

# 경위도 -> 화면 좌표(등장방형 + cos 위도 보정). 폭 약 1000.
LAT0 = 36.0; K = 1000 / ((131.9 - 124.6) * math.cos(math.radians(LAT0)))
def proj(lon, lat):
    return ((lon - 124.6) * math.cos(math.radians(LAT0)) * K, (38.65 - lat) * K)

def dp(pts, tol):
    if len(pts) < 3: return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1; L = math.hypot(dx, dy)
    best, bi = -1, 0
    for i in range(1, len(pts) - 1):
        px, py = pts[i]
        dist = abs(dy * (px - x1) - dx * (py - y1)) / L if L else math.hypot(px - x1, py - y1)
        if dist > best: best, bi = dist, i
    if best <= tol: return [pts[0], pts[-1]]
    return dp(pts[:bi + 1], tol)[:-1] + dp(pts[bi:], tol)

TOL = float(sys.argv[3]) if len(sys.argv) > 3 else 0.8
arcs = []
for a in t['arcs']:
    x = y = 0; pts = []
    for dx, dy in a:
        x += dx; y += dy
        px, py = proj(x * sx + tx, y * sy + ty)
        pts.append((px, py))
    arcs.append([(round(x), round(y)) for x, y in dp(pts, TOL)])

# 울릉군(울릉도·독도)은 동쪽으로 멀어 지도 폭을 넓힌다 -> 왼쪽으로 옮기고 인셋 상자로 표시
UL_DX = -148
ul = next(g for g in geoms if g['properties']['code'] == '37430')
ul_ids = {(i if i >= 0 else ~i) for poly in (ul['arcs'] if ul['type'] == 'MultiPolygon' else [ul['arcs']]) for r in poly for i in r}
for i in ul_ids:
    arcs[i] = [(x + UL_DX, y) for x, y in arcs[i]]
INSET = 'M690 176H858V249H690Z'

def arc_pts(i):
    return arcs[i] if i >= 0 else arcs[~i][::-1]

def ring_path(ring):
    pts = []
    for i in ring:
        p = arc_pts(i)
        pts.extend(p if not pts else p[1:])
    dedup = [pts[0]] + [q for k, q in enumerate(pts[1:], 1) if q != pts[k - 1]]
    if len(dedup) < 4:
        return ''
    return 'M' + 'L'.join(f'{x:g} {y:g}' for x, y in dedup) + 'Z'

def polys(g):
    return g['arcs'] if g['type'] == 'MultiPolygon' else [g['arcs']]

groups = {}      # key -> dict
arc_users = {}   # arc index -> set(group key)
for g in geoms:
    code, name = g['properties']['code'], g['properties']['name']
    sido = code[:2]
    if code[-1] != '0':                      # 일반구 -> 상위 시
        key = code[:4] + '0'; name = name.split('시')[0] + '시'
    else:
        key = code
    if code == '37310':                      # 군위군: 2023-07 대구 편입
        sido = '22'; key = '22320'   # 달성군(22310)과 겹치지 않게
    if code == '23030':
        name = '미추홀구'                     # 2018-07 명칭 변경
    grp = groups.setdefault(key, {'code': key, 'sido': sido, 'name': name, 'd': []})
    for poly in polys(g):
        grp['d'].append(''.join(ring_path(r) for r in poly))
        for ring in poly:
            for i in ring:
                arc_users.setdefault(i if i >= 0 else ~i, set()).add(key)

def mesh(pred):
    return ''.join('M' + 'L'.join(f'{x:g} {y:g}' for x, y in arcs[i])
                   for i, users in arc_users.items() if pred(users))

sido_of = {k: v['sido'] for k, v in groups.items()}
data = {
    'source': 'KOSTAT(통계청 SGIS) 2018 시군구 경계, southkorea/southkorea-maps 가공본 · 공공누리 제1유형',
    'viewBox': '0 0 865 945', 'inset': INSET,
    'regions': [{'code': v['code'], 'sido': SIDO[v['sido']], 'sidoShort': SIDO_SHORT[v['sido']],
                 'name': v['name'], 'd': ''.join(v['d'])} for v in sorted(groups.values(), key=lambda v: v['code'])],
    'sggMesh': mesh(lambda u: len(u) > 1 and len({sido_of[k] for k in u}) == 1),
    'sidoMesh': mesh(lambda u: len({sido_of[k] for k in u}) > 1),
    'coast': mesh(lambda u: len(u) == 1),
}
ys = [float(p[1]) for a in arcs for p in a]
print('regions', len(data['regions']), 'ymax', max(ys), 'xmax', max(p[0] for a in arcs for p in a))
with open(out, 'w') as f:
    f.write('// ' + data['source'] + '\n// 일반구는 상위 시로 합침. 군위군 대구 편입·미추홀구·특별자치도 명칭 반영. 인천 2026-07 개편(제물포·영종·검단구)은 미반영. 울릉군은 위치를 옮겨 인셋으로 표시.\n')
    f.write('window.KOREA_SGG = ' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';\n')
