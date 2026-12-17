"""기후 관련 긴급재난문자 수집(GitHub Actions에서 1시간마다).

행정안전부 긴급재난문자 API(재난안전데이터공유플랫폼 DSSP-IF-00247)에서 최근 문자를 받아
기후 관련 문자(호우·태풍·강풍·풍랑·대설·한파·폭염·산불·가뭄·건조·황사 등)만 골라
화면용 data/alerts.js에 쌓는다(최근 30일, 최대 500건).
공공누리 제3유형(출처표시·변경금지): 문자 내용은 고치지 않고 그대로 저장·표시하며 출처를 밝힌다.

API는 미리 등록한 IP에서만 받으므로, GitHub Actions에서는 고정 IP 중계 서버(collector/proxy/setup-squid.sh)를 거친다.

    SAFETYDATA_SERVICE_KEY=... SAFETYDATA_PROXY=http://climate:비밀번호@중계IP:3128 python3 -m collector.alerts
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger('alerts')
KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'docs' / 'climate-map' / 'data' / 'alerts.js'
API = 'https://www.safetydata.go.kr/V2/api/DSSP-IF-00247'
KEEP_DAYS, KEEP_MAX = 30, 500
LOOKBACK_MAX_DAYS = 7          # 실행이 오래 끊겼을 때 거슬러 올라가는 최대 일수
HEAD = '// 자동 생성(collector/alerts.py). 직접 고치지 마세요.\nwindow.CLIMATE_ALERTS = '

# 재해구분명 → 화면 유형(뉴스 집계와 같은 이름). 이 밖의 구분(교통·화재·지진·감염병·실종 등)은 버린다.
DST_HZ = {'호우': '호우', '홍수': '호우', '태풍': '태풍', '강풍': '강풍', '풍랑': '풍랑', '대설': '대설', '폭설': '대설',
          '한파': '한파', '폭염': '폭염', '산불': '산불', '가뭄': '가뭄', '낙뢰': '낙뢰', '우박': '우박',
          '건조': '기타', '황사': '기타'}
# 재해구분이 비었거나 '기타'인 문자는 내용으로 가른다(앞에 있을수록 우선).
KW_HZ = [('태풍', '태풍'), ('호우|폭우|집중호우|침수|홍수|범람|산사태|하천.{0,4}(수위|불어)', '호우'),
         ('대설|폭설|적설|결빙|빙판|블랙아이스', '대설'), ('한파|동파|한랭', '한파'),
         ('폭염|무더위|온열|열사병|열탈진', '폭염'), ('강풍|돌풍', '강풍'), ('풍랑|높은 물결', '풍랑'),
         ('산불', '산불'), ('가뭄', '가뭄'), ('낙뢰|번개', '낙뢰'), ('우박', '우박'), ('건조|황사', '기타')]


def climate_hazard(dst: str, msg: str) -> str | None:
    """기후 관련 문자면 유형, 아니면 None."""
    dst = (dst or '').strip()
    if dst in DST_HZ:
        return DST_HZ[dst]
    if dst in ('', '기타'):
        for pat, hz in KW_HZ:
            if re.search(pat, msg or ''):
                return hz
    return None


def parse_time(s: str) -> datetime:
    """'2026/12/17 07:00:48' 또는 '2026-12-17 07:00:48' → KST 시각."""
    return datetime.strptime(re.sub(r'[-.]', '/', s.strip())[:19], '%Y/%m/%d %H:%M:%S').replace(tzinfo=KST)


def to_item(row: dict) -> dict | None:
    """API 한 줄 → 화면 항목(기후 관련이 아니면 None)."""
    g = {k.upper(): v for k, v in row.items()}
    msg, dst = (g.get('MSG_CN') or '').strip(), g.get('DST_SE_NM') or ''
    hz = climate_hazard(dst, msg)
    if not hz or not msg or not g.get('CRT_DT'):
        return None
    t = parse_time(g['CRT_DT'])
    return {'sn': str(g.get('SN') or f"{g['CRT_DT']}|{msg[:30]}"), 't': t.strftime('%Y-%m-%d %H:%M'),
            'rg': (g.get('RCPTN_RGN_NM') or '').strip(), 'msg': msg, 'hz': hz, 'step': (g.get('EMRG_STEP_NM') or '').strip()}


def rows_of(payload: dict) -> list[dict]:
    body = payload.get('body')
    if isinstance(body, dict):
        body = body.get('items') or body.get('item') or []
    return body or []


def opener() -> urllib.request.OpenerDirector:
    """SAFETYDATA_PROXY가 있으면 그 중계 서버를 거친다(이 API 호출에만 적용)."""
    proxy = os.environ.get('SAFETYDATA_PROXY')
    return urllib.request.build_opener(urllib.request.ProxyHandler({'https': proxy, 'http': proxy} if proxy else {}))


def fetch_day(day: str, key: str) -> list[dict]:
    """조회 날짜(YYYYMMDD) 하나의 문자를 쪽을 넘기며 모두 받는다."""
    rows: list[dict] = []
    for page in range(1, 21):
        qs = urllib.parse.urlencode({'serviceKey': key, 'returnType': 'json', 'numOfRows': 1000, 'pageNo': page, 'crtDt': day})
        with opener().open(f'{API}?{qs}', timeout=30) as r:
            payload = json.load(r)
        head = payload.get('header') or {}
        if str(head.get('resultCode', '00')) not in ('00', '0'):
            raise RuntimeError(f"재난문자 API 오류 {head.get('resultCode')}: {head.get('errorMsg') or head.get('resultMsg')}")
        got = rows_of(payload)
        if page == 1 and got:
            log.info('응답 항목 이름: %s', ', '.join(sorted(got[0].keys())))
        rows += got
        total = int(payload.get('totalCount') or 0)
        if len(got) < 1000 or (total and len(rows) >= total):
            break
    return rows


def load() -> dict:
    try:
        t = OUT.read_text(encoding='utf-8')
        return json.loads(t[t.index('{'):t.rindex('}') + 1])
    except (OSError, ValueError):
        return {'items': []}


def merge(old: list[dict], new: list[dict], now: datetime) -> list[dict]:
    by = {x['sn']: x for x in old}
    by.update({x['sn']: x for x in new})
    cut = (now - timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%d %H:%M')
    items = sorted((x for x in by.values() if x['t'] >= cut), key=lambda x: (x['t'], x['sn']), reverse=True)
    return items[:KEEP_MAX]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    key = os.environ.get('SAFETYDATA_SERVICE_KEY')
    if not key:
        log.warning('SAFETYDATA_SERVICE_KEY가 없어 건너뜁니다.')
        return 0
    now = datetime.now(KST)
    data = load()
    last = parse_time(data['items'][0]['t'] + ':00') if data['items'] else now - timedelta(days=1)
    start = max(min(last, now - timedelta(days=1)), now - timedelta(days=LOOKBACK_MAX_DAYS)).date()
    rows: list[dict] = []
    d = start
    while d <= now.date():
        rows += fetch_day(d.strftime('%Y%m%d'), key)
        d += timedelta(days=1)
    dst = Counter((({k.upper(): v for k, v in r.items()}.get('DST_SE_NM')) or '(없음)') for r in rows)
    new = [x for x in (to_item(r) for r in rows) if x]
    items = merge(data['items'], new, now)
    added = len({x['sn'] for x in items} - {x['sn'] for x in data['items']})
    log.info('재난문자 %d건 중 기후 관련 %d건 · 새로 %d건 · 보관 %d건', len(rows), len(new), added, len(items))
    log.info('재해구분: %s', ', '.join(f'{k} {v}' for k, v in dst.most_common()))
    if items == data['items'] and OUT.exists():
        log.info('바뀐 문자 없음 · 파일 그대로')   # 바뀐 게 없으면 커밋·배포하지 않도록
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({'updated': now.strftime('%Y-%m-%d %H:%M'), 'items': items}, ensure_ascii=False, separators=(',', ':'))
    OUT.write_text(HEAD + body + ';\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
