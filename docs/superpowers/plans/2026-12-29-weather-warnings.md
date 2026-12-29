# 지금 내려진 기상 경보 표시 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 3시간마다 기상청 특보 이력을 받아 지금 유효한 육상 **경보**를 시군구로 바꾸고, 메인 지도에 묶음별 아이콘과 시군구 페이지에 한 줄로 보여 준다.

**Architecture:** Python 수집기(`collector/warnings.py`)가 GitHub Actions(`warnings.yml`)에서 돌며 이력을 재생해 상태를 `collector/state/warnings_state.json`에 이어 쌓고, 화면용 `docs/climate-map/data/warnings.js`를 쓴다. 특보구역→시군구 표(`collector/kma_zones.json`)와 시군구 지오메트리 요약(`collector/sgg_geo.json`)은 미리 만들어 커밋한다. 화면(`main.html`)은 그 JS를 읽어 SVG 위에 아이콘을 얹는다.

**Tech Stack:** Python 3.12 표준 라이브러리(urllib, json), pytest, 바닐라 JS/SVG, GitHub Actions, Playwright(확인용).

**Spec:** `docs/superpowers/specs/2026-12-29-weather-warnings-design.md`

## Global Constraints
- 인증키는 `secrets.KMA_API_KEY`에만. 코드·로그·커밋에 키를 넣지 않는다(오류 메시지에 URL을 찍지 않는다).
- API 응답은 EUC-KR. `wrn_met_data.php` 행 형식: `TM_FC, TM_EF, TM_IN, STN, REG_ID, WRN, LVL, CMD, GRD, CNT, RPT, =`.
- 표시 대상: 육상 구역(REG_ID가 `L`로 시작)만, LVL 3(경보)과 H의 LVL 4(중대경보). 주의보(2)·예비(1)·해역(`S…`)·V(풍랑)·F(안개) 제외.
- 종류→유형: W강풍, R호우, C한파, S대설, H폭염, T태풍, D·Y→`기타`, O·N→`해일`.
- 켜는 명령: 1 발표, 2 대치, 5 연장, 6 변경. 끄는 명령: 3 해제, 4 대치해제, 7 변경해제. TM_EF가 지금보다 뒤면 아직 무시.
- 아이콘: 지름 화면 24px 고정, 배지 `#B3261E`, 흰 테두리, 흰 그림(시안 `scratchpad/icons.html`의 8종). 경보 지역 경계선은 그리지 않는다.
- `asof`가 7시간보다 오래되면 아이콘을 숨기고 `경보 정보 갱신 지연` 표시. 지난해 화면에선 경보를 보이지 않는다.
- 피해 집계·today·monthly·추이는 건드리지 않는다. Claude 호출 없음.
- 워크플로 cron `'17 */3 * * *'`, concurrency 그룹 `collect-news`(뉴스 수집과 커밋 충돌 방지), 성공마다 커밋, 실패면 파일 안 바꾸고 job 실패.

## Review Focus
1. 주의보→경보 격상이 같은 시각 `2,6`과 `3,6` 두 줄로 올 때 줄 순서와 상관없이 경보로 끝나야 한다 → Task 2 `test_escalation_order_independent`.
2. 경보 해제 뒤 같은 구역이 주의보로 남는 경우(`3,6` 해제쪽 + `2,6`) 아이콘이 꺼져야 한다 → Task 2 `test_downgrade_turns_off`.
3. 상태 파일이 없을 때(첫 실행)와 API가 빈 본문/401·403을 줄 때: 첫 실행은 30일 창, 오류는 상태·파일을 바꾸지 않고 비정상 종료 → Task 5 `test_api_error_keeps_files`.
4. 표에 없는 구역 코드가 들어오면 죽지 않고 경고만 → Task 4 `test_unknown_zone_skipped`.
5. 지도를 확대해도 아이콘 크기가 화면에서 같아야 하고, 경보 0건일 때 `지금 내려진 경보 없음` → Task 6 Playwright 확인.

---

### Task 1: 특보구역 → 시군구 표

**Files:**
- Create: `collector/kma_zones.py`, `collector/kma_zones.json`, `collector/kma_zone_extra.json`
- Fixture (이미 있음): `collector/tests/fixtures_kma_zones.txt` (줄마다 `REG_ID REG_UP REG_KO REG_NAME`, 2026-12-29 실제 응답 299줄. 괄호 이름은 잘려 있음)
- Test: `collector/tests/test_kma_zones.py`

