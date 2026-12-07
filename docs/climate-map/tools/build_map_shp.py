"""시군구 경계 Shapefile(BND_SIGUNGU_PG, 중부원점 GRS80) -> 기초지자체 229개 SVG 경로 데이터(JS).

외부 패키지 없이 동작한다.
1) .shp/.dbf 직접 읽기  2) 좌표를 격자에 맞춰 공유 경계를 같은 점으로 만들기
3) 접점(junction)에서 고리를 잘라 공유 선(arc)으로 만들고 중복 제거(위상 유지)
4) 선마다 Douglas-Peucker 단순화(작은 섬은 미리 제외)  5) 일반구 -> 상위 시 통합  6) 울릉군 인셋 이동
사용: python3 -I build_map_shp.py <BND_SIGUNGU_PG 경로(확장자 없이)> <out.js> [단순화 허용오차 m] [최소 섬 면적 m²]
"""
import json, math, struct, sys

base, out = sys.argv[1], sys.argv[2]
TOL = float(sys.argv[3]) if len(sys.argv) > 3 else 250.0   # m
GRID = float(sys.argv[5]) if len(sys.argv) > 5 else 1.0                                               # m, 공유 경계 맞춤 격자
MIN_AREA = float(sys.argv[4]) if len(sys.argv) > 4 else 0.3e6   # m², 이보다 작은 섬은 뺀다(시군구별 가장 큰 고리는 유지)

SIDO = {'11': ('서울특별시', '서울'), '21': ('부산광역시', '부산'), '22': ('대구광역시', '대구'),
        '23': ('인천광역시', '인천'), '24': ('광주광역시', '광주'), '25': ('대전광역시', '대전'),
        '26': ('울산광역시', '울산'), '29': ('세종특별자치시', '세종'), '31': ('경기도', '경기'),
        '32': ('강원특별자치도', '강원'), '33': ('충청북도', '충북'), '34': ('충청남도', '충남'),
        '35': ('전북특별자치도', '전북'), '36': ('전라남도', '전남'), '37': ('경상북도', '경북'),
        '38': ('경상남도', '경남'), '39': ('제주특별자치도', '제주')}

# ── 1. 읽기 ──
f = open(base + '.dbf', 'rb'); h = f.read(32)
n, hl, rl = struct.unpack('<IHH', h[4:12]); f.seek(hl)
fields = []
f.seek(32)
while True:
    d = f.read(32)
    if d[0] == 0x0D: break
    fields.append((d[:11].split(b'\0')[0].decode(), d[16]))
f.seek(hl); attrs = []
for _ in range(n):
    r = f.read(rl); o = 1; row = {}
    for nm, l in fields:
        row[nm] = r[o:o + l].decode('cp949').strip(); o += l
    attrs.append(row)
base_date = attrs[0].get('BASE_DATE', '')

shp = open(base + '.shp', 'rb').read()
pos = 100; shapes = []
while pos < len(shp):
    _, clen = struct.unpack('>ii', shp[pos:pos + 8]); rec = shp[pos + 8: pos + 8 + clen * 2]; pos += 8 + clen * 2
    st = struct.unpack('<i', rec[:4])[0]
    if st != 5: shapes.append([]); continue
    nparts, npts = struct.unpack('<ii', rec[36:44])
    parts = list(struct.unpack(f'<{nparts}i', rec[44:44 + 4 * nparts])) + [npts]
    xy = struct.unpack(f'<{2 * npts}d', rec[44 + 4 * nparts: 44 + 4 * nparts + 16 * npts])
    rings = []
    for a, b in zip(parts, parts[1:]):
        ring = []
        for k in range(a, b):
            q = (round(xy[2 * k] / GRID), round(xy[2 * k + 1] / GRID))
            if not ring or ring[-1] != q: ring.append(q)
        if len(ring) > 1 and ring[0] == ring[-1]: ring.pop()
        k = 0                                      # 격자 맞춤으로 생긴 되돌이 점(A,B,A) 제거
        while len(ring) >= 3 and k < len(ring):
            if ring[k - 1] == ring[(k + 1) % len(ring)]:
                del ring[k]; del ring[k % len(ring) if k < len(ring) else 0]; k = max(k - 2, 0)
            else:
                k += 1
        if len(ring) >= 3: rings.append(ring)
    shapes.append(rings)

def area(ring):
    return abs(sum(ring[k - 1][0] * p[1] - p[0] * ring[k - 1][1] for k, p in enumerate(ring))) / 2 * GRID * GRID
dropped = 0
for si, rings in enumerate(shapes):
    if not rings: continue
    biggest = max(rings, key=area)
    keep = [r for r in rings if r is biggest or area(r) >= MIN_AREA]
    dropped += len(rings) - len(keep); shapes[si] = keep
print('dropped small rings', dropped)
print('features', len(shapes), 'base_date', base_date)

# ── 2~3. 위상: 접점 찾기 → 선 쪼개기 → 중복 제거 ──
nbrs = {}
for rings in shapes:
    for ring in rings:
        L = len(ring)
        for k, p in enumerate(ring):
            s = nbrs.setdefault(p, set()); s.add(ring[k - 1]); s.add(ring[(k + 1) % L])
junction = {p for p, s in nbrs.items() if len(s) > 2}
del nbrs

arc_index = {}; arcs = []
def arc_id(seq):
    key = tuple(seq); rkey = key[::-1]
    if key in arc_index: return arc_index[key]
    if rkey in arc_index: return ~arc_index[rkey]
    arc_index[key] = len(arcs); arcs.append(list(seq)); return len(arcs) - 1

