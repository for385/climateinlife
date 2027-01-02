"""지금 내려진 기상 경보(기상청 API허브 특보자료) → 화면 데이터 data/warnings.js.

GitHub Actions에서 매시간 돈다. 특보 발표·해제 이력을 받아 구역·종류별 상태에 이어서 재생하고,
지금 유효한 육상 경보(LVL 3, 폭염 중대경보 LVL 4)만 시군구로 바꿔 지도에 올린다.
인증키는 환경변수 KMA_API_KEY(GitHub Secret)로만 읽는다.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from functools import lru_cache

log = logging.getLogger(__name__)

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


def replay(state: dict[str, list[int]], rows: list[dict], now: datetime,
           marks: dict[str, str] | None = None) -> dict[str, list[int]]:
    """state('구역|종류' → 켜진 LVL 목록)에 rows를 발표시각 순서로 이어서 적용한 새 상태.

    같은 발표시각·구역·종류의 줄은 한 묶음으로 본다. 변경(6)이 한 줄이면 그 LVL로 바뀐 것(이전 단계는 끈다). 주의보↔경보 변경은 같은 시각에
    'LVL 2, CMD 6'과 'LVL 3, CMD 6' 두 줄로 오므로, 변경(6)이 둘 이상인 묶음은
    **이전 상태에 있던 LVL은 끄고 없던 LVL은 켠다**(줄 순서와 무관). 발효시각이 아직 오지 않은 묶음은 건너뛴다.

    marks('구역|종류' → 마지막으로 적용한 발표시각 YYYYmmddHHMM)를 주면 그보다 이르거나 같은 묶음은
    건너뛰고 적용한 묶음을 기록한다(제자리에서 고침). 실행마다 받는 창이 겹쳐 같은 줄을 다시 받아도
    두 번 적용되지 않고, 미리 발표돼 다음 실행에 발효되는 줄은 그때 적용되며, 더 새 발표가 이미
    적용된 구역에는 옛 예고가 뒤늦게 덮어쓰지 않는다.
    """
    marks = {} if marks is None else marks
    st = {k: set(v) for k, v in state.items()}
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r['fc'], r['reg'], r['wrn'])].append(r)
    for (fc, reg, wrn), g in sorted(groups.items(), key=lambda kv: kv[0][0]):
        key = f'{reg}|{wrn}'
        stamp = f'{fc:%Y%m%d%H%M}'
        if max(r['ef'] for r in g) > now or stamp <= marks.get(key, ''):
            continue
        marks[key] = stamp
        cur = st.setdefault(key, set())
        before = set(cur)
        changes = [r for r in g if r['cmd'] == 6]
        swap = len(changes) >= 2
        if len(changes) == 1:            # 실제 응답: 변경은 보통 한 줄, '이 단계로 바뀜'(경보→주의보, 주의보→경보)
            cur.clear()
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
    """지금 표시할 특보: 육상 구역, 주의보(2)·경보(3)·폭염 중대경보(4). 예비특보·풍랑·안개 제외."""
    out = []
    for key, lvls in state.items():
        reg, wrn = key.split('|')
        if reg.startswith('L') and wrn not in SKIP_WRN and lvls and max(lvls) >= 2:
            out.append((reg, wrn, max(lvls)))
    return sorted(out)


# ── 화면 데이터 ──
HZ = {'W': '강풍', 'R': '호우', 'C': '한파', 'S': '대설', 'H': '폭염', 'T': '태풍',
      'D': '기타', 'Y': '기타', 'O': '해일', 'N': '해일'}


@lru_cache(maxsize=1)
def _kmap():
    from .sgg_geo import kmap
    return kmap()


def _fine_zones(table: dict[str, list[str]]) -> dict[str, set[str]]:
    """시군구 → 그 시군구만 가리키는 가장 잘게 나뉜 구역들(평지·산지, 북부·남부 등)."""
    single: dict[str, set[str]] = defaultdict(set)
    for z, cs in table.items():
        if len(cs) == 1:
            single[cs[0]].add(z)
    fine = {}
    for c, zs in single.items():
        fine[c] = {z for z in zs if not z.endswith('0000')          # 시도급 구역(울릉도.독도 L1600000)은 세부 구역이 아니다
                   and not any(o != z and o[:-k] == z[:-k] and z.endswith('0' * k) for o in zs for k in (2, 3))}   # 상위(…00, …000)
    return fine


def site_data(active: list[tuple[str, str, int]], table: dict[str, list[str]], geo: dict[str, dict],
              gaz, asof: datetime) -> dict:
    """지금 특보 → {'asof', 'groups': [{hz, lvl, codes, x, y, names}], 'byCode': {code: [{hz, lvl, partial}]}}.

    한 시군구·유형에 경보와 주의보가 함께 있으면 높은 단계만 남긴다. partial은 그 단계가 시군구 일부 구역에만 있을 때.
    """
    from .sgg_geo import point_in
    fine = _fine_zones(table)
    hits: dict[tuple, list] = defaultdict(list)  # (시군구, 유형) → [(단계, 잘게 나뉜 구역이면 그 구역)]
    for reg, wrn, lvl in active:
        hz = HZ.get(wrn)
        if hz is None:
            continue
        codes = table.get(reg)
        if not codes:
            log.warning('특보구역 표에 없는 구역: %s (%s)', reg, wrn)
            continue
        for c in codes:
            split = reg in fine.get(c, set()) and len(fine[c]) > 1
            hits[(c, hz)].append((lvl, reg if split else None))
    top: dict[tuple, int] = {}
    by_code: dict[str, list[dict]] = defaultdict(list)
    for (c, hz), hs in sorted(hits.items()):
        lv = max(l for l, _ in hs)
        at = [z for l, z in hs if l == lv]
        partial = None not in at and set(at) != fine[c]
        top[(c, hz)] = lv
        by_code[c].append({'hz': hz, 'lvl': lv, 'partial': partial})
    groups = []
    for hz, lv in sorted(set((hz, lv) for (_, hz), lv in top.items())):
        left = {c for (c, h), l in top.items() if h == hz and l == lv}
        while left:
            comp, stack = set(), [min(left)]
            while stack:
                c = stack.pop()
                if c in comp:
                    continue
                comp.add(c)
                stack += [n for n in geo[c]['nb'] if n in left and n not in comp]
            left -= comp
            A = sum(geo[c]['area'] for c in comp)
            x = sum(geo[c]['area'] * geo[c]['cx'] for c in comp) / A
            y = sum(geo[c]['area'] * geo[c]['cy'] for c in comp) / A
            if not any(point_in(c, x, y, _kmap()) for c in comp):
                c = min(comp, key=lambda c: (geo[c]['ix'] - x) ** 2 + (geo[c]['iy'] - y) ** 2)
                x, y = geo[c]['ix'], geo[c]['iy']
            codes = sorted(comp)
            big = sorted(comp, key=lambda c: -geo[c]['area'])[:3]
            groups.append({'hz': hz, 'lvl': lv, 'codes': codes, 'x': round(x, 1), 'y': round(y, 1),
                           'names': [gaz.regions[c].name for c in big]})
    groups.sort(key=lambda g: (g['lvl'], g['hz'], g['codes'][0]))   # 주의보 먼저: 화면은 차례로 그려 경보가 위에 온다
    return {'asof': asof.astimezone(KST).strftime('%Y-%m-%d %H:%M'), 'groups': groups, 'byCode': dict(by_code)}


# ── 실행 ──
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / 'collector' / 'state' / 'warnings_state.json'
DATA_JS = ROOT / 'docs' / 'climate-map' / 'data' / 'warnings.js'
API = 'https://apihub.kma.go.kr/api/typ01/url/wrn_met_data.php'
FIRST_DAYS = 30
TRIES, WAIT = 5, 60           # 응답이 없을 때 다시 시도하는 횟수와 간격(초)
CHUNK = timedelta(days=3)     # 한 번에 받는 기간(첫 실행 30일은 10번에 나눠 받는다)
OVERLAP = timedelta(days=1)   # 지난 실행과 겹쳐 받는 폭: 미리 발표된 특보(발효가 늦은 줄)를 발효 뒤 실행에서 적용


def _fetch(url: str) -> bytes:
    # 기상청 서버가 가끔 한동안 답하지 않거나(2026-12-29 시간 초과) 서버 오류 5xx를 낸다(2027-01-01 HTTP 504): 1분 쉬고 다시, 최대 5번
    for i in range(TRIES):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == TRIES - 1:   # 4xx는 키·활용신청 문제라 다시 해도 같다
                raise
            log.info('기상청 서버 오류 HTTP %s, %d초 뒤 다시 시도(%d/%d)', e.code, WAIT, i + 2, TRIES)
            time.sleep(WAIT)
        except (urllib.error.URLError, TimeoutError):
            if i == TRIES - 1:
                raise
            log.info('기상청 응답 없음, %d초 뒤 다시 시도(%d/%d)', WAIT, i + 2, TRIES)
            time.sleep(WAIT)


def main(argv=None, fetch=None) -> int:
    """지난 실행 이후 특보 이력을 받아 상태에 이어 붙이고 data/warnings.js를 쓴다. 오류면 파일을 그대로 둔다."""
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    key = os.environ.get('KMA_API_KEY')
    if not key:
        log.error('KMA_API_KEY 환경변수가 없습니다.')
        return 2
    fetch = fetch or _fetch
    now = datetime.now(KST).replace(second=0, microsecond=0)
    saved = json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else None
    since = datetime.fromisoformat(saved['last']) - OVERLAP if saved else now - timedelta(days=FIRST_DAYS)
    rows = []
    a = since
    while a < now:                     # 기상청 응답이 느려 긴 기간은 시간 초과가 난다: CHUNK씩 나눠 받는다
        b = min(a + CHUNK, now)
        url = f'{API}?wrn=A&reg=0&tmfc1={a:%Y%m%d%H%M}&tmfc2={b:%Y%m%d%H%M}&disp=0&help=0&authKey={key}'
        try:
            text = fetch(url).decode('euc-kr', errors='replace')
        except urllib.error.HTTPError as e:
            if e.code >= 500:
                log.error('기상청 서버 오류 HTTP %s가 %d번 이어졌습니다. 다음 실행에서 다시 받습니다.', e.code, TRIES)
            else:
                log.error('기상청 API 오류 HTTP %s: 키와 활용신청을 확인하세요.', e.code)   # URL(키 포함)은 찍지 않는다
            return 1
        except (urllib.error.URLError, TimeoutError) as e:
            reason = getattr(e, 'reason', e)
            log.error('기상청 API 연결 실패: %s: %s', type(reason).__name__, str(reason).replace(key, '***'))
            return 1
        if '#START7777' not in text:
            log.error('기상청 API 응답 형식이 다릅니다(앞부분: %r)', text[:80])
            return 1
        rows += parse_rows(text)
        a = b
    rows = list({tuple(sorted(r.items())): r for r in rows}.values())   # 나눈 경계 시각의 줄은 두 번 올 수 있다
    marks = dict(saved.get('marks', {})) if saved else {}
    state = replay(saved['state'] if saved else {}, rows, now, marks)
    keep = f'{since - OVERLAP:%Y%m%d%H%M}'        # 다시 받을 일이 없는 오래된 표시는 버린다
    marks = {k: v for k, v in sorted(marks.items()) if v >= keep}
    from .gazetteer import Gazetteer
    from .kma_zones import load_table
    from .sgg_geo import load_geo
    act = active_warnings(state)
    site = site_data(act, load_table(), load_geo(), Gazetteer(), now)
    log.info('특보 %d줄 · 켜진 특보 %d · 표시할 경보 %d · 묶음 %d', len(rows), len(state), len(act), len(site['groups']))
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({'last': now.isoformat(), 'state': state, 'marks': marks}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    DATA_JS.parent.mkdir(parents=True, exist_ok=True)
    DATA_JS.write_text('// 자동 생성(collector/warnings.py, 매시간). 직접 고치지 마세요.\n'
                       + 'window.CLIMATE_WARNINGS = ' + json.dumps(site, ensure_ascii=False, separators=(',', ':')) + ';\n',
                       encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
