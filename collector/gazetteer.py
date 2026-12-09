"""시군구 사전: 기사 글에서 기초지자체(229개)와 시도를 찾아 코드로 바꾼다.

지도 데이터(docs/climate-map/korea-sigungu.js)를 그대로 읽어 화면과 같은 코드를 쓴다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

MAP_JS = Path(__file__).resolve().parent.parent / 'docs' / 'climate-map' / 'korea-sigungu.js'

# 시도 코드(지도 코드 앞 2자리) → 기사에 나오는 이름들
SIDO_ALIASES: dict[str, list[str]] = {
    '11': ['서울특별시', '서울시', '서울'],
    '21': ['부산광역시', '부산시', '부산'],
    '22': ['대구광역시', '대구시', '대구'],
    '23': ['인천광역시', '인천시', '인천'],
    '24': ['광주광역시', '광주'],           # '광주시'는 경기 광주시라 넣지 않는다
    '25': ['대전광역시', '대전시', '대전'],
    '26': ['울산광역시', '울산시', '울산'],
    '29': ['세종특별자치시', '세종시', '세종'],
    '31': ['경기도', '경기'],
    '32': ['강원특별자치도', '강원도', '강원'],
    '33': ['충청북도', '충북'],
    '34': ['충청남도', '충남'],
    '35': ['전북특별자치도', '전라북도', '전북'],
    '36': ['전라남도', '전남'],
    '37': ['경상북도', '경북'],
    '38': ['경상남도', '경남'],
    '39': ['제주특별자치도', '제주도', '제주'],
}
# 여러 시도를 함께 가리키는 이름: 시도 후보만 넓히고 단독으로는 시도를 정하지 않는다.
MULTI_SIDO = {'전남광주통합특별시': ['24', '36'], '전남광주': ['24', '36'], '대구경북': ['22', '37']}

# '시·군'을 뗀 짧은 이름이 일반 낱말과 겹치는 경우(예산=budget, 고양이, 화성=Mars …)는 짧은 이름을 쓰지 않는다.
STEM_STOP = {
    '예산', '음성', '영광', '고령', '진도', '강진', '장성', '사천', '양산', '경주', '영주', '상주', '봉화',
    '영양', '공주', '부여', '완주', '장수', '보은', '영동', '고양', '화성', '구리', '인제', '광명', '광주',
    '고성', '제주', '동해', '안산', '세종', '청주', '중', '동', '서', '남', '북',
    '강화', '달성', '남해', '거창', '청도', '구미', '용인', '성주',   # 강화(强化)·달성(達成)·남해(바다)·칭다오 …
}

# 인천 2026-07 개편 뒤 새 구 이름 → 지도(개편 전 경계)의 구역 코드
NEW_NAMES = {'영종구': '23010', '제물포구': '23010', '검단구': '23080', '강화도': '23510'}
# 띄어 쓴 이름으로만 확정되는 경우
EXTRA_NAMES = {'경기 광주': '광주시', '경기도 광주': '광주시'}

HANGUL = '가-힣'


@dataclass
class Region:
    code: str
    sido_code: str
    sido: str
    name: str
    sido_short: str = ''


@dataclass
class Found:
    codes: list[str] = field(default_factory=list)       # 확정된 시군구 코드
    sidos: list[str] = field(default_factory=list)       # 글에 나온 시도 코드
    ambiguous: list[str] = field(default_factory=list)   # 시도를 몰라 버린 이름(예: '중구')


class Gazetteer:
    def __init__(self, path: Path = MAP_JS):
        text = path.read_text(encoding='utf-8')
        data = json.loads(text[text.index('{'):text.rindex('}') + 1])
        self.regions = {r['code']: Region(r['code'], r['code'][:2], r['sido'], r['name'], r['sidoShort']) for r in data['regions']}
        self.sido_short = {r.sido_code: r.sido_short for r in self.regions.values()}
        # 이름 → 후보 코드들(동명 지자체는 여러 개)
        self.by_name: dict[str, list[str]] = {}
        for r in self.regions.values():
            self.by_name.setdefault(r.name, []).append(r.code)
            if r.name == '세종시':
                self.by_name.setdefault('세종특별자치시', []).append(r.code)
            stem = r.name[:-1]
            if r.name[-1] in '시군' and len(stem) >= 2 and stem not in STEM_STOP:
                self.by_name.setdefault(stem, []).append(r.code)
        for nm, code in NEW_NAMES.items():
            self.by_name.setdefault(nm, []).append(code)
        for nm, target in EXTRA_NAMES.items():
            self.by_name[nm] = [c for c in self.by_name[target] if c.startswith('31')]
        # 기사에서 '광주시'는 광주광역시를 뜻하는 일이 많다. 경기 광주시는 '경기 광주'로만 잡는다.
        self.by_name.pop('광주시')
        names = sorted(self.by_name, key=len, reverse=True)   # 긴 이름 먼저('남동구'가 '동구'보다 먼저)
        # 앞에 한글이 붙어 있으면 다른 낱말의 일부다('강서구' 안의 '서구').
        self._name_re = re.compile(rf'(?<![{HANGUL}])({"|".join(map(re.escape, names))})')
        sido_names = {a: c for c, al in SIDO_ALIASES.items() for a in al}
        sido_names.update({k: '+'.join(v) for k, v in MULTI_SIDO.items()})
        self._sido_names = sido_names
        self._sido_re = re.compile(rf'(?<![{HANGUL}])({"|".join(map(re.escape, sorted(sido_names, key=len, reverse=True)))})')

    def name_of(self, code: str) -> str:
        r = self.regions[code]
        return f'{r.sido} {r.name}'

    def find(self, text: str) -> Found:
        """글에서 시도와 시군구를 찾는다. 동명 지자체는 시도가 함께 나올 때만 인정한다."""
        out = Found()
        sidos: list[str] = []
        for m in self._sido_re.finditer(text):
            for c in self._sido_names[m.group(1)].split('+'):
                if c not in sidos:
                    sidos.append(c)
        hits: list[tuple[int, str]] = [(m.start(), m.group(1)) for m in self._name_re.finditer(text)]
        for pos, nm in hits:
            # '남원읍'(제주 서귀포시)처럼 짧은 이름 뒤에 읍·면이 붙으면 다른 시군의 읍면일 수 있어 세지 않는다.
            if nm[-1] not in '시군구' and text[pos + len(nm):pos + len(nm) + 1] in ('읍', '면'):
                continue
            cands = self.by_name[nm]
            if len(cands) == 1:
                code = cands[0]
            else:
                # 바로 앞(15자 안)에 나온 시도를 먼저, 없으면 글 전체의 시도를 본다.
                near = [c for c in cands if self._sido_near(text, pos, c[:2])]
                pool = near or [c for c in cands if c[:2] in sidos]
                if len(pool) != 1:
                    if nm not in out.ambiguous:
                        out.ambiguous.append(nm)
                    continue
                code = pool[0]
            if code not in out.codes:
                out.codes.append(code)
        # 시군구에서 알 수 있는 시도도 넣는다(시도 단위 보도와 가르기 위해).
        for c in out.codes:
            if c[:2] not in sidos:
                sidos.append(c[:2])
        out.sidos = sidos
        return out

    def _sido_near(self, text: str, pos: int, sido_code: str) -> bool:
        window = text[max(0, pos - 15):pos]
        # '해운대구' 안의 '대구'처럼 다른 낱말 속 글자는 시도로 보지 않는다.
        return any(sido_code in self._sido_names[m.group(1)].split('+') for m in self._sido_re.finditer(window))

    def resolve(self, sido: str | None, sigungu: str | None) -> str | None:
        """LLM이 낸 '시도 + 시군구' 한 쌍을 코드로 바꾼다. 확정할 수 없으면 None."""
        if not sigungu:
            return None
        sigungu = sigungu.strip()
        cands = list(self.by_name.get(sigungu, []))
        if not cands and sigungu[-1:] in '시군구':
            cands = list(self.by_name.get(sigungu[:-1], []))
        if not cands:
            return None
        if sido:
            f = self._sido_re.search(sido.strip())
            if f:
                allowed = self._sido_names[f.group(1)].split('+')
                cands = [c for c in cands if c[:2] in allowed]
        return cands[0] if len(cands) == 1 else None

    def sido_code(self, sido: str | None) -> str | None:
        if not sido:
            return None
        f = self._sido_re.search(sido.strip())
        if not f:
            return None
        codes = self._sido_names[f.group(1)].split('+')
        return codes[0] if len(codes) == 1 else None
