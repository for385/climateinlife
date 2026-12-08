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


def _mentioned(gaz: Gazetteer, code: str, text: str) -> bool:
    """LLM이 지어낸 지역을 막는다: 그 시군구 이름(또는 '시·군'을 뗀 이름)이 글에 있어야 한다."""
    name = gaz.regions[code].name
    return name in text or (name[-1] in '시군' and len(name) > 2 and name[:-1] in text) or \
        any(n in text for n, cs in gaz.by_name.items() if code in cs and len(n) >= 2)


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
                if code and _mentioned(gaz, code, text):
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
    damage = lj.actual_damage and bool(codes or sidos) and bool(lj.hazard_types)
    return Judgment(method='llm', actual_damage=damage,
                    region_codes=codes if damage else [], province_sidos=sidos if damage else [],
                    hazard_types=lj.hazard_types if damage else [],
                    event_date=_event_date(lj.event_date, published) if damage else None,
                    summary=lj.summary if damage else None, reasons=reasons, model=lj.model, **base)
