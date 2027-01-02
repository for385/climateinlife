"""정기 수집 실행기(GitHub Actions에서 매일 06:07 KST, 전날 06:00~당일 06:00 기사).

1. 네이버 뉴스 검색(API HUB)으로 검색어별 최신 기사를 받는다(지난 실행 이후분만).
2. 규칙 → Claude Haiku → 사후 검증으로 실제 피해 기사를 고른다.
3. 실제 피해 기사를 data/articles.json에 쌓고, 화면용 data/news.js를 다시 만든다.

저장소가 공개이므로 기사 요약문(description)은 판정에만 쓰고 저장하지 않는다.
LLM 호출이 실패하거나 실행당 상한에 닿으면 그 기사부터는 다음 실행으로 미룬다(체크포인트를 거기서 멈춤).

    NAVER_HUB_CLIENT_ID=... NAVER_HUB_CLIENT_SECRET=... ANTHROPIC_API_KEY=... python3 -m collector.run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from .gazetteer import Gazetteer
from .today import build_today, write_today
from .pipeline import classify
from . import same_event

log = logging.getLogger('collector')
KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'docs' / 'climate-map' / 'data'
STATE = ROOT / 'collector' / 'state' / 'state.json'
SAME = ROOT / 'collector' / 'state' / 'same_event.json'   # 같은 사건 판정(후속 보도를 앞선 날짜로 합침)

API = 'https://naverapihub.apigw.ntruss.com/search/v1/news'
QUERIES = ['호우 피해', '폭우 피해', '침수 피해', '태풍 피해', '폭염 온열질환', '한파 동파', '대설 피해',
           '강풍 피해', '풍랑 피해', '낙뢰 피해', '우박 피해', '산불 피해', '가뭄 피해']
DEFAULT_START = '2026-12-01T00:00:00+09:00'   # 첫 실행 때 이 시각 이후 기사부터
SEEN_KEEP_DAYS = 60
CUTOFF_HOUR = 6   # 하루 집계 구간: 전날 06:00 ~ 당일 06:00(KST)


def window_end(now: datetime) -> datetime:
    """가장 최근의 06:00(KST). 06:00 전에 돌면 전날 06:00."""
    end = now.astimezone(KST).replace(hour=CUTOFF_HOUR, minute=0, second=0, microsecond=0)
    return end if end <= now else end - timedelta(days=1)

PRESS = {  # 원문 주소 → 언론사 이름(없으면 주소를 보여줌)
    'yna.co.kr': '연합뉴스', 'yonhapnewstv.co.kr': '연합뉴스TV', 'newsis.com': '뉴시스', 'news1.kr': '뉴스1',
    'kbs.co.kr': 'KBS', 'imnews.imbc.com': 'MBC', 'mbc.co.kr': 'MBC', 'sbs.co.kr': 'SBS', 'ytn.co.kr': 'YTN',
    'jtbc.co.kr': 'JTBC', 'mbn.co.kr': 'MBN', 'ichannela.com': '채널A', 'tvchosun.com': 'TV조선',
    'chosun.com': '조선일보', 'joongang.co.kr': '중앙일보', 'donga.com': '동아일보', 'hani.co.kr': '한겨레',
    'khan.co.kr': '경향신문', 'hankookilbo.com': '한국일보', 'seoul.co.kr': '서울신문', 'kmib.co.kr': '국민일보',
    'munhwa.com': '문화일보', 'segye.com': '세계일보', 'mk.co.kr': '매일경제', 'hankyung.com': '한국경제',
    'nocutnews.co.kr': '노컷뉴스', 'ohmynews.com': '오마이뉴스', 'newspim.com': '뉴스핌', 'edaily.co.kr': '이데일리',
    'imaeil.com': '매일신문', 'idaegu.co.kr': '대구신문', 'kado.net': '강원도민일보', 'kwnews.co.kr': '강원일보',
    'jejunews.com': '제주일보', 'ihalla.com': '한라일보', 'busan.com': '부산일보', 'kookje.co.kr': '국제신문',
    'knnews.co.kr': '경남신문', 'gndomin.com': '경남도민일보', 'kwangju.co.kr': '광주일보', 'jnilbo.com': '전남일보',
    'jjan.kr': '전북일보', 'domin.co.kr': '전북도민일보', 'cctoday.co.kr': '충청투데이', 'ccdailynews.com': '충청일보',
    'kyeongin.com': '경인일보', 'kgnews.co.kr': '경기신문', 'agrinet.co.kr': '한국농어민신문', 'nongmin.com': '농민신문',
    'wikitree.co.kr': '위키트리', 'asiae.co.kr': '아시아경제', 'heraldcorp.com': '헤럴드경제', 'fnnews.com': '파이낸셜뉴스',
}


# ── 저장 ──
def load_json(path: Path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def save_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def key_of(link: str) -> str:
    return hashlib.sha1(link.encode()).hexdigest()[:16]


def press_of(link: str) -> str:
    host = urllib.parse.urlparse(link).hostname or ''
    host = host.removeprefix('www.').removeprefix('m.').removeprefix('news.')
    for dom, name in PRESS.items():
        if host == dom or host.endswith('.' + dom):
            return name
    return host


# ── 수집 ──
def fetch_query(query: str, since: datetime, until: datetime, cid: str, secret: str) -> list[dict]:
    """최신순으로 쪽을 넘기며 since 이전 기사가 나오면 멈춘다(검색어당 최대 1,000건).
    until 이후(다음 구간) 기사는 건너뛴다."""
    out = []
    for start in range(1, 1001, 100):
        qs = urllib.parse.urlencode({'query': query, 'display': 100, 'start': start, 'sort': 'date'})
        req = urllib.request.Request(f'{API}?{qs}', headers={
            'X-NCP-APIGW-API-KEY-ID': cid, 'X-NCP-APIGW-API-KEY': secret})
        with urllib.request.urlopen(req, timeout=30) as r:
            items = json.load(r).get('items', [])
        if not items:
            break
        stop = False
        for it in items:
            pub = parsedate_to_datetime(it['pubDate'])
            if pub < since:
                stop = True
                break
            if pub >= until:
                continue
            it['_query'] = query
            out.append(it)
        if stop or len(items) < 100:
            break
    return out


# ── 화면 데이터 ──
def build_site_data(articles: list[dict], start: datetime, updated: datetime, gaz: Gazetteer,
                    year: int | None = None, same: dict | None = None) -> dict:
    """사건 = (시군구, 날짜, 유형). 같은 키 기사는 묶고 가장 먼저 난 기사를 대표로.
    same(같은 사건 판정)에서 후속 보도로 판정된 날짜는 앞선 날짜 사건으로 합친다.
    year를 주면 피해일이 그해인 기사만 센다(매년 1월 1일에 새로 센다). 지난해는 12월 31일까지로 확정한다."""
    year = year or updated.year
    final = updated.year > year
    if year != start.year:
        start = datetime(year, 1, 1, tzinfo=KST)          # 개시 이듬해부터는 1월 1일부터 정기 수집
    articles = [a for a in articles if a['date'][:4] == str(year)]
    merged = same_event.merge_map(articles, same or {})
    groups: dict[tuple, list[dict]] = defaultdict(list)
    prov: list[dict] = []
    for a in sorted(articles, key=lambda a: a['published_at']):
        d = datetime.fromisoformat(a['date'])
        for code in a['codes']:
            for hz in a['hazards']:
                groups[(code, merged.get((code, a['date'], hz), a['date']), hz)].append(a)
        if not a['codes']:
            for sc in a['sidos']:
                short = gaz.sido_short.get(sc)
                for hz in a['hazards'][:1]:
                    prov.append({'sido': short, 'm': d.month, 'd': d.day, 'hz': hz, 'title': a['title'],
                                 'press': a['press'], 'link': a['link']})
    events = []
    new_since = updated - timedelta(days=1)
    for (code, date, hz), arts in groups.items():
        d = datetime.fromisoformat(date)
        rep = next((x for x in arts if x.get('summary')), arts[0])
        ev = {'code': code, 'm': d.month, 'd': d.day, 'hz': hz,
                       'summary': rep.get('summary') or rep['title'],
                       'articles': [{'title': x['title'], 'press': x['press'], 'link': x['link'],
                                     'm': int(x['published'][5:7]), 'd': int(x['published'][8:10])}
                                    for x in [rep] + [y for y in arts if y is not rep]]}
        # 마지막 수집 창(갱신 시각 직전 24시간)에 처음 보도된 사건 → 화면 막대에 new 표시
        if not final and min(datetime.fromisoformat(x['published_at']) for x in arts) >= new_since:
            ev['new'] = True
        events.append(ev)
    events.sort(key=lambda e: (e['m'], e['d'], e['code'], e['hz']))
    through = datetime(year, 12, 31) if final else updated
    # 소급 수집은 개시한 해(2026년)에만 있다.
    backfill = load_json(STATE.parent / 'backfill.json', {}).get('status') if start.month > 1 or start.day > 1 else None
    return {'year': year, 'final': final,
            'start': start.date().isoformat(), 'updated': updated.strftime('%Y-%m-%d %H:%M'), 'backfill': backfill,
            'through': {'m': through.month, 'd': through.day},
            'nArticles': len(articles), 'events': events, 'province': prov}


def build_sites(articles: list[dict], start: datetime, updated: datetime, gaz: Gazetteer,
                same: dict | None = None) -> dict[int, dict]:
    """개시한 해부터 올해까지 연도별 화면 데이터."""
    return {y: build_site_data(articles, start, updated, gaz, y, same) for y in range(start.year, updated.year + 1)}


def write_site(sites: dict[int, dict]) -> None:
    """연도별 data/news-YYYY.js, 올해 것을 data/news.js로도, 연도 목록 data/years.js.
    지난해 파일도 매번 다시 쓴다(새해 첫날 보도된 12월 31일 피해 등이 지난해로 들어간다)."""
    DATA.mkdir(parents=True, exist_ok=True)
    head = '// 자동 생성(collector/run.py). 직접 고치지 마세요.\n'
    for y, site in sites.items():
        body = json.dumps(site, ensure_ascii=False, separators=(',', ':'))
        (DATA / f'news-{y}.js').write_text(head + 'window.CLIMATE_NEWS = ' + body + ';\n', encoding='utf-8')
        # 이듬해 화면에서 '지난해 선 그래프'로 쓰는 월별 요약(시군구·유형·월별 피해 발생일 수). 연도 파일보다 훨씬 작다.
        cnt = Counter((e['code'], e['hz'], e['m']) for e in site['events'])
        # 유형 ''행은 유형 구분 없이 센 날짜 수('전체' 선 그래프용: 같은 날 대설·강풍이 겹쳐도 하루)
        cnt.update(Counter((c, '', m) for c, m, _ in {(e['code'], e['m'], e['d']) for e in site['events']}))
        monthly = {'through': site['through'], 'rows': [[c, h, m, n] for (c, h, m), n in sorted(cnt.items())],
                   # 날짜별(시군구, 유형, 월*100+일): 이듬해 화면의 '작년 같은 기간' 숫자용. 기사 내용은 넣지 않는다
                   'days': [[c, h, md] for c, h, md in sorted({(e['code'], e['hz'], e['m'] * 100 + e['d']) for e in site['events']})]}
        (DATA / f'monthly-{y}.js').write_text(
            head + 'window.CLIMATE_MONTHLY = window.CLIMATE_MONTHLY || {};\n'
            + f'window.CLIMATE_MONTHLY[{y}] = ' + json.dumps(monthly, ensure_ascii=False, separators=(',', ':')) + ';\n', encoding='utf-8')
    cur = max(sites)
    (DATA / 'news.js').write_text((DATA / f'news-{cur}.js').read_text(encoding='utf-8'), encoding='utf-8')
    (DATA / 'years.js').write_text(head + f'window.CLIMATE_YEARS = {json.dumps(sorted(sites))};\n', encoding='utf-8')
    try:   # 동네별 소개 페이지와 sitemap(검색·공유용). 실패해도 수집은 그대로 간다
        from collector import region_pages
        if (DATA.parent / 'korea-sigungu.js').exists():
            region_pages.build(DATA.parent)
    except Exception as ex:  # noqa: BLE001
        logging.warning('동네 페이지를 만들지 못함: %s', ex)


# ── 실행 ──
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--rules-only', action='store_true', help='LLM 없이(시험용, 상태를 저장하지 않음)')
    ap.add_argument('--max-llm', type=int, default=int(os.environ.get('MAX_LLM_CALLS', '1000')),
                    help='실행당 LLM 호출 상한(설계서: 일일 판정 상한)')
    ap.add_argument('--max-same', type=int, default=int(os.environ.get('MAX_SAME_CALLS', '2000')),
                    help='실행당 같은 사건 판정 호출 상한')
    ap.add_argument('--dry-run', action='store_true', help='파일을 쓰지 않음')
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(message)s')

    cid, secret = os.environ.get('NAVER_HUB_CLIENT_ID'), os.environ.get('NAVER_HUB_CLIENT_SECRET')
    if not cid or not secret:
        log.error('NAVER_HUB_CLIENT_ID / NAVER_HUB_CLIENT_SECRET 환경변수가 없습니다.')
        return 2
    client = None
    if not args.rules_only:
        if not os.environ.get('ANTHROPIC_API_KEY'):
            log.error('ANTHROPIC_API_KEY 환경변수가 없습니다(시험이면 --rules-only).')
            return 2
        import anthropic
        client = anthropic.Anthropic()

    now = datetime.now(KST)
    until = window_end(now)
    state = load_json(STATE, {'checkpoint': DEFAULT_START, 'start': DEFAULT_START, 'seen': {}})
    since = datetime.fromisoformat(state['checkpoint'])
    gaz = Gazetteer()

    items: dict[str, dict] = {}
    for q in QUERIES:
        try:
            got = fetch_query(q, since, until, cid, secret)
        except urllib.error.HTTPError as e:
            log.error('네이버 API 오류 %s (%s): 키가 맞는지 확인하세요. 상태는 저장하지 않습니다.', e.code, q)
            return 1
        log.info('%s: %d건', q, len(got))
        for it in got:
            link = it.get('originallink') or it.get('link')
            k = key_of(link)
            if k not in state['seen'] and k not in items:
                items[k] = it
    todo = sorted(items.items(), key=lambda kv: parsedate_to_datetime(kv[1]['pubDate']))
    log.info('새 기사 %d건 (%s ~ %s)', len(todo), since.isoformat(), until.isoformat())

    articles = load_json(DATA / 'articles.json', [])
    llm_calls = 0
    done_until = until                       # 여기까지는 모두 처리했다(구간 끝)
    n_damage = 0
    llm_failed = False
    for k, it in todo:
        pub = parsedate_to_datetime(it['pubDate'])
        if client is not None and llm_calls >= args.max_llm:
            log.warning('LLM 상한 %d회 도달: %s 이후 기사는 다음 실행으로', args.max_llm, pub.isoformat())
            done_until = pub
            break
        j = classify(it, gaz, client=client)
        if j.rule_verdict != 'reject' and client is not None:
            llm_calls += 1
            if j.method == 'rules-fallback':
                log.warning('LLM 판정 실패: %s 이후 기사는 다음 실행으로', pub.isoformat())
                llm_failed = True
                done_until = pub
                break
        state['seen'][k] = pub.date().isoformat()
        if j.actual_damage:
            n_damage += 1
            articles.append({'id': k, 'title': j.title, 'link': j.link, 'press': press_of(j.link),
                             'published': j.published, 'published_at': pub.isoformat(), 'date': j.event_date,
                             'codes': j.region_codes, 'sidos': j.province_sidos, 'hazards': j.hazard_types,
                             'summary': j.summary, 'method': j.method, 'query': it.get('_query')})
    log.info('LLM %d회 · 실제 피해 %d건 · 누적 %d건', llm_calls, n_damage, len(articles))

    cutoff = (now - timedelta(days=SEEN_KEEP_DAYS)).date().isoformat()
    state['seen'] = {k: d for k, d in state['seen'].items() if d >= cutoff}
    # 다 처리했으면 구간 끝(당일 06:00)이 다음 실행의 시작. 중간에 멈췄으면 멈춘 기사부터 다시.
    state['checkpoint'] = max(since, done_until if done_until == until else done_until - timedelta(minutes=1)).isoformat()
    state['last_run'] = now.isoformat(timespec='seconds')

    # 같은 시군구·유형으로 하루이틀 뒤 다시 잡힌 기사가 같은 사건의 후속 보도인지 판정(새 쌍만)
    same = load_json(SAME, {})
    same_event.judge_new_pairs(articles, same, client, gaz, args.max_same)
    site = build_sites(articles, datetime.fromisoformat(state['start']), datetime.fromisoformat(state['checkpoint']), gaz, same)
    if args.dry_run or args.rules_only:
        cur = site[max(site)]
        log.info('시험 실행: 파일을 쓰지 않음 (사건 %d건, 시도 단위 %d건)', len(cur['events']), len(cur['province']))
        if args.rules_only and not args.dry_run:
            write_site(site)   # 화면 확인용으로만 news.js를 씀(상태·누적 파일은 안 씀)
            write_today(DATA, build_today(site[max(site)], gaz))
        return 0
    save_json(DATA / 'articles.json', articles)
    save_json(STATE, state)
    save_json(SAME, same)
    write_site(site)
    # 지도 아래 '오늘 우리동네 기후 재해 피해는?' 상자(하루 1번 호출, 코드로 사실 확인)
    write_today(DATA, build_today(site[max(site)], gaz, client=client))
    if llm_failed:
        # 진행 상태는 저장했지만 Actions에 실패로 표시해 알림을 받게 한다(크레딧 부족·키 오류 등).
        log.error('LLM 판정이 실패해 중단했습니다. 위 오류를 확인하세요.')
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
