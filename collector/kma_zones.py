"""기상청 특보구역 → 지도 시군구 코드 표.

특보는 '속초시평지', '하동군북부'처럼 시·군을 더 나눈 구역이나 '서울동남권' 같은 권역으로 나온다.
규칙(순서대로): ① 보조표(kma_zone_extra.json) ② 같은 시도 안 같은 이름의 시군구 ③ 상위 구역을 물려받음.
자식이 있는 구역(시도·권역)은 자식들의 합집합이다.

    python -m collector.kma_zones <특보구역 조회 응답 파일>   # kma_zones.json을 다시 만든다
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .gazetteer import Gazetteer

HERE = Path(__file__).resolve().parent
TABLE = HERE / 'kma_zones.json'
EXTRA = HERE / 'kma_zone_extra.json'


def parse_zone_lines(text: str) -> dict[str, dict]:
    """특보구역 조회 응답(또는 'ID UP 약어 이름' 줄 픽스처) → {id: {'up', 'name'}}."""
    out = {}
    for line in text.splitlines():
        t = line.split()
        if not t or line.startswith('#'):
            continue
        real = len(t) >= 7 and t[1].isdigit()   # 실제 응답: ID TM_ST TM_ED REG_SP REG_UP REG_KO REG_NAME
        up, rest = (t[4], t[5:]) if real else (t[1], t[2:])
        # 약어(REG_KO)와 이름(REG_NAME)에 공백·괄호가 들어가기도 한다('제주시(산지 제외)').
        # 낱말마다 괄호 앞부분을 이름 후보로 두고, 맞출 때 뒤(정식 이름)부터 본다.
        names = [w.split('(')[0] for w in rest if w.split('(')[0]]
        out[t[0]] = {'up': up, 'name': names[-1] if names else '', 'names': names}
    return out


def load_extra() -> dict:
    return json.loads(EXTRA.read_text(encoding='utf-8'))


def load_table() -> dict[str, list[str]]:
    return json.loads(TABLE.read_text(encoding='utf-8'))


def build_table(zones: dict[str, dict], gaz: Gazetteer, extra: dict) -> dict[str, list[str]]:
    sido_of = extra['_sido']
    fixed = extra['zones']
    kids: dict[str, list[str]] = {}
    for z, v in zones.items():
        kids.setdefault(v['up'], []).append(z)

    def sidos(z):
        while z in zones:
            if z in sido_of:
                return sido_of[z]
            z = zones[z]['up']
        return []

    def by_name(z):
        for name in reversed(zones[z].get('names') or [zones[z]['name']]):
            hits = [c for c, r in gaz.regions.items() if r.name == name]
            inside = [c for c in hits if gaz.regions[c].sido_short in sidos(z)]
            if inside or len(hits) == 1:
                return inside or hits
        return []

    memo: dict[str, list[str]] = {}

    def own(z):          # 자기 자신이 가리키는 시군구(위로 물려받기 포함, 아래 합집합 제외)
        if z in fixed:
            return fixed[z]
        hit = by_name(z) if z in zones else []
        if hit:
            return hit
        up = zones.get(z, {}).get('up')
        return own(up) if up in zones and up not in sido_of and up != 'L1000000' else []

    def resolve(z):
        if z not in memo:
            if z in kids and z not in fixed:
                s = set(own(z)) if not (z in sido_of or z == 'L1000000') else set()
                for k in kids[z]:
                    s |= set(resolve(k))
                memo[z] = sorted(s)
            else:
                memo[z] = sorted(set(own(z)))
        return memo[z]

    return {z: resolve(z) for z in sorted(zones) if z.startswith('L') and resolve(z)}


if __name__ == '__main__':
    table = build_table(parse_zone_lines(Path(sys.argv[1]).read_text(encoding='utf-8')), Gazetteer(), load_extra())
    TABLE.write_text(json.dumps(table, ensure_ascii=False, indent=0, sort_keys=True) + '\n', encoding='utf-8')
    print(len(table), '구역')
