"""지금 내려진 기상 경보(기상청 API허브 특보자료) → 화면 데이터 data/warnings.js.

GitHub Actions에서 3시간마다 돈다. 특보 발표·해제 이력을 받아 구역·종류별 상태에 이어서 재생하고,
지금 유효한 육상 경보(LVL 3, 폭염 중대경보 LVL 4)만 시군구로 바꿔 지도에 올린다.
인증키는 환경변수 KMA_API_KEY(GitHub Secret)로만 읽는다.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
ON = {1, 2, 5, 6}        # 발표, 대치, 연장, 변경
OFF = {3, 4, 7}          # 해제, 대치해제(자동), 변경해제
SKIP_WRN = {'V', 'F'}    # 풍랑(바다), 안개


def _tm(s: str) -> datetime:
    return datetime.strptime(s, '%Y%m%d%H%M').replace(tzinfo=KST)


def parse_rows(text: str) -> list[dict]:
    """특보자료 조회 응답 → [{fc, ef, reg, wrn, lvl, cmd}]."""
    rows = []
    for line in text.splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        f = [x.strip() for x in line.split(',')]
        if len(f) < 8 or not f[0].isdigit():
            continue
        rows.append({'fc': _tm(f[0]), 'ef': _tm(f[1]), 'reg': f[4], 'wrn': f[5],
                     'lvl': int(f[6]), 'cmd': int(f[7])})
    return rows


def replay(state: dict[str, list[int]], rows: list[dict], now: datetime) -> dict[str, list[int]]:
    """state('구역|종류' → 켜진 LVL 목록)에 rows를 발표시각 순서로 이어서 적용한 새 상태.

    같은 발표시각·구역·종류의 줄은 한 묶음으로 본다. 주의보↔경보 변경은 같은 시각에
    'LVL 2, CMD 6'과 'LVL 3, CMD 6' 두 줄로 오므로, 변경(6)이 둘 이상인 묶음은
    **이전 상태에 있던 LVL은 끄고 없던 LVL은 켠다**(줄 순서와 무관). 발효시각이 아직 오지 않은 줄은 건너뛴다.
    """
    st = {k: set(v) for k, v in state.items()}
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        if r['ef'] <= now:
            groups[(r['fc'], r['reg'], r['wrn'])].append(r)
    for (fc, reg, wrn), g in sorted(groups.items(), key=lambda kv: kv[0][0]):
        key = f'{reg}|{wrn}'
        cur = st.setdefault(key, set())
        before = set(cur)
        swap = sum(r['cmd'] == 6 for r in g) >= 2
        for r in g:
            if r['cmd'] in OFF:
                cur.discard(r['lvl'])
            elif r['cmd'] in ON:
                if swap and r['cmd'] == 6 and r['lvl'] in before:
                    cur.discard(r['lvl'])
                else:
                    cur.add(r['lvl'])
        if not cur:
            st.pop(key)
    return {k: sorted(v) for k, v in sorted(st.items())}


def active_warnings(state: dict[str, list[int]]) -> list[tuple[str, str, int]]:
    """지금 표시할 경보: 육상 구역, 경보(3)·폭염 중대경보(4), 풍랑·안개 제외."""
    out = []
    for key, lvls in state.items():
        reg, wrn = key.split('|')
        if reg.startswith('L') and wrn not in SKIP_WRN and lvls and max(lvls) >= 3:
            out.append((reg, wrn, max(lvls)))
    return sorted(out)
