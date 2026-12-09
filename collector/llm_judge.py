"""2차 LLM 판정: 규칙을 통과한 기사의 제목·요약을 Claude에 보내 JSON으로 받는다.

받는 것: 피해가 난 지역, 재해 유형, 실제 피해 보도인지, 피해 발생일, 시민용 한 줄 요약.
API 키는 코드에 두지 않는다. 서버 환경변수 ANTHROPIC_API_KEY(또는 `ant auth login`)로 읽는다.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field

import anthropic

from .rules import HAZARDS

log = logging.getLogger(__name__)

DEFAULT_MODEL = os.environ.get('CLIMATE_LLM_MODEL', 'claude-haiku-5-5')   # 설계서: 경량 모델, 최소 비용
# 서버 측 거절 대체(fallbacks)를 받는 모델. Haiku는 받지 않으므로 거절되면 규칙 판정으로 돌아간다.
FALLBACK_MODELS = ('claude-opus-5-5', 'claude-sonnet-5-5', 'claude-fable-5-2', 'claude-opus-5')
EFFORT = os.environ.get('CLIMATE_LLM_EFFORT', 'low')

SYSTEM = """당신은 한국 기후재난 지도의 기사 분류 담당자입니다. 네이버 뉴스 검색 결과(제목, 요약, 발행일시)를 읽고 정해진 JSON으로만 답합니다.

## actual_damage (가장 중요)
true: 국내에서 기상·기후 재해로 **실제로 일어난 피해**를 보도하는 기사. 피해는 발행일 기준 대략 14일 안에 일어난 것이어야 합니다.
  피해의 예: 사망·부상·실종, 침수, 붕괴·파손·유실, 정전·단수, 고립·대피, 산불 발생과 산림 소실, 농작물·가축 피해, 온열질환·한랭질환 발생, 동파, 도로·뱃길 통제로 인한 피해.
  막 일어난 피해의 현장 점검·응급복구·피해 집계 기사도 true입니다.
false:
  - 예보·특보·전망·우려·"대비하세요" 기사 (피해가 아직 없음)
  - 예방·점검·대책·상황실 운영·훈련·교육 기사
  - 예산·국비 확보·정비사업·보험·조례·수상·성금·기부·봉사 기사
  - 오래전(대략 14일보다 전) 피해의 복구비 지급·후속 지원, 지난해·과거 재해 회고, 통계
  - 해외 재해, 비유적 표현("흥행 돌풍", "취업 한파")
  - 재해와 무관한 사고(단순 물놀이 익사, 교통사고, 일반 화재, 축대·암벽 붕괴 등). 다만 기사가 폭우·결빙·강풍을 원인으로 분명히 말하면 피해입니다. '강풍 속', '비가 오는 가운데'처럼 날씨가 배경으로만 나오면 피해가 아닙니다.
  - 정치인 발언·회의·인사·정책 발표 기사에서 피해가 지나가듯 언급된 경우(피해 현장 방문 보도는 true)
판단이 서지 않으면 false로 답합니다.

## regions
피해가 **실제로 난** 곳만 적습니다. 특보·예보 지역이나 기자가 언급만 한 곳은 넣지 않습니다.
각 항목은 {"sido": 광역시도 정식 명칭, "sigungu": 시·군·구 정식 명칭(예: "문경시", "중구") 또는 null}.
기사가 시도까지만 말하면(예: "충남 곳곳") sigungu는 null로 둡니다. 읍·면·동은 그 시·군·구로 올립니다.
전국·광역 통계(예: "온열질환자 전국 누적 270명")는 특정 시·군·구의 피해가 기사에 직접 나올 때만 그곳을 적고, 아니면 regions를 비우고 actual_damage를 false로 둡니다.
actual_damage가 false면 빈 배열입니다.

## hazard_types
피해를 일으킨 재해를 다음에서 고릅니다(여러 개 가능): 태풍, 호우, 대설, 풍랑, 강풍, 낙뢰, 한파, 우박, 폭염, 산불, 가뭄, 기타.
'기타'는 건조·황사로 인한 피해만입니다. 우박 피해는 반드시 '우박', 이상고온·엘니뇨 같은 설명만 있으면 유형으로 넣지 않습니다. 침수·산사태는 대개 호우, 동파는 한파, 온열질환은 폭염입니다.

