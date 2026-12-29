"""2026년 소급 수집(1회성). 설계서 6장.

넓은 검색어로는 검색어당 최신 1,000건밖에 못 받아 1~11월 기사가 빠진다.
그래서 '시군구명 + 유형'(229 × 12 ≈ 2,750개) 검색어로 2026-01-01 ~ 정기 수집 시작 전 기사를 모은다.
- 규칙은 엄격하게(strict: 강한 피해 표현이 있어야 통과) 적용한 뒤 LLM 판정.
- 한 번에 다 못 하므로 시간·LLM 상한까지 하고 멈춘다. 끝낸 검색어는 collector/state/backfill.json에 기록.
- 네이버 API 한도(429)에 걸리면 진행 상태를 저장하고 다음 실행에서 이어간다.

    NAVER_HUB_CLIENT_ID=... NAVER_HUB_CLIENT_SECRET=... ANTHROPIC_API_KEY=... python3 -m collector.backfill --minutes 40
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
import urllib.error
from datetime import datetime
from email.utils import parsedate_to_datetime

from . import run
from .gazetteer import Gazetteer
from .pipeline import classify

log = logging.getLogger('collector.backfill')
BACKFILL_STATE = run.STATE.parent / 'backfill.json'
SINCE = datetime.fromisoformat('2026-01-01T00:00:00+09:00')
# 유형별 검색 낱말. '기타'는 건조·황사만 세므로 '황사'.
TERMS = {'태풍': '태풍', '호우': '호우', '대설': '대설', '풍랑': '풍랑', '강풍': '강풍', '낙뢰': '낙뢰',
         '한파': '한파', '우박': '우박', '폭염': '폭염', '산불': '산불', '가뭄': '가뭄', '기타': '황사'}


def build_queries(gaz: Gazetteer) -> list[str]:
    """동명 지자체(중구 등)는 시도 약칭을 앞에 붙인다: '부산 중구 호우'."""
    counts: dict[str, int] = {}
    for r in gaz.regions.values():
        counts[r.name] = counts.get(r.name, 0) + 1
    out = []
    for code in sorted(gaz.regions):
        r = gaz.regions[code]
        place = f'{r.sido_short} {r.name}' if counts[r.name] > 1 else r.name
        out += [f'{place} {t}' for t in TERMS.values()]
    return out


def status(state: dict, total: int) -> dict:
    return {'done': len(state['done']) >= total, 'queries_done': len(state['done']), 'queries_total': total}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--minutes', type=float, default=40, help='이번 실행에 쓸 시간(분)')
    ap.add_argument('--max-llm', type=int, default=int(os.environ.get('MAX_BACKFILL_LLM_CALLS', '3000')))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(message)s')

    cid, secret = os.environ.get('NAVER_HUB_CLIENT_ID'), os.environ.get('NAVER_HUB_CLIENT_SECRET')
    if not cid or not secret or not os.environ.get('ANTHROPIC_API_KEY'):
        log.error('NAVER_HUB_CLIENT_ID / NAVER_HUB_CLIENT_SECRET / ANTHROPIC_API_KEY 환경변수가 필요합니다.')
        return 2
    import anthropic
    client = anthropic.Anthropic()

    gaz = Gazetteer()
    queries = build_queries(gaz)
    state = run.load_json(BACKFILL_STATE, {'done': [], 'partial': {}})
    done = set(state['done'])
    todo = [q for q in queries if q not in done]
    if not todo:
        log.info('소급 수집이 이미 끝났습니다(%d개 검색어).', len(queries))
        return 0
    live = run.load_json(run.STATE, {'start': run.DEFAULT_START})
    until = datetime.fromisoformat(live['start'])          # 정기 수집이 시작한 시각 전까지
    articles = run.load_json(run.DATA / 'articles.json', [])
    have = {a['id'] for a in articles}

    t0 = time.monotonic()
    llm_calls = n_damage = 0
    exit_code = 0
    log.info('소급 수집: 남은 검색어 %d / %d (%s ~ %s)', len(todo), len(queries), SINCE.date(), until.date())
    for q in todo:
        if time.monotonic() - t0 > args.minutes * 60 or llm_calls >= args.max_llm:
            log.info('이번 실행 상한 도달(시간 또는 LLM %d회). 다음 실행에서 이어갑니다.', llm_calls)
            break
        try:
            items = run.fetch_query(q, SINCE, until, cid, secret)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                log.warning('네이버 API 한도(429). 다음 실행에서 이어갑니다.')
                break
            log.error('네이버 API 오류 %s (%s)', e.code, q)
            exit_code = 1
            break
        partial = set(state['partial'].get(q, []))
        stopped = False
        for it in sorted(items, key=lambda x: parsedate_to_datetime(x['pubDate'])):
            k = run.key_of(it.get('originallink') or it.get('link'))
            if k in have or k in partial:
                continue
            j = classify(it, gaz, client=client, strict=True)
            if j.rule_verdict != 'reject':
                llm_calls += 1
                if j.method == 'rules-fallback':
                    log.error('LLM 판정 실패(%s). 크레딧·키를 확인하세요. 다음 실행에서 이어갑니다.', q)
                    stopped = True
                    exit_code = 3
                    break
            partial.add(k)
            if j.actual_damage:
                pub = parsedate_to_datetime(it['pubDate'])
                n_damage += 1
                have.add(k)
                articles.append({'id': k, 'title': j.title, 'link': j.link, 'press': run.press_of(j.link),
                                 'published': j.published, 'published_at': pub.isoformat(), 'date': j.event_date,
                                 'codes': j.region_codes, 'sidos': j.province_sidos, 'hazards': j.hazard_types,
                                 'summary': j.summary, 'method': j.method, 'query': q, 'backfill': True})
        if stopped:
            state['partial'][q] = sorted(partial)
            break
        state['partial'].pop(q, None)
        state['done'].append(q)
    st = status(state, len(queries))
    state['status'] = st
    log.info('이번 실행: LLM %d회 · 실제 피해 %d건 · 검색어 %d/%d 완료 · 누적 기사 %d건',
             llm_calls, n_damage, st['queries_done'], st['queries_total'], len(articles))

    run.save_json(run.DATA / 'articles.json', articles)
    run.save_json(BACKFILL_STATE, state)
    site = run.build_sites(articles, datetime.fromisoformat(live['start']),
                               datetime.fromisoformat(live.get('checkpoint', live['start'])), gaz,
                           run.load_json(run.SAME, {}))   # 같은 사건 판정은 정기 수집이 하고, 여기서는 쓰기만
    run.write_site(site)
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
