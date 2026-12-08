"""1차 규칙 판정: 기사 제목·요약만 보고
- 재해 유형과 지역을 찾고,
- '실제 피해 보도'인지 점수를 매겨 reject / uncertain / likely 로 나눈다.

LLM이 있으면 reject만 버리고 나머지를 LLM에 보낸다(likely를 먼저).
LLM이 없으면(키 발급 전, 비용 상한 초과) likely만 실제 피해로 센다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .gazetteer import Gazetteer

HAZARDS = ['태풍', '호우', '대설', '풍랑', '강풍', '낙뢰', '한파', '우박', '폭염', '산불', '가뭄', '기타']

HAZARD_PATTERNS: dict[str, str] = {
    '태풍': r'태풍',
    '호우': r'호우|폭우|집중호우|장맛비|장마|침수|수해|범람|홍수|물난리|산사태|겨울비',
    '대설': r'대설|폭설|많은 눈|눈 피해|적설|습설|눈 무게|눈폭탄',
    '풍랑': r'풍랑|너울|높은 파도|월파',
    '강풍': r'강풍|돌풍|강한 바람|순간풍속',
    '낙뢰': r'낙뢰|벼락',
    '한파': r'한파|동파|강추위|한랭질환|저체온|냉해|동해 피해|얼어',
    '우박': r'우박',
    '폭염': r'폭염|온열질환|열사병|일사병|무더위|고수온|더위',
    '산불': r'산불',
    '가뭄': r'가뭄|제한급수|식수난|저수율|물부족|물 부족',
    '기타': r'건조특보|황사|미세먼지',
}

# 재해가 아닌 비유 표현은 판정 전에 지운다.
METAPHOR = re.compile(
    r'흥행 ?돌풍|돌풍을 일으|돌풍의 주역|태풍의 눈|태풍 같은|태풍급|폭풍 ?성장|폭풍 ?흡입|후폭풍|'
    r'한파 속 (?:취업|고용|채용)|(?:고용|취업|채용|투자|소비|분양|거래|시장|부동산|업계) ?한파|'
    r'(?:수주|인기|매출) ?가뭄|(?:득점|골) ?가뭄|가뭄에 단비|'
    r'(?:공포|위기|열풍|인기)의? ?폭염|역대급 흥행'
)

# 실제로 피해가 났다는 표현(동사·결과). (점수, 패턴)
POSITIVE: list[tuple[int, str]] = [
    (3, r'피해(?:가|를)? ?(?:발생|속출|잇따|입었|입은|입어|당했|당한|컸|크게)'),
    (3, r'(?:인명|재산)피해(?:가|를)? ?(?:발생|났|입)'),
    (3, r'(?:숨지|숨졌|숨진|사망했|사망한|사망자|목숨을 잃|숨져)'),
    (3, r'(?:실종됐|실종된|실종자)'),
    (2, r'(?:다쳤|다친|부상을|부상자|중상을|중상자|경상을|경상자|경상 \d)'),
    (3, r'(?:침수됐|침수돼|침수된|물에 잠|잠겼|잠기면서|잠긴)'),
    (3, r'(?:무너졌|무너져|무너진|붕괴됐|붕괴돼|붕괴된|주저앉)'),
    (2, r'(?:유실됐|유실돼|유실된|쓸려|휩쓸|떠내려)'),
    (2, r'(?:파손됐|파손돼|파손된|부서졌|부서진|날아갔|떨어져 나|쓰러졌|쓰러진|부러졌|꺾였)'),
    (2, r'(?:고립됐|고립돼|고립된|대피했|대피한|대피해|긴급 대피|이재민|주민 대피)'),
    (2, r'(?:정전|단전|단수|끊겼|끊긴|끊어졌)'),
    (2, r'(?:폐사|떼죽음|낙과|열과|말라 죽|타들어|고사했|불에 탔|소실|잿더미)'),
    (2, r'(?:온열질환자|한랭질환자|동파 신고|동파 피해)'),
    (2, r'산불이 (?:나|났|발생)|불이 (?:번져|번졌|나)|진화(?:했|됐|에 나섰|작업)|주불'),
    (2, r'(?:범람했|범람해|넘쳤|넘쳐|터졌|제방 붕괴)'),
    # 제목에 흔한 명사형: '제방 붕괴', '둑 유실', '하천 범람', '곳곳 침수'. 앞뒤가 예방·우려면 빼고 센다.
    (2, r'(?<!상습 )(?<!상습)(?:붕괴|유실|범람|침수|화재|정전|산사태|낙석|추락)(?! ?(?:피해 ?)?(?:우려|위험|예방|대비|방지|걱정|취약|대책|예상|가능))'),
    (2, r'(?:덮쳤|덮친|강타|직격탄|쑥대밭|아수라장|물바다|날벼락|참변)'),
    (3, r'피해를 (?:봤|봐|보고|본|당해)'),
    (1, r'(?:통제됐|통제돼|통제된|결항|운항 중단|휴교|등교 중단|차질|불편을 겪)'),
    (1, r'(?:피해 (?:접수|신고|조사|집계|현황|상황)|피해 면적|피해 규모|\d+(?:가구|명|채|동|ha|㏊|헥타르|건))'),
]

# 실제 피해 보도가 아닌 기사(예보·대비·예산·성금·회고). (점수, 패턴)
NEGATIVE: list[tuple[int, str]] = [
    (3, r'\[날씨\]|예보|예상(?!치)|전망이다|전망된다|예고|우려(?:된다|가 있다|돼)|가능성이 (?:있|크|높)|유의해|주의해|당부'),
    (2, r'특보(?:가)? (?:발효|내려|강화)|주의보|경보(?:가)? 발효|비상 ?근무|비상 ?단계|상황실 가동|대응 ?태세|비상 ?체제'),
    (3, r'대비(?:해|하|책|태세)|예방|사전 ?점검|안전 ?점검|점검(?:을|에 나|회의)|대책(?:을|회의|마련|기간)'),
    (3, r'예산|국비|도비|기금|확보|편성|투입해|사업비|공모|선정됐|선정돼|정비사업|정비 사업|조성 사업|추진한다|추진 중'),
    (3, r'성금|기탁|기부|후원|모금|봉사|구호 ?물품|전달했'),
    (2, r'보험|조례|법안|개정|제도|간담회|토론회|세미나|포럼|협약|업무협약|교육|훈련|캠페인|시상|표창|우수기관|홍보'),
    (2, r'지난해|작년|년 전|과거|당시|역대|통계|분석 결과|연구|보고서|조사 결과'),
    (2, r'복구비|복구 ?사업|재해복구비|지급한다|지급했|지원금|보상금|재난지원금'),
    (2, r'공연|영화|드라마|앨범|경기 결과|프로야구|축구|배구|농구|골프(?!공)|주가|증시|코스피'),
]

FOREIGN = re.compile(
    r'미국|일본|중국|필리핀|베트남|인도네시아|인도|태국|대만|홍콩|말레이시아|방글라데시|파키스탄|'
    r'호주|뉴질랜드|유럽|프랑스|독일|영국|이탈리아|스페인|그리스|튀르키예|터키|러시아|캐나다|멕시코|'
    r'브라질|칠레|페루|에콰도르|아르헨티나|아프리카|남아공|케냐|해외|외신'
)


@dataclass
class RuleResult:
    verdict: str                     # 'reject' | 'uncertain' | 'likely'
    score: int
    hazards: list[str] = field(default_factory=list)
    region_codes: list[str] = field(default_factory=list)
    sido_codes: list[str] = field(default_factory=list)
    ambiguous: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def sido_only(self) -> bool:
        return not self.region_codes and bool(self.sido_codes)


def _hits(patterns: list[tuple[int, str]], text: str) -> list[tuple[int, str]]:
    out = []
    for w, p in patterns:
        m = re.search(p, text)
        if m:
            out.append((w, m.group(0)))
    return out


def detect_hazards(text: str) -> list[str]:
    text = METAPHOR.sub(' ', text)
    return [h for h in HAZARDS if re.search(HAZARD_PATTERNS[h], text)]


def judge(title: str, description: str, gaz: Gazetteer, strict: bool = False) -> RuleResult:
    """제목은 두 배로 센다. strict=True(소급 수집)면 피해 표현이 없는 기사는 모두 버린다."""
    title_c = METAPHOR.sub(' ', title)
    desc_c = METAPHOR.sub(' ', description)
    both = f'{title_c}\n{desc_c}'
    reasons: list[str] = []

    hazards = detect_hazards(both)
    found = gaz.find(both)
    res = RuleResult('reject', 0, hazards, found.codes, found.sidos, found.ambiguous, reasons)
    if not hazards:
        reasons.append('재해 유형 낱말 없음')
        return res
    if not found.codes and not found.sidos:
        reasons.append('국내 지역 없음' + (' (해외 기사)' if FOREIGN.search(both) else ''))
        return res

    pos_t, pos_d = _hits(POSITIVE, title_c), _hits(POSITIVE, desc_c)
    neg_t, neg_d = _hits(NEGATIVE, title_c), _hits(NEGATIVE, desc_c)
    pos = 2 * sum(w for w, _ in pos_t) + sum(w for w, _ in pos_d)
    neg = 2 * sum(w for w, _ in neg_t) + sum(w for w, _ in neg_d)
    score = pos - neg
    res.score = score
    reasons += [f'+{m}' for _, m in pos_t + pos_d] + [f'-{m}' for _, m in neg_t + neg_d]

    strong_pos = any(w >= 3 for w, _ in pos_t + pos_d)
    if pos == 0:
        # 제목에 재해 낱말이 있고 제목이 예보·예산 기사가 아니면 LLM에 맡긴다(명사만 늘어놓은 제목 대비).
        if detect_hazards(title_c) and not neg_t and sum(w for w, _ in neg_d) < 3 and not strict:
            reasons.append('피해 표현 없음, 제목에 재해 낱말')
            res.verdict = 'uncertain'
        else:
            reasons.append('피해 표현 없음')
        return res
    if strict and not strong_pos:
        reasons.append('소급 수집: 강한 피해 표현 없음')
        return res
    # 제목이 예산·성금·대비 기사이고 제목에 피해 표현이 없으면 버린다.
    if neg_t and not pos_t and sum(w for w, _ in neg_t) >= 3:
        reasons.append('제목이 피해 보도가 아님')
        return res
    if score >= 4 and strong_pos and not neg_t:
        res.verdict = 'likely'
    elif score <= -4:
        reasons.append('부정 표현이 더 많음')
    else:
        res.verdict = 'uncertain'
    return res
