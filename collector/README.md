# collector: 기사 실제 피해 판정

설계서 v2 7장 '기사 판정 파이프라인'의 구현입니다. 네이버 뉴스 검색 결과 한 건을 받아 지도에 넣을지 정합니다.

```
기사(제목·요약) ─▶ ① 규칙(rules.py) ─ reject ─▶ 버림
                        │ likely / uncertain
                        ▼
                  ② LLM 판정(llm_judge.py) ─▶ ③ 사후 검증(pipeline.py) ─▶ 판정 결과
```

| 단계 | 하는 일 |
|---|---|
| ① 규칙 | 재해 유형 낱말(12종)과 국내 지역(시도·시군구)이 둘 다 있어야 통과. 피해 표현(침수됐·무너진·숨져·정전·대피 …)은 더하고 예보·대비·예산·성금·회고 표현은 빼서 점수를 매김. 제목은 두 배로 셈. 비유("흥행 돌풍", "취업 한파")는 미리 지움. |
| ② LLM | 통과한 기사를 Claude에 보내 JSON으로 받음: `actual_damage`, 피해 지역, 유형, 피해일, 시민용 한 줄 요약. 거절되면(드묾) 규칙 판정으로 돌아감. Opus·Sonnet으로 바꾸면 서버가 다른 모델로 다시 돌림(`fallbacks: "default"`). |
| ③ 사후 검증 | LLM이 낸 지역을 시군구 사전으로 코드화. 동명 지자체(중구·서구·고성군 …)는 시도가 맞아야 인정, 글에 없는 지역은 버림. 피해일이 발행일 뒤거나 30일 넘게 앞서면 발행일을 씀. 시도만 나온 기사는 `province_sidos`(시도 단위 보도)로 따로 둠. |

LLM 키가 없거나 호출이 실패하면 규칙이 확신한(`likely`) 기사만 실제 피해로 셉니다. 이 경우 요약은 비어 있으니 나중에 다시 판정합니다.

## 실행

```bash
pip install --require-hashes -r collector/requirements.txt
python3 -m pytest collector/tests -q
python3 -m collector.classify 응답.json --only-damage            # ANTHROPIC_API_KEY가 있으면 규칙+LLM
python3 -m collector.classify 응답.json --rules-only --strict    # 소급 수집(엄격)
```

`requirements.txt`는 모든 패키지의 버전과 해시를 고정한 파일입니다. 해킹된 새 버전이 올라와도 자동으로 받지 않습니다. 버전을 올릴 때는 Dependabot PR을 보고 머지하거나 직접 다시 만듭니다.

```bash
printf 'anthropic==<버전>\npytest==<버전>\n' > /tmp/req.in
uv pip compile --python-version 3.12 --python-platform linux --generate-hashes --no-header --no-annotate -o /tmp/req.lock /tmp/req.in
```

입력은 네이버 뉴스 검색 API 응답 JSON 그대로(`items` 배열)이고, 출력은 기사마다 JSON 한 줄입니다.

## 설정(환경변수)

| 이름 | 뜻 | 기본값 |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude API 키. 저장소에 넣지 않고 서버 환경변수로만 둠 | 없음(규칙만) |
| `CLIMATE_LLM_MODEL` | 판정 모델 | `claude-haiku-5-5` |
| `CLIMATE_LLM_EFFORT` | 생각 깊이(low/medium/high) | `low` |

## 규칙만 썼을 때 성능(2026-12-08 수집 1,348건 중 무작위 90건 수작업 대조)

- 실제 피해 기사 16건 중 15건이 LLM 단계로 넘어감(1건은 "9년 전 악몽" 같은 회고 표현 때문에 버려짐).
- 피해 아닌 기사 74건 중 60건(81%)을 규칙에서 버림. LLM 호출이 그만큼 줄어듦.
- 규칙만으로 `likely`가 된 89건을 훑어보면 약 83%가 실제 피해 보도. 정책·사설 기사가 섞임.

## 정기 실행(배포)

`.github/workflows/collect-news.yml`이 매일 06:07(KST)에 `python -m collector.run`을 돌립니다.

1. 검색어 13개로 **전날 06:00 ~ 당일 06:00**에 발행된 기사를 받습니다. 지난 실행이 중간에 멈췄으면 멈춘 곳부터 받습니다(첫 실행은 2026-12-01부터).
2. 판정해서 실제 피해 기사만 `docs/climate-map/data/articles.json`에 쌓습니다. 기사 요약문은 저장하지 않습니다(공개 저장소).
3. 화면용 `docs/climate-map/data/news.js`를 다시 만들고 main에 커밋합니다. Vercel이 화면을 다시 배포합니다.

- 검색어마다 하루 최대 1,000건까지 받습니다(네이버 API 한도). 태풍처럼 기사가 폭증하는 날은 일부가 빠질 수 있습니다.
- 실행당 LLM 호출 상한은 1,000회(`MAX_LLM_CALLS`)입니다. 넘거나 LLM 호출이 실패하면 그 기사부터 다음 실행으로 미룹니다.
- 진행 위치와 이미 본 기사 목록은 `collector/state/state.json`에 있습니다.
- 저장소 Settings → Secrets and variables → Actions에 `NAVER_HUB_CLIENT_ID`, `NAVER_HUB_CLIENT_SECRET`, `ANTHROPIC_API_KEY`가 있어야 합니다.
- 시안(`main.html`)은 `data/news.js`가 있으면 실데이터를, 없으면 가짜 데이터를 보여줍니다.

## 소급 수집(2026년 1~11월, 1회성)

`.github/workflows/backfill-news.yml`이 매시 37분에 `python -m collector.backfill --minutes 40`을 돌립니다.

- 검색어: 시군구 229개 × 유형 12개(`문경시 호우`, 동명 지자체는 `부산 중구 호우`, '기타'는 `황사`).
- 기간: 2026-01-01 ~ 정기 수집 시작(2026-12-01) 전.
- 규칙은 엄격 모드(강한 피해 표현이 있어야 통과) → Haiku 판정. 실행당 40분, LLM 3,000회까지.
- 끝낸 검색어는 `collector/state/backfill.json`에 기록하고, 다 끝나면 워크플로는 아무것도 하지 않습니다.
- 한계: 검색어당 최신 1,000건까지만 받으므로 기사가 아주 많은 시군구·유형(예: 큰 산불)은 이른 시기 기사가 빠질 수 있습니다.
