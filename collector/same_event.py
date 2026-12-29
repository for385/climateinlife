"""같은 사건 판정: 같은 시군구·같은 유형으로 1~2일 차이 나는 두 날짜의 기사가 한 사건의 후속 보도인지 Claude에 묻는다.

후속 보도면 화면 데이터에서 앞선 날짜로 합친다(피해 발생일을 두 번 세지 않게).
판정은 collector/state/same_event.json에 쌓아 두고, 기사 묶음이 바뀐 쌍만 새로 묻는다.
기사 요약문(description)은 저장하지 않으므로 제목과 LLM 한 줄 요약만 보낸다.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import anthropic

log = logging.getLogger(__name__)

MODEL = os.environ.get('CLIMATE_LLM_MODEL', 'claude-haiku-5-5')
MAX_GAP_DAYS = 2
MAX_ARTS = 6          # 한쪽에서 보내는 기사 수 상한
WORKERS = 8

SYSTEM = """당신은 한국 기후재난 지도의 중복 정리 담당자입니다.
같은 시·군·구, 같은 재해 유형으로 서로 다른 날짜(A, B)에 기록된 기사 묶음을 받습니다. 날짜는 기사에서 추정한 피해 발생일입니다.
두 묶음이 **같은 피해 사건**을 다루는지 판정해 JSON으로만 답합니다.

same=true: B가 A와 같은 피해(같은 사고·같은 침수·같은 산불·같은 고립 등)를 하루이틀 늦게 다시 보도한 것. 피해 집계 갱신, 복구 소식, 현장 점검, 날짜를 잘못 잡은 후속 보도도 같은 사건입니다.
same=false: B에 새로운 피해가 있는 경우. 예: 다음 날 다시 내린 눈·비로 새로 생긴 고립·사고, 다른 장소의 다른 사고, 날마다 새로 생긴 온열질환자·동파 신고, 이어지는 폭염·한파로 날마다 새 피해가 생긴 경우, 새로 번진 산불.
확실하지 않으면 false입니다.

