"""시군구 지오메트리 요약(korea-sigungu.js 경로에서): 넓이, 무게중심, 내부 대표점, 이웃.

경보 아이콘을 묶음의 땅 위에 놓고, 맞닿은 시군구끼리 묶는 데 쓴다. 좌표는 지도 viewBox 기준.

    python -m collector.sgg_geo      # collector/sgg_geo.json을 다시 만든다
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAP_JS = HERE.parent / 'docs' / 'climate-map' / 'korea-sigungu.js'
OUT = HERE / 'sgg_geo.json'
NEAR = 0.6        # 이 거리 안의 꼭짓점은 같은 경계로 본다
MIN_SHARED = 3


def kmap() -> dict:
    t = MAP_JS.read_text(encoding='utf-8')
    return json.loads(t[t.index('{'):t.rindex('}') + 1])


def rings(d: str) -> list[list[tuple[float, float]]]:
    out = []
    for part in re.split(r'M', d):
        pts = [tuple(map(float, p.split())) for p in re.split(r'[LZ]', part) if p.strip()]
        if len(pts) >= 3:
            out.append(pts)
    return out


def _area_c(r):
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]):
        k = x0 * y1 - x1 * y0
        a += k
        cx += (x0 + x1) * k
        cy += (y0 + y1) * k
    return a / 2, cx, cy


def _inside(rs, x, y) -> bool:
    n = 0
    for r in rs:
        for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]):
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                n += 1
    return n % 2 == 1


def point_in(code: str, x: float, y: float, k: dict) -> bool:
    r = next(r for r in k['regions'] if r['code'] == code)
    return _inside(rings(r['d']), x, y)


def _interior(rs, cx, cy):
    if _inside(rs, cx, cy):
        return cx, cy
    big = max(rs, key=lambda r: abs(_area_c(r)[0]))
    ys = [p[1] for p in big]
    best = None
    for f in (0.5, 0.4, 0.6, 0.3, 0.7):
        y = min(ys) + (max(ys) - min(ys)) * f
        xs = sorted(x0 + (y - y0) * (x1 - x0) / (y1 - y0)
                    for (x0, y0), (x1, y1) in zip(big, big[1:] + big[:1]) if (y0 > y) != (y1 > y))
        for a, b in zip(xs[::2], xs[1::2]):
            if best is None or b - a > best[0]:
                best = (b - a, (a + b) / 2, y)
    return best[1], best[2]


def build_geo(k: dict) -> dict[str, dict]:
    geo, grid = {}, defaultdict(set)
    for reg in k['regions']:
        rs = rings(reg['d'])
        A = CX = CY = 0.0
        for r in rs:
            a, cx, cy = _area_c(r)
            A += a
            CX += cx
            CY += cy
        cx, cy = CX / (6 * A), CY / (6 * A)
        ix, iy = _interior(rs, cx, cy)
        geo[reg['code']] = {'area': round(abs(A), 1), 'cx': round(cx, 1), 'cy': round(cy, 1),
                            'ix': round(ix, 1), 'iy': round(iy, 1), 'nb': []}
        for r in rs:
            for x, y in r:
                grid[(int(x // NEAR), int(y // NEAR))].add((reg['code'], x, y))
    shared = defaultdict(int)
    for (gx, gy), pts in grid.items():
        for dx in (0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy < 1:
                    others = pts if dy == 0 else ()
                else:
                    others = grid.get((gx + dx, gy + dy), ())
                for c1, x1, y1 in pts:
                    for c2, x2, y2 in others:
                        if c1 < c2 and abs(x1 - x2) <= NEAR and abs(y1 - y2) <= NEAR:
                            shared[(c1, c2)] += 1
    for (a, b), n in shared.items():
        if n >= MIN_SHARED:
            geo[a]['nb'].append(b)
            geo[b]['nb'].append(a)
    for g in geo.values():
        g['nb'].sort()
    return geo


def load_geo() -> dict[str, dict]:
    return json.loads(OUT.read_text(encoding='utf-8'))


if __name__ == '__main__':
    OUT.write_text(json.dumps(build_geo(kmap()), ensure_ascii=False, separators=(',', ':'), sort_keys=True) + '\n', encoding='utf-8')
    print('ok')
