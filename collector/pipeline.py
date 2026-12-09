"""기사 1건 판정: 규칙 → (있으면) LLM → 사후 검증.

결과(Judgment)는 설계서 7장의 news_judgments 한 줄에 해당한다.
- region_codes: 지도·시군구 집계에 들어갈 기초지자체 코드
- province_sidos: 시군구를 특정하지 않은 시도 단위 보도(지도에는 넣지 않음)
"""
from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime

from . import llm_judge, rules
from .gazetteer import Gazetteer

MAX_EVENT_AGE_DAYS = 30   # 피해일이 발행일보다 이만큼 넘게 앞서면 믿지 않고 발행일을 쓴다


@dataclass
class Judgment:
    link: str
    title: str
    published: str                        # 발행일 YYYY-MM-DD
    method: str                           # 'rules' | 'llm' | 'rules-fallback'(LLM 실패)
    actual_damage: bool
    region_codes: list[str] = field(default_factory=list)
    province_sidos: list[str] = field(default_factory=list)
    hazard_types: list[str] = field(default_factory=list)
    event_date: str | None = None         # 집계에 쓸 날짜(피해일, 없으면 발행일)
    summary: str | None = None
    rule_verdict: str = ''
    rule_score: int = 0
    reasons: list[str] = field(default_factory=list)
    model: str = ''

    def to_dict(self) -> dict:
        return asdict(self)


def clean(s: str) -> str:
    """네이버 API의 <b> 태그와 HTML 엔티티를 지운다."""
    return html.unescape(re.sub(r'<[^>]+>', '', s or '')).strip()


def pub_date(item: dict) -> date:
    return parsedate_to_datetime(item['pubDate']).date()


def _event_date(raw: str | None, published: date) -> str:
    try:
        d = datetime.strptime(raw or '', '%Y-%m-%d').date()
    except ValueError:
        return published.isoformat()
    if d > published or published - d > timedelta(days=MAX_EVENT_AGE_DAYS):
        return published.isoformat()
    return d.isoformat()


def _named(name: str, text: str) -> bool:
    """원문에 그 시군구 이름이 있나. '강화군'은 '강화'로도 인정한다(규칙에서는 '단속 강화'와 겹쳐 짧은 이름을 안 쓰지만,
    LLM이 문맥으로 강화군이라고 고른 경우에는 원문에 '강화'가 지명 꼴로 있으면 받아들인다). '남원읍'처럼 뒤에 읍·면이 붙으면 다른 시군의 읍면이라 세지 않는다."""
    if name in text:
        return True
    stem = name[:-1]
    return name[-1] in '시군' and len(stem) >= 2 and re.search(rf'(?<![가-힣]){re.escape(stem)}(?![읍면])', text) is not None


def classify(item: dict, gaz: Gazetteer, client=None, strict: bool = False,
             model: str = llm_judge.DEFAULT_MODEL) -> Judgment:
    """item: 네이버 뉴스 검색 API의 항목 하나(title, description, pubDate, originallink, link).
    client가 없으면 규칙만으로 판정한다(likely만 실제 피해)."""
    title, desc = clean(item['title']), clean(item['description'])
    published = pub_date(item)
    link = item.get('originallink') or item.get('link', '')
    rr = rules.judge(title, desc, gaz, strict=strict)
    base = dict(link=link, title=title, published=published.isoformat(),
                rule_verdict=rr.verdict, rule_score=rr.score, reasons=list(rr.reasons))

    if rr.verdict == 'reject':
        return Judgment(method='rules', actual_damage=False, **base)

    lj = None
    if client is not None:
        lj = llm_judge.judge(client, title, desc, item['pubDate'], model=model)

    if lj is None:
        # LLM 없음(또는 실패): 규칙이 확신한 기사만 센다. 요약은 비워 두고 나중에 다시 판정한다.
        ok = rr.verdict == 'likely'
        return Judgment(method='rules' if client is None else 'rules-fallback', actual_damage=ok,
                        region_codes=rr.region_codes if ok else [],
                        province_sidos=rr.sido_codes if ok and rr.sido_only else [],
                        hazard_types=rr.hazards if ok else [],
                        event_date=published.isoformat() if ok else None, **base)

    text = f'{title}\n{desc}'
    codes: list[str] = []
    sidos: list[str] = []
    dropped: list[str] = []
    if lj.actual_damage:
        for r in lj.regions:
            if r.get('sigungu'):
                code = gaz.resolve(r.get('sido'), r['sigungu'])
                if code and (code in rr.region_codes or _named(gaz.regions[code].name, text)):
                    if code not in codes:
                        codes.append(code)
                else:
                    dropped.append(f"{r.get('sido')} {r['sigungu']}")
            else:
                sc = gaz.sido_code(r.get('sido'))
                if sc and sc not in sidos:
                    sidos.append(sc)
    # 시군구가 하나라도 확정되면 같은 시도의 시도 단위 항목은 뺀다.
    sidos = [s for s in sidos if not any(c.startswith(s) for c in codes)]
    reasons = base.pop('reasons') + [f'LLM: {lj.evidence}'] + [f'지역 확정 못함: {d}' for d in dropped]
    # 재해 유형 교차 확인: 글에 그 재해 낱말이 있는 유형만 남긴다(우박 기사를 '한파'로 고르는 오류 방지).
    hazards = [h for h in lj.hazard_types if h in rr.hazards]
    if lj.hazard_types and not hazards:
        hazards = rr.hazards[:1]
    dropped_hz = [h for h in lj.hazard_types if h not in hazards]
    if dropped_hz:
        reasons.append('유형 뺌(글에 낱말 없음): ' + ','.join(dropped_hz))
    damage = lj.actual_damage and bool(codes or sidos) and bool(hazards)
    return Judgment(method='llm', actual_damage=damage,
                    region_codes=codes if damage else [], province_sidos=sidos if damage else [],
                    hazard_types=hazards if damage else [],
                    event_date=_event_date(lj.event_date, published) if damage else None,
                    summary=lj.summary if damage else None, reasons=reasons, model=lj.model, **base)