**Interfaces:**
- Produces: `build_table(zones: dict[str, dict], gaz: Gazetteer, extra: dict[str, list[str]]) -> dict[str, list[str]]` (구역 코드 → 시군구 코드 목록), `load_table() -> dict[str, list[str]]` (`kma_zones.json` 읽기), `parse_zone_lines(text: str) -> dict[str, dict]` (`{id: {'up','name'}}`; 실제 응답·픽스처 둘 다).

규칙(순서대로): ① `extra`에 있으면 그것 ② 이름이 gazetteer 시군구 이름과 같으면(같은 시도 안, 시도는 상위 체인의 이름으로) 그 코드 ③ 아니면 상위 구역(REG_UP)의 결과를 물려받음 ④ 자식이 있는 상위 구역(시도·권역)은 자식들의 합집합. 일반구는 상위 시로 합쳐진 지도이므로 '수원시' 등은 그대로 맞는다.

`kma_zone_extra.json` 내용(빌더가 채우되 아래는 확정):
- `L1100100` 서울동남권: 강남·서초·송파·강동 / `L1100200` 동북권: 성동·광진·동대문·중랑·성북·강북·도봉·노원 / `L1100300` 서남권: 양천·강서·구로·금천·영등포·동작·관악 / `L1100400` 서북권: 종로·중구·용산·은평·서대문·마포 (서울시 생활권 기준. PR 설명에 '기상청 구역도와 대조 필요'로 적는다)
- 부산동부·중부·서부, 울산동부·서부, 대구중부, 인천영종·남부·북부, 광주동·서부, 세종북·남부, 대전: 확실한 소속을 모르면 **그 광역시 전체 구·군**으로 둔다(놓치지 않는 쪽). 인천영종은 영종구(코드는 gazetteer `NEW_NAMES` 참고).
- 섬 구역: 백령도.대청도·연평도→옹진군, 울릉도.독도→울릉군, 흑산도.홍도·신안군(흑산면제외)→신안군, 거문도.초도→여수시, 추자도→제주시, 제주도산지→제주시+서귀포시.

- [ ] **Step 1: 실패하는 테스트**

```python
T = build_table(parse_zone_lines(FIXTURE), GAZ, load_extra())
def code(sido, name): ...  # gazetteer에서 찾는 도우미
def test_subzone_rolls_up(): assert T['L1022110'] == [code('강원', '속초시')]      # 속초시평지
def test_split_city():       assert T['L1083010'] == [code('경남', '하동군')]
def test_seoul_region():     assert code('서울', '송파구') in T['L1100100'] and code('서울', '마포구') not in T['L1100100']
def test_island():           assert T['L1072100'] == [code('경북', '울릉군')]
def test_province_union():   assert set(T['L1020000']) >= {code('강원', '속초시'), code('강원', '양구군')}
def test_every_leaf_mapped(): assert [z for z in leaves if not T.get(z)] == []   # 육상 잎 구역 전부
```

- [ ] **Step 2:** `python -m pytest collector/tests/test_kma_zones.py -q` → FAIL(모듈 없음)
- [ ] **Step 3:** `collector/kma_zones.py` 구현, `python -m collector.kma_zones collector/tests/fixtures_kma_zones.txt`로 `kma_zones.json` 생성(정렬된 JSON)
- [ ] **Step 4:** 테스트 PASS, 전체 `python -m pytest collector/tests -q` PASS
- [ ] **Step 5:** 커밋 `경보: 특보구역→시군구 표`

### Task 2: 특보 이력 파싱과 상태 재생

**Files:** Create `collector/warnings.py`(파싱·재생 부분), Test `collector/tests/test_warnings.py`

**Interfaces:**
- Produces:
  - `parse_rows(text: str) -> list[dict]` — 키 `fc, ef`(datetime KST), `reg, wrn`(str), `lvl, cmd`(int). `#` 줄과 빈 줄 무시.
  - `replay(state: dict[str, list[int]], rows: list[dict], now: datetime) -> dict[str, list[int]]` — 키 `"{reg}|{wrn}"`, 값은 지금 켜진 LVL 목록(비면 키 삭제). `now`보다 `ef`가 늦은 행은 무시.
  - `active_warnings(state: dict[str, list[int]]) -> list[tuple[str, str, int]]` — `(reg, wrn, lvl)` 중 `reg`가 `L`로 시작하고 `lvl>=3`이며 wrn이 V·F가 아닌 것.