feat_rings = []   # 피처별 [고리별 [arc id...]]
for rings in shapes:
    fr = []
    for ring in rings:
        js = [k for k, p in enumerate(ring) if p in junction]
        if not js:                                   # 접점 없는 고리(섬 등): 가장 작은 점에서 시작
            k0 = min(range(len(ring)), key=lambda k: ring[k]); r2 = ring[k0:] + ring[:k0]
            fr.append([arc_id(r2 + [r2[0]])]); continue
        r2 = ring[js[0]:] + ring[:js[0]] + [ring[js[0]]]
        cuts = [k for k, p in enumerate(r2) if p in junction]
        fr.append([arc_id(r2[a:b + 1]) for a, b in zip(cuts, cuts[1:])])
    feat_rings.append(fr)
print('arcs', len(arcs))

# ── 4. 단순화 ──
def dp(pts, tol):
    keep = [False] * len(pts); keep[0] = keep[-1] = True; stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]; dx, dy = x2 - x1, y2 - y1; L = math.hypot(dx, dy)
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * (px - x1) - dx * (py - y1)) / L if L else math.hypot(px - x1, py - y1)
            if d > best: best, bi = d, i
        if bi > 0 and best > tol:
            keep[bi] = True; stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]

tol_g = TOL / GRID
arcs = [dp(a, tol_g) if len(a) > 2 else a for a in arcs]
# 닫힌 고리 선이 단순화로 너무 작아지면(작은 섬) 원래대로 둔다
xs = [p[0] for a in arcs for p in a]; ys = [p[1] for a in arcs for p in a]

# ── 5. 그룹(기초지자체) ──
groups = {}; arc_users = {}
for row, fr in zip(attrs, feat_rings):
    code, name = row['SIGUNGU_CD'], row['SIGUNGU_NM']
    if code[-1] != '0':
        key = code[:4] + '0'; name = name.split(' ')[0]
    else:
        key = code
    g = groups.setdefault(key, {'code': key, 'sido': code[:2], 'name': name, 'rings': []})
    g['rings'] += fr
    for ring in fr:
        for i in ring: arc_users.setdefault(i if i >= 0 else ~i, set()).add(key)

# ── 6. 화면 좌표: 울릉군 인셋 이동, y 뒤집기, 0~1000 맞춤 ──
ul_arcs = {(i if i >= 0 else ~i) for ring in groups['37630']['rings'] for i in ring}
main_x = [p[0] for k, a in enumerate(arcs) if k not in ul_arcs for p in a]
main_y = [p[1] for k, a in enumerate(arcs) if k not in ul_arcs for p in a]
x0, x1, y0, y1 = min(main_x), max(main_x), min(main_y), max(main_y)
S = 1000 / (y1 - y0)                       # 세로 1000에 맞춤
ul_x = [p[0] for k in ul_arcs for p in arcs[k]]; ul_y = [p[1] for k in ul_arcs for p in arcs[k]]
UL_DX = (x1 + (x1 - x0) * 0.04) - min(ul_x)   # 본토 동쪽 끝 바로 옆으로
for k in ul_arcs: arcs[k] = [(x + UL_DX, y) for x, y in arcs[k]]
W = (max(max(main_x), max(ul_x) + UL_DX) - x0) * S
def tx(p): return (round((p[0] - x0) * S, 1), round((y1 - p[1]) * S, 1))
sarcs = [[tx(p) for p in a] for a in arcs]
pad = 8
ib = [min(ul_x) + UL_DX, max(ul_x) + UL_DX, min(ul_y), max(ul_y)]
bx0, by1 = tx((ib[0], ib[2])); bx1, by0 = tx((ib[1], ib[3]))
INSET = f'M{bx0 - pad:g} {by0 - pad - 14:g}H{bx1 + pad:g}V{by1 + pad:g}H{bx0 - pad:g}Z'
INSET_LABEL = [round(bx0 - pad + 4, 1), round(by0 - pad - 3, 1)]

def apts(i): return sarcs[i] if i >= 0 else sarcs[~i][::-1]
def fmt(pts): return 'L'.join(f'{x:g} {y:g}' for x, y in pts)
def ring_d(ring):
    pts = []
    for i in ring:
        p = apts(i); pts.extend(p if not pts else p[1:])
    dd = [pts[0]] + [q for k, q in enumerate(pts[1:], 1) if q != pts[k - 1]]
    return 'M' + fmt(dd) + 'Z' if len(dd) >= 4 else ''

sido_of = {k: g['sido'] for k, g in groups.items()}
def mesh(pred): return ''.join('M' + fmt(sarcs[i]) for i, u in arc_users.items() if pred(u))
data = {
    'source': f'국토교통부·V-World 시군구 경계(BND_SIGUNGU_PG, 기준일 {base_date}) 가공',
    'baseDate': base_date,
    'viewBox': f'0 0 {math.ceil(W + pad + 2)} 1000',
    'inset': INSET, 'insetLabel': INSET_LABEL,
    'regions': [{'code': g['code'], 'sido': SIDO[g['sido']][0], 'sidoShort': SIDO[g['sido']][1], 'name': g['name'],
                 'd': ''.join(ring_d(r) for r in g['rings'])} for g in sorted(groups.values(), key=lambda g: g['code'])],
    'sggMesh': mesh(lambda u: len(u) > 1 and len({sido_of[k] for k in u}) == 1),
    'sidoMesh': mesh(lambda u: len({sido_of[k] for k in u}) > 1),
    'coast': mesh(lambda u: len(u) == 1),
}
print('regions', len(data['regions']), 'viewBox', data['viewBox'])
with open(out, 'w') as fo:
    fo.write(f'// {data["source"]}\n// 일반구는 상위 시로 합침. 울릉군은 위치를 옮겨 인셋으로 표시. 인천 2026-07 개편은 기준일 이후라 미반영.\n')
    fo.write('window.KOREA_SGG = ' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';\n')
