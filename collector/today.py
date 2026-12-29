"""'오늘 우리동네 기후 재해 피해는?' 상자: 지난 24시간에 새로 확인된 피해 사건을 기사 톤으로 3~4항목 요약한다.

- Claude 호출은 하루 1번. 입력은 새 사건의 지역·유형·한 줄 요약·기사 제목뿐이다(기사 본문 설명은 저장하지 않으므로 쓰지 않는다).
- 화면에 나가기 전에 코드로 사실을 확인한다. 하나라도 걸리면 그 항목을 뺀다.
  1) 숫자: 모든 숫자(+단위)가 그 항목이 근거로 든 사건의 기사 제목에 그대로 있어야 한다. 기사마다 다르면 범위(42.5~46.8㎝)로 쓴다.
  2) 지역: 본문·제목에 나온 시군구·시도 이름이 근거 사건의 지역이어야 한다.
  3) 무거운 낱말(사망·실종·이재민 등)은 근거 제목에 같은 뜻의 낱말이 있을 때만 쓴다.
  4) 유형: 근거 사건의 유형이어야 하고, 계절에 맞지 않으면(겨울 호우 등) 유형 표시를 뺀다.
  5) 길이, 제목 문장 베끼기.
- 다 빠지거나 호출이 실패하면 데이터만으로 만든 문장(유형·지역 나열)을 쓴다. 출처(언론사·링크)는 화면에 내지 않는다.
"""
from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from datetime import datetime

from .gazetteer import Gazetteer
from .rules import HAZARDS

log = logging.getLogger(__name__)

MAX_ITEMS = 4
MAX_HEAD = 34
MAX_BODY = 120

SYSTEM = """당신은 한국 기후재난 지도의 편집자입니다. 지난 24시간 동안 새로 확인된 기후 재해 피해 사건 목록을 받아, 지도 옆 작은 상자에 실을 짧은 뉴스 요약을 씁니다.

## 쓰는 법
- 항목은 최대 4개. 피해가 크거나 여러 지역에 걸친 것부터. 같은 일을 다룬 사건은 한 항목으로 묶습니다.
- 항목마다 headline(34자 이내 기사 제목 투, 명사형 또는 '…' 사용 가능)과 body(1~2문장, 120자 이내, '~했다/~됐다/~이어졌다' 같은 기사 문체)를 씁니다.
- event_ids에는 그 항목의 근거가 된 사건 id를 모두 넣습니다. hazard에는 근거 사건의 유형 중 대표 하나를 넣습니다. 눈길·빙판길 사고처럼 눈 때문에 생긴 피해는 근거에 대설이 있으면 대설로 넣습니다.

## 반드시 지킬 것 (어기면 그 항목은 자동으로 버려집니다)
- 숫자는 근거 사건의 '기사 제목'에 있는 숫자와 단위만 그대로 씁니다. 계산·합산·반올림·추정하지 않습니다. 제목마다 숫자가 다르면 "42.5~46.8㎝"처럼 범위로 씁니다.
- 날짜 숫자(12월 26일, 지난 25일 등)와 지역 개수(3개 시군구 등)는 쓰지 않습니다. 날짜는 상자 위에 따로 나옵니다.
- 지역 이름은 근거 사건의 지역만 씁니다. 다른 시군구를 덧붙이지 않습니다.
- 사망·숨짐·실종·이재민·중상 같은 낱말은 근거 제목에 그런 표현이 있을 때만 씁니다. 피해를 부풀리지 않습니다.
- 기사 제목 문장을 그대로 옮기지 않고 새로 씁니다. 언론사 이름은 쓰지 않습니다.
- 사건 목록에 없는 사실(원인 분석, 전망, 당부)을 지어내지 않습니다."""

SCHEMA = {
    'type': 'object',
    'properties': {
        'items': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'hazard': {'type': 'string', 'enum': HAZARDS},
                    'headline': {'type': 'string'},
                    'body': {'type': 'string'},
                    'event_ids': {'type': 'array', 'items': {'type': 'string'}},
                },
                'required': ['hazard', 'headline', 'body', 'event_ids'],
                'additionalProperties': False,
            },
        },
    },
    'required': ['items'],
    'additionalProperties': False,
}