재생 알고리즘: 행을 `(fc, reg, wrn)`로 묶는다. 한 묶음 안에서 끄는 명령 행은 그 LVL을 지우고, 켜는 명령 행은 그 LVL을 켠다. 구역·종류별로 켜진 LVL 집합을 상태에 두고(`"{reg}|{wrn}": [lvls]`), `active_warnings`는 최고 LVL을 본다. 같은 묶음에 `6`(변경)이 둘 있으면 **LVL이 높은 쪽이 새 상태**다(격상: 2→3 켜기, 강등: 3 끄고 2 켜기 — 낮은 LVL 행이 켜는 쪽이면 높은 LVL을 지운다).

- [ ] **Step 1: 실패하는 테스트** (행은 실제 응답 모양 문자열로 만든다)

```python
def test_parse_euc_kr_ok(): rows = parse_rows(SAMPLE); assert rows[0]['reg'] == 'L1083010' and rows[0]['cmd'] == 3
def test_issue_then_clear(): s = replay({}, [r('W',3,1,'2612280900'), r('W',3,3,'2612281500')], NOW); assert active_warnings(s) == []
def test_escalation_order_independent():
    for rows in ([r('S',2,6), r('S',3,6)], [r('S',3,6), r('S',2,6)]):
        assert active_warnings(replay({'L1|S': [2]}, rows, NOW)) == [('L1','S',3)]
def test_downgrade_turns_off(): assert active_warnings(replay({'L1|S': [3]}, [r('S',3,6), r('S',2,6)], NOW)) == []   # 묶음 안 높은 LVL 변경은 '끝난 쪽'일 때
def test_future_effective_ignored(): assert active_warnings(replay({}, [r('C',3,1, ef='2612300600')], NOW)) == []
def test_sea_and_watch_dropped(): assert active_warnings({'S1324020|V': [3], 'L1|W': [2]}) == []
def test_heat_major(): assert active_warnings({'L1|H': [4]}) == [('L1','H',4)]
```

`test_escalation_order_independent`와 `test_downgrade_turns_off`는 같은 행 모양이라 이전 상태로 구분해야 한다: 묶음 안 변경 쌍은 **이전 상태에 있던 LVL을 끄고 없던 LVL을 켠다**. 이 규칙을 `replay` docstring에 적는다.

- [ ] **Step 2:** FAIL 확인 → **Step 3:** 구현 → **Step 4:** PASS → **Step 5:** 커밋 `경보: 특보 이력 재생`

### Task 3: 시군구 지오메트리 요약

**Files:** Create `collector/sgg_geo.py`, `collector/sgg_geo.json`; Test `collector/tests/test_sgg_geo.py`

**Interfaces:**
- Produces: `build_geo(kmap: dict) -> dict[str, dict]` — 시군구 코드별 `{'area': float, 'cx': float, 'cy': float, 'ix': float, 'iy': float, 'nb': [code,...]}` (지도 viewBox 좌표, 소수 1자리). `load_geo() -> dict`. `point_in(code, x, y, kmap) -> bool`.
- 경로는 `M`, `L`, `Z`만 쓴다(확인함). 넓이·무게중심은 다각형 공식(여러 고리 합산, 가장 큰 고리 기준 부호). 내부 대표점(`ix, iy`)은 무게중심이 안에 있으면 그것, 아니면 가장 큰 고리의 수평 중선 교차 구간 중 가장 긴 구간의 가운데. 이웃(`nb`)은 두 시군구 경계 꼭짓점 사이 거리가 0.6 이하인 쌍이 3개 이상이면 이웃.

- [ ] **Step 1: 실패하는 테스트**

```python
G = build_geo(KMAP)
def test_neighbors(): assert code('전북','부안군') in G[code('전북','고창군')]['nb'] and code('전남','영광군') in G[code('전북','고창군')]['nb']
def test_interior_inside(): assert all(point_in(c, g['ix'], g['iy'], KMAP) for c, g in G.items())
def test_all_regions(): assert len(G) == 229
```
- [ ] **Step 2:** FAIL → **Step 3:** 구현, `python -m collector.sgg_geo`로 JSON 생성 → **Step 4:** PASS → **Step 5:** 커밋 `경보: 시군구 무게중심·이웃 표`

### Task 4: 화면용 경보 묶음

**Files:** Modify `collector/warnings.py`; Test `collector/tests/test_warnings.py`