reason: 판단 근거를 20자 안팎으로(내부 확인용)."""

SCHEMA = {
    'type': 'object',
    'properties': {'same': {'type': 'boolean'}, 'reason': {'type': 'string'}},
    'required': ['same', 'reason'],
    'additionalProperties': False,
}


def _groups(articles: list[dict]) -> dict[tuple, list[dict]]:
    """run.build_site_data와 같은 사건 키: (시군구, 날짜, 유형)."""
    g: dict[tuple, list[dict]] = defaultdict(list)
    for a in sorted(articles, key=lambda a: a['published_at']):
        for code in a['codes']:
            for hz in a['hazards']:
                g[(code, a['date'], hz)].append(a)
    return g


def pair_key(hz: str, da: str, db: str, arts_a: list[dict], arts_b: list[dict]) -> str:
    """기사 묶음이 같으면 시군구가 달라도 같은 키(여러 시군구에 걸친 기사는 한 번만 묻는다)."""
    ids = lambda arts: ','.join(sorted(a['id'] for a in arts))
    raw = '|'.join([hz, da, db, ids(arts_a), ids(arts_b)])
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def candidate_pairs(articles: list[dict]) -> list[dict]:
    """같은 시군구·유형으로 1~2일 차이 나는 날짜 쌍."""
    by: dict[tuple, list[tuple[str, list[dict]]]] = defaultdict(list)
    for (code, d, hz), arts in _groups(articles).items():
        by[(code, hz)].append((d, arts))
    out = []
    for (code, hz), days in by.items():
        days.sort(key=lambda x: x[0])
        for i, (da, aa) in enumerate(days):
            for db, ab in days[i + 1:]:
                gap = (date.fromisoformat(db) - date.fromisoformat(da)).days
                if gap > MAX_GAP_DAYS:
                    break
                out.append({'code': code, 'hz': hz, 'a': da, 'b': db,
                            'key': pair_key(hz, da, db, aa, ab), 'arts_a': aa, 'arts_b': ab})
    return out


def _side(label: str, d: str, arts: list[dict]) -> str:
    lines = [f'[{label}] 피해일 {d}, 기사 {len(arts)}건']
    for a in arts[:MAX_ARTS]:
        s = f" / 요약: {a['summary']}" if a.get('summary') else ''
        lines.append(f"- ({a['published'][:10]} 발행) {a['title']}{s}")
    return '\n'.join(lines)


def user_message(p: dict, region: str) -> str:
    return (f'지역: {region}\n유형: {p["hz"]}\n\n' + _side('A', p['a'], p['arts_a'])
            + '\n\n' + _side('B', p['b'], p['arts_b']))


def build_params(p: dict, region: str, model: str = MODEL) -> dict:
    return {
        'model': model,
        'max_tokens': 1024,
        'system': SYSTEM,
        'output_config': {'effort': 'low', 'format': {'type': 'json_schema', 'schema': SCHEMA}},
        'messages': [{'role': 'user', 'content': user_message(p, region)}],
    }


def judge_pair(client, p: dict, region: str) -> dict | None:
    try:
        m = client.messages.create(**build_params(p, region))
    except anthropic.RateLimitError:
        log.warning('같은 사건 판정: rate limited')
        return None
    except anthropic.APIStatusError as e:
        log.error('같은 사건 판정 API 오류 %s: %s', e.status_code, e.message)
        return None
    except anthropic.APIConnectionError:
        log.error('같은 사건 판정 연결 오류')
        return None
    if m.stop_reason in ('refusal', 'max_tokens'):
        return None
    text = next((b.text for b in m.content if b.type == 'text'), None)
    if text is None:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    u = getattr(m, 'usage', None)
    return {'same': bool(data['same']), 'reason': data.get('reason', ''),
            'in': getattr(u, 'input_tokens', 0) or 0, 'out': getattr(u, 'output_tokens', 0) or 0}


def judge_new_pairs(articles: list[dict], cache: dict, client, gaz, max_calls: int) -> int:
    """캐시에 없는 쌍만 묻고 cache에 {key: {same, reason, a, b, hz}}를 더한다. 호출 수를 돌려준다."""
    todo, seen = [], set()
    for p in candidate_pairs(articles):
        if p['key'] in cache or p['key'] in seen:
            continue
        seen.add(p['key'])
        todo.append(p)
    if not todo or client is None:
        if todo:
            log.info('같은 사건 판정 대기 %d쌍(LLM 없음)', len(todo))
        return 0
    todo = todo[:max_calls]
    names = {c: f'{r.sido_short} {r.name}' for c, r in gaz.regions.items()} if gaz is not None else {}
    with ThreadPoolExecutor(WORKERS) as ex:
        results = list(ex.map(lambda p: judge_pair(client, p, names.get(p['code'], p['code'])), todo))
    tin = tout = n_same = 0
    for p, r in zip(todo, results):
        if r is None:
            continue
        tin += r['in']
        tout += r['out']
        n_same += r['same']
        cache[p['key']] = {'same': r['same'], 'reason': r['reason'], 'hz': p['hz'], 'a': p['a'], 'b': p['b']}
    log.info('같은 사건 판정 %d쌍(같은 사건 %d) · 입력 %d · 출력 %d 토큰', len(todo), n_same, tin, tout)
    return len(todo)


def merge_map(articles: list[dict], cache: dict) -> dict[tuple, str]:
    """(시군구, 날짜, 유형) → 합쳐 넣을 가장 앞선 날짜. 같은 사건으로 판정된 쌍만 잇는다."""
    parent: dict[tuple, tuple] = {}

    def find(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x

    for p in candidate_pairs(articles):
        v = cache.get(p['key'])
        if v and v.get('same'):
            ka, kb = (p['code'], p['a'], p['hz']), (p['code'], p['b'], p['hz'])
            ra, rb = find(ka), find(kb)
            if ra != rb:
                lo, hi = sorted([ra, rb], key=lambda k: k[1])
                parent[hi] = lo
    return {k: find(k)[1] for k in parent}