# 계절에 맞지 않는 유형(월): 이런 달에 나오면 오분류일 수 있어 유형 표시를 뺀다.
# 눈 때문에 생긴 피해(눈길 사고, 빙판길 등)는 강풍·한파와 함께 잡혀도 대설 꼬리표를 먼저 단다(근거 사건에 대설이 있을 때만)
SNOW_RE = re.compile(r'눈길|빙판|폭설|대설|눈폭탄|눈\s*폭탄|적설|제설|설해|눈\s*(?:무게|더미|쌓|내려|덮)')
OFF_SEASON = {'호우': {12, 1, 2}, '대설': {5, 6, 7, 8, 9, 10}, '한파': {5, 6, 7, 8, 9}, '폭염': {11, 12, 1, 2, 3}, '태풍': {12, 1, 2, 3, 4}}
# 무거운 낱말 → 근거 제목에 있어야 하는 같은 뜻의 낱말
SEVERE = [
    (r'사망|숨지|숨졌|숨진|숨져|목숨|사상자', r'사망|숨지|숨졌|숨진|숨져|목숨|사상|사망자'),
    (r'실종', r'실종'),
    (r'이재민', r'이재민'),
    (r'중상|위독|심정지|의식불명', r'중상|위독|심정지|의식불명|중태'),
    (r'부상|다쳐|다친|다쳤', r'부상|다쳐|다친|다쳤|중상|경상|사상'),
]
# 권역 이름 → 시도 코드
MACRO = {'호남': ['24', '35', '36'], '영남': ['21', '22', '26', '37', '38'], '충청': ['25', '29', '33', '34'],
         '수도권': ['11', '23', '31'], '영동': ['32'], '영서': ['32'], '전라': ['24', '35', '36'], '경상': ['21', '22', '26', '37', '38'],
         '전남광주': ['24', '36'], '대구경북': ['22', '37']}

UNIT = r'(?:㎝|cm|센티미터?|㎜|mm|밀리미터?|m|미터|㎞|km|명|건|채|척|대|곳|가구|세대|마리|그루|동|개|ha|헥타르|㏊|억\s?원|만\s?원|천\s?원|원|%|도|℃|배|톤|t|시간|일)?'
NUM = r'\d+(?:[.,]\d+)*'
NUM_RE = re.compile(rf'({NUM})(?:\s*[~∼～\-]\s*({NUM}))?\s*({UNIT})')
DATE_RE = re.compile(rf'{NUM}\s*(?:월|일)(?![기간])')


def _norm(s: str) -> str:
    return re.sub(r'\s+', '', s).replace(',', '').replace('cm', '㎝').replace('mm', '㎜').replace('km', '㎞')


def new_events(site: dict, gaz: Gazetteer) -> list[dict]:
    """화면 데이터에서 new 표시가 붙은 사건(지난 24시간에 처음 보도)만 모아 id를 붙인다."""
    out = []
    for i, e in enumerate(x for x in site['events'] if x.get('new')):
        r = gaz.regions.get(e['code'])
        out.append({'id': f'e{i}', 'code': e['code'], 'sido': r.sido if r else '', 'sigungu': r.name if r else '',
                    'sidoShort': r.sido_short if r else '', 'hz': e['hz'], 'm': e['m'], 'd': e['d'],
                    'summary': e['summary'], 'titles': list(dict.fromkeys(a['title'] for a in e['articles']))})
    return out


def user_message(evs: list[dict], updated: str) -> str:
    lines = [f'기준 시각: {updated} (이 시각 직전 24시간에 새로 확인된 사건)', '']
    for e in evs:
        lines.append(f"[{e['id']}] {e['sido']} {e['sigungu']} · {e['hz']} · 피해일 {e['m']}/{e['d']} · 요약: {e['summary']}")
        for t in e['titles'][:4]:
            lines.append(f'    제목: {t}')
    return '\n'.join(lines)


def build_params(evs: list[dict], updated: str, model: str) -> dict:
    return {
        'model': model, 'max_tokens': 2048, 'system': SYSTEM,
        'output_config': {'effort': 'low', 'format': {'type': 'json_schema', 'schema': SCHEMA}},
        'messages': [{'role': 'user', 'content': user_message(evs, updated)}],
    }