**Interfaces:**
- Consumes: Task 1 `load_table()`, Task 2 `active_warnings`, Task 3 `load_geo()`, `point_in`.
- Produces: `site_data(active: list[tuple], table: dict, geo: dict, gaz: Gazetteer, asof: datetime) -> dict` =
  `{'asof': 'YYYY-MM-DD HH:MM', 'groups': [{'hz','codes','x','y','names'}], 'byCode': {code: [{'hz','partial'}]}}`
  - `names`: 묶음 시군구 이름(넓이 큰 순) 최대 3개 + 나머지 수는 화면이 계산(`codes` 길이).
  - `partial`: 그 시군구에 대응하는 잎 구역 중 일부만 경보면 true(표에서 그 시군구를 가리키는 잎 구역이 2개 이상이고 경보인 것이 그보다 적을 때).
  - 묶음: 같은 `hz`의 시군구를 `nb`로 연결한 연결 성분. 위치: 넓이 가중 무게중심, 묶음 어떤 시군구에도 안 들면 그 점에서 가장 가까운 묶음 시군구의 `(ix, iy)`.
  - 정렬: `groups`는 hz, 첫 코드 순.

- [ ] **Step 1: 실패하는 테스트**
```python
def test_group_connected(): d = site_data([('L1061500','S',3), ('L1061700','S',3)], ...)  # 고창·부안 구역(표에서 찾은 코드로)
    assert len(d['groups']) == 1 and set(d['groups'][0]['codes']) == {고창, 부안}
def test_separate_groups(): # 강원 한파 + 전북 대설 → 2묶음
def test_icon_on_land(): assert all(any(point_in(c, g['x'], g['y'], KMAP) for c in g['codes']) for g in d['groups'])
def test_partial_flag(): d = site_data([('L1083010','W',3)], ...); assert d['byCode'][하동] == [{'hz':'강풍','partial':True}]
def test_hazard_names(): D·Y → '기타', O·N → '해일'
def test_unknown_zone_skipped(caplog): site_data([('L9999999','W',3)], ...)['groups'] == [] and 'L9999999' in caplog.text
```
- [ ] Step 2 FAIL → Step 3 구현 → Step 4 PASS → Step 5 커밋 `경보: 지도 묶음·아이콘 위치`

### Task 5: 수집 실행과 워크플로

**Files:** Modify `collector/warnings.py` (`main`), Create `.github/workflows/warnings.yml`, Test `collector/tests/test_warnings.py`

**Interfaces:**
- Produces: `main(argv=None, fetch=None) -> int` (`fetch(url: str) -> bytes`, 기본은 urllib). 쓰는 파일: `collector/state/warnings_state.json` `{'last': ISO시각, 'state': {...}}`, `docs/climate-map/data/warnings.js` = `// 자동 생성…\nwindow.CLIMATE_WARNINGS = {...};\n`.
- 요청: `https://apihub.kma.go.kr/api/typ01/url/wrn_met_data.php?wrn=A&reg=0&tmfc1={from}&tmfc2={now}&disp=0&help=0&authKey={key}`, `from` = 상태의 `last` − 1시간, 상태가 없으면 지금 − 30일. 응답을 `euc-kr`로 디코드, `#START7777`이 없으면 오류.
- 오류(HTTP 오류, 시작 표식 없음, 키 없음): 로그에 상태 코드만, 파일 안 씀, `return 1`.

- [ ] **Step 1: 실패하는 테스트** — 가짜 `fetch`로 `main([], fetch=...)`:
```python
def test_first_run_window_30d(tmp_path, monkeypatch): # 요청 URL의 tmfc1이 30일 전
def test_writes_js_and_state(...): # warnings.js가 'window.CLIMATE_WARNINGS = '로 시작, state['last'] 갱신
def test_api_error_keeps_files(...): # fetch가 HTTPError(403) → return 1, 두 파일 그대로
def test_key_not_in_logs(caplog): # 키 문자열이 caplog.text에 없음
```
- [ ] Step 2 FAIL → Step 3 구현 → Step 4 PASS
- [ ] **Step 5: 워크플로** `warnings.yml`: `on: schedule cron '17 */3 * * *'` + `workflow_dispatch`, `concurrency: {group: collect-news, cancel-in-progress: false}`, `permissions: contents: write`, 단계 = checkout → setup-python 3.12 → `pip install -r collector/requirements.txt` → `python -m pytest collector/tests -q` → `python -m collector.warnings`(env `KMA_API_KEY`) → 커밋(`git add docs/climate-map/data/warnings.js collector/state/warnings_state.json`, 메시지 `경보 갱신 $(TZ=Asia/Seoul date '+%m-%d %H:%M')`, `git pull --rebase origin main`, push). 커밋 단계는 `if: success()`.
- [ ] Step 6: 커밋 `경보: 3시간마다 수집`