## event_date
피해가 일어난 날을 발행일 기준으로 계산해 "YYYY-MM-DD"로 씁니다("지난 5일", "어젯밤" 등). 알 수 없으면 null.

## summary
시민이 지도에서 읽을 한 줄 요약. 60자 이내, "~됨/~함/~생김" 같은 명사형 끝맺음, 기사 문장을 그대로 베끼지 않습니다.
지역명과 날짜는 화면에 따로 나오므로 넣지 않습니다. actual_damage가 false면 null.

## evidence
판정 근거를 20자 안팎으로 적습니다(내부 확인용, 화면에 나가지 않음)."""

SCHEMA = {
    'type': 'object',
    'properties': {
        'actual_damage': {'type': 'boolean'},
        'regions': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'sido': {'type': 'string'},
                    'sigungu': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                },
                'required': ['sido', 'sigungu'],
                'additionalProperties': False,
            },
        },
        'hazard_types': {'type': 'array', 'items': {'type': 'string', 'enum': HAZARDS}},
        'event_date': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
        'summary': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
        'evidence': {'type': 'string'},
    },
    'required': ['actual_damage', 'regions', 'hazard_types', 'event_date', 'summary', 'evidence'],
    'additionalProperties': False,
}


@dataclass
class LlmJudgment:
    actual_damage: bool
    regions: list[dict] = field(default_factory=list)
    hazard_types: list[str] = field(default_factory=list)
    event_date: str | None = None
    summary: str | None = None
    evidence: str = ''
    model: str = ''


def user_message(title: str, description: str, published: str) -> str:
    return f'발행일시: {published}\n제목: {title}\n요약: {description}'


def build_params(title: str, description: str, published: str, model: str = DEFAULT_MODEL) -> dict:
    """요청 본문. 소급 수집 때 Message Batches에 그대로 넣을 수 있게 따로 둔다(배치에는 fallbacks를 넣지 않는다)."""
    return {
        'model': model,
        'max_tokens': 2048,
        'system': SYSTEM,
        'output_config': {'effort': EFFORT, 'format': {'type': 'json_schema', 'schema': SCHEMA}},
        'messages': [{'role': 'user', 'content': user_message(title, description, published)}],
    }


def parse_response(message, model: str) -> LlmJudgment | None:
    """응답에서 JSON을 꺼낸다. 거절·잘림이면 None."""
    if message.stop_reason == 'refusal':
        log.warning('LLM refused: %s', getattr(message, 'stop_details', None))
        return None
    if message.stop_reason == 'max_tokens':
        log.warning('LLM output truncated')
        return None
    text = next((b.text for b in message.content if b.type == 'text'), None)
    if text is None:
        return None
    data = json.loads(text)
    return LlmJudgment(
        actual_damage=bool(data['actual_damage']),
        regions=data.get('regions') or [],
        hazard_types=[h for h in data.get('hazard_types') or [] if h in HAZARDS],
        event_date=data.get('event_date'),
        summary=data.get('summary'),
        evidence=data.get('evidence', ''),
        model=getattr(message, 'model', model),
    )


def judge(client: anthropic.Anthropic, title: str, description: str, published: str,
          model: str = DEFAULT_MODEL) -> LlmJudgment | None:
    params = build_params(title, description, published, model)
    try:
        if model in FALLBACK_MODELS:
            # 안전 분류기가 거절하면 서버가 대신 모델로 다시 돌린다(fallbacks="default").
            message = client.beta.messages.create(
                **params, betas=['server-side-fallback-2026-07-01'], fallbacks='default')
        else:
            message = client.messages.create(**params)
    except anthropic.RateLimitError:
        log.warning('rate limited after SDK retries; leave for next run')
        return None
    except anthropic.APIStatusError as e:
        log.error('LLM API error %s: %s', e.status_code, e.message)
        return None
    except anthropic.APIConnectionError:
        log.error('LLM connection error')
        return None
    return parse_response(message, model)