def check_item(it: dict, evs_by_id: dict[str, dict], gaz: Gazetteer, month: int) -> tuple[dict | None, str]:
    """코드 사실 확인. 통과하면 (화면용 항목, ''), 아니면 (None, 이유)."""
    ids = [i for i in it.get('event_ids', []) if i in evs_by_id]
    if not ids or len(ids) != len(it.get('event_ids', [])):
        return None, '근거 사건 id가 없거나 틀림'
    cited = [evs_by_id[i] for i in ids]
    head, body = (it.get('headline') or '').strip(), (it.get('body') or '').strip()
    if not head or not body or len(head) > MAX_HEAD or len(body) > MAX_BODY:
        return None, f'길이 초과(제목 {len(head)}자, 본문 {len(body)}자)'
    text = head + ' ' + body
    titles = [t for e in cited for t in e['titles']]
    tnorm = _norm(' '.join(titles))
    # 1) 날짜·개수 숫자는 쓰지 않는다
    if DATE_RE.search(text) or re.search(r'\d+\s*개\s*(?:시|군|구|시군구|지역|시도)', text):
        return None, '날짜나 지역 개수 숫자를 씀'
    # 2) 숫자+단위가 근거 제목에 있어야 한다
    for m in NUM_RE.finditer(text):
        a, b, unit = m.group(1), m.group(2), _norm(m.group(3) or '')
        for n in (a, b) if b else (a,):
            n = n.replace(',', '')
            if unit:
                if not re.search(re.escape(n) + r'\s*' + re.escape(unit), tnorm):
                    return None, f'제목에 없는 숫자: {n}{unit}'
            elif not re.search(rf'(?<![\d.]){re.escape(n)}(?![\d.])', tnorm):
                return None, f'제목에 없는 숫자: {n}'
    # 3) 지역
    codes = {e['code'] for e in cited}
    sidos = {c[:2] for c in codes}
    for m in gaz._name_re.finditer(text):
        if not set(gaz.by_name[m.group(1)]) & codes:
            return None, f'근거에 없는 지역: {m.group(1)}'
    for m in gaz._sido_re.finditer(text):
        if not set(gaz._sido_names[m.group(1)].split('+')) & sidos:
            return None, f'근거에 없는 시도: {m.group(1)}'
    for nm, cs in MACRO.items():
        if nm in text and not set(cs) & sidos:
            return None, f'근거에 없는 권역: {nm}'
    # 4) 무거운 낱말
    for pat, need in SEVERE:
        if re.search(pat, text) and not re.search(need, ' '.join(titles)):
            return None, f'근거 제목에 없는 표현: {re.search(pat, text).group(0)}'
    # 5) 제목 베끼기(공백 빼고 18자 이상 같은 구간)
    nt = _norm(text)
    for t in titles:
        tt = _norm(t)
        if any(tt[i:i + 18] in nt for i in range(0, max(0, len(tt) - 17))):
            return None, '기사 제목을 그대로 옮김'
    # 6) 유형
    hz = it.get('hazard')
    cited_hz = {e['hz'] for e in cited}
    if hz not in cited_hz:
        hz = cited[0]['hz']
    if hz != '대설' and '대설' in cited_hz and SNOW_RE.search(head + ' ' + body):
        hz = '대설'
    if month in OFF_SEASON.get(hz, set()):
        hz = None
    return {'hz': hz, 'title': head, 'body': body, 'codes': sorted(codes)}, ''


def fallback_items(evs: list[dict], gaz: Gazetteer, month: int) -> list[dict]:
    """데이터만으로 만든 문장(호출 실패·항목이 다 빠졌을 때). 유형별로 지역을 나열한다."""
    by = defaultdict(list)
    for e in evs:
        if e['code'] not in [x['code'] for x in by[e['hz']]]:
            by[e['hz']].append(e)
    out = []
    for hz, es in sorted(by.items(), key=lambda kv: -len(kv[1]))[:MAX_ITEMS]:
        off = month in OFF_SEASON.get(hz, set())
        names = [f"{e['sidoShort']} {e['sigungu']}" for e in es]
        where = ', '.join(names[:4]) + (f' 등 {len(names)}곳' if len(names) > 4 else '')
        # 숫자는 지역 수만 쓴다(데이터에서 센 값). 사건 요약의 숫자는 다른 지역 이야기일 수 있어 옮기지 않는다.
        out.append({'hz': None if off else hz, 'title': f"{'기상 피해' if off else '피해'} {len(names)}곳 새로 확인",
                    'body': f'{where}에서 피해 보도가 새로 나왔다.', 'codes': sorted({e['code'] for e in es})})
    return out


def build_today(site: dict, gaz: Gazetteer, client=None, model: str | None = None) -> dict:
    """화면 데이터(window.CLIMATE_TODAY). client가 없으면 데이터만으로 만든다."""
    updated = site['updated']
    month = datetime.strptime(updated, '%Y-%m-%d %H:%M').month
    evs = [] if site.get('final') else new_events(site, gaz)
    out = {'updated': updated, 'nEvents': len(evs), 'items': [], 'method': 'none'}
    if not evs:
        return out
    items, dropped = [], []
    if client is not None:
        from .llm_judge import DEFAULT_MODEL
        try:
            msg = client.messages.create(**build_params(evs, updated, model or DEFAULT_MODEL))
            text = next((b.text for b in msg.content if b.type == 'text'), None) if msg.stop_reason == 'end_turn' else None
            raw = json.loads(text)['items'] if text else []
        except Exception as e:     # 요약은 덤이다. 실패해도 수집은 성공으로 둔다.
            log.warning('오늘 요약 호출 실패: %s', e)
            raw = []
        by_id = {e['id']: e for e in evs}
        for it in raw[:MAX_ITEMS + 2]:
            ok, why = check_item(it, by_id, gaz, month)
            if ok:
                items.append(ok)
            else:
                dropped.append(why)
                log.info('오늘 요약 항목 뺌(%s): %s', why, it.get('headline'))
        items = items[:MAX_ITEMS]
    if items:
        out.update(items=items, method='llm')
    else:
        out.update(items=fallback_items(evs, gaz, month), method='data')
    log.info('오늘 요약: 새 사건 %d건 → 항목 %d개(%s), 뺀 항목 %d개', len(evs), len(out['items']), out['method'], len(dropped))
    return out


def write_today(data_dir, today: dict) -> None:
    head = '// 자동 생성(collector/today.py). 직접 고치지 마세요.\n'
    (data_dir / 'today.js').write_text(head + 'window.CLIMATE_TODAY = ' + json.dumps(today, ensure_ascii=False, separators=(',', ':')) + ';\n', encoding='utf-8')