### Task 6: 화면

**Files:** Modify `docs/climate-map/main.html`; Create `docs/climate-map/data/warnings.js`(초기값 `{asof: null, groups: [], byCode: {}}`)

**Interfaces:**
- Consumes: `window.CLIMATE_WARNINGS` (Task 4 모양).
- Produces (main.html 안): `const WARN` (오래됐거나 지난해 화면이면 `null`), `warnIcon(hz) -> svg 문자열`, `warnLayer() -> '<g class="warn">…</g>'`, `warnLegend() -> html`, `warnBanner(code) -> html`.

- [ ] **Step 1:** `<script src="data/warnings.js"></script>`를 `data/today.js` 다음에 추가. `WARN` = 데이터가 있고 `YEAR`가 올해이고 `asof`가 지금(브라우저 시각)보다 7시간 이내면 그 데이터, 7시간 넘으면 `{stale: true}`.
- [ ] **Step 2:** `mapHTML`의 `</svg>` 앞에 `warnLayer()` — 묶음마다 `<g class="wi" data-i="{i}" transform="translate(x y) scale(k)">`(시안의 배지+그림, `role="button" aria-label="대설경보 · 고창군 외 5곳"`). 같은 묶음 자리에 여러 유형이 겹치면 x를 26px씩 옮긴다(화면 단위).
- [ ] **Step 3:** 크기 고정: `wireMap`의 `setVB` 뒤와 처음 그릴 때와 `resize` 때 `k = (vb[2] / svg.clientWidth) * 24 / 26`로 `.wi`마다 scale 갱신.
- [ ] **Step 4:** 아이콘 클릭 시 기존 `.pop` 스타일로 `대설경보 · 고창·부안·정읍 외 3곳 · 09:00 기준` 표시(지역 클릭 핸들러보다 먼저 `ev.target.closest('.wi')` 확인).
- [ ] **Step 5:** `legendHTML` 바로 뒤에 `warnLegend()`: 경보 있으면 `● 지금 내려진 경보 · HH:MM 기준 · 기상청 날씨누리`(링크 `https://www.weather.go.kr/w/special-report/overall.do`), 없으면 `지금 내려진 경보 없음 (HH:MM 기준)`, stale이면 `경보 정보 갱신 지연`. CSP는 링크만이라 변경 없음.
- [ ] **Step 6:** `V.region`의 `<h1 class="title">` 뒤에 `warnBanner(code)`: `⚠ 지금 대설경보 · 한파경보 (일부 지역) · 12/29 09:00 기준, 기상청` (시안 `warn_region_mobile.png` 모양, 배경 `#FBE9E7`, 글자 `#6E1410`). `partial`인 유형 뒤에만 `(일부 지역)`.
- [ ] **Step 7: 확인** — 로컬 서버(`python3 -m http.server` in docs/climate-map)와 Playwright로: ① 초기값에서 `지금 내려진 경보 없음` 문구, 아이콘 0개 ② 테스트용 warnings.js(고창 대설 + 강원 한파)로 아이콘 2개, 확대 버튼 2번 뒤 아이콘의 화면 지름이 22~26px ③ 고창군 페이지 배너 ④ `asof`를 8시간 전으로 바꾸면 아이콘 0개 + `갱신 지연` ⑤ CSP 서버(`python3 $SC/csp_srv.py docs/climate-map docs/climate-map/vercel.json`)에서 콘솔 오류 0. 스크린샷 3장을 사용자에게 보낸다.
- [ ] **Step 8:** 커밋 `경보: 지도 아이콘·동네 페이지 표시`

### Task 7: 마무리
- [ ] 전체 테스트, 브랜치 push, PR 생성(설명에 서울·광역시 권역 표가 추정임, 첫 실행은 머지 후 수동 실행으로 확인한다고 적음). 머지는 사용자가 "머지해줘" 할 때만. 머지 후 `warnings.yml` 수동 실행 → 로그와 라이브 `data/warnings.js` 확인.
