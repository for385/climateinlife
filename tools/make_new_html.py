# 새 디자인 시안(docs/climate-map/new.html)을 main.html에서 만든다: python3 tools/make_new_html.py docs/climate-map/main.html docs/climate-map/new.html
import sys
src, dst = sys.argv[1], sys.argv[2]
s = open(src).read()
def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:80]); s = s.replace(a, b)

rep('<meta name="theme-color" content="#17395E" />', '<meta name="theme-color" content="#0E2A47" />\n<meta name="robots" content="noindex" /><!-- 새 디자인 시안: 의견을 받는 동안 검색에 안 나오게 -->')

CSS = r"""
  /* ════════ 새 디자인(시안): 지도 중심 · 남색 메뉴 · FEMA형 색 ════════ */
  .demo-note { background: #E4EBF3; color: #0E2A47; } .demo-note a { color: #17395E; }
  :root { --navy: #0E2A47; --navy2: #17395E; --bg: #F2F4F7; }
  body { background: #EEF5FC; }
  .bgcredit { position: fixed; left: 10px; bottom: 8px; z-index: 5; margin: 0; }
  @media (max-width: 1023px) { .bgcredit { position: static; display: inline-block; margin: 0 14px 16px; } }
  header.top { background: var(--navy); border-bottom: 0; }
  .top-in { max-width: 1440px; gap: 10px 20px; }
  .brand { color: #fff; margin-right: 0; }
  .brand svg path { fill: #8FD0A6; } .brand svg circle { fill: var(--navy); }
  nav.tabsnav { display: flex; gap: 4px; margin-right: auto; }
  nav.tabsnav a { color: #D6E0EC; text-decoration: none; font-size: 14.5px; font-weight: 700; padding: 7px 12px; border-radius: 8px; white-space: nowrap; }
  nav.tabsnav a:hover { background: var(--navy2); color: #fff; }
  nav.tabsnav a[aria-current="page"] { background: #fff; color: var(--navy); }
  header .search { margin: 0; width: 300px; }
  header .search input { border-color: transparent; padding: 7px 12px 7px 34px; font-size: 14px; }
  header .yrs { display: flex; gap: 6px; } header .yrs a { color: #D6E0EC; font-size: 13px; font-weight: 700; text-decoration: none; }
  header .yrs a[aria-current="true"] { color: #fff; text-decoration: underline; }
  :focus-visible { outline-color: #2F6FD0; }
  header :focus-visible { outline-color: #fff; }
  main { max-width: 1440px; }
  .stage { display: grid; grid-template-columns: minmax(0, 1fr) 440px; gap: 16px; align-items: start; }   /* 오른쪽 칸 = 아래 책 소개 칸과 같은 폭 */
  .mapcard { padding: 4px 0 0; background: transparent; border: 0; box-shadow: none; }
  .mapcard .mapflex { grid-template-columns: 92px minmax(0, 1fr); }
  .mapcard .mapwrap svg.map { max-height: calc(100vh - 215px); min-height: 480px; }
  .hzbtns .hzt { font-size: 12px; font-weight: 800; color: var(--muted); margin: 2px 0 2px 2px; }
  .hzbtns button[aria-pressed="true"] { background: var(--navy); border-color: var(--navy); }
  .hzbtns button { border-color: #C9D2DD; }
  .hzbtns button:hover { border-color: var(--navy); }
  .mapwrap .legend.ov { position: absolute; left: 6px; top: 26px; bottom: auto; margin: 0; flex-direction: column; align-items: flex-start; gap: 3px; background: rgba(255,255,255,.94); border: 1px solid var(--line); border-radius: 10px; padding: 8px 10px; box-shadow: 0 2px 8px rgba(14,42,71,.12); }
  .legend.ov b { margin-bottom: 2px; }
  .mapbtns button { border-color: #C9D2DD; color: var(--navy); }
  svg.map .wi { filter: drop-shadow(0 1px 2px rgba(0,0,0,.55)); }
  .mapcard svg.map { filter: drop-shadow(0 2px 5px rgba(14,42,71,.28)); }   /* 옅은 색(매우 낮음)이 눈 배경에 묻히지 않게 */
  .map path.rgn.sel { stroke: #111; stroke-width: 3.5px; }
  .panel { padding: 0; }   /* 요약 창은 내용만큼 늘어남(안쪽 스크롤 없음) */
  .panel .phd { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; padding: 16px 18px 12px; border-bottom: 1px solid var(--line); }
  .panel .phd h2 { font-size: 21px; margin: 0; }
  .panel .phd small { display: block; font-size: 13px; color: var(--muted); font-weight: 400; margin-top: 2px; }
  .panel .x { border: 0; background: var(--meteor); border-radius: 8px; width: 32px; height: 32px; font-size: 18px; cursor: pointer; flex: none; }
  .panel .pbd { padding: 14px 18px 18px; }
  .panel .warnban { margin: 0 0 12px; }
  .panel .k2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 14px; }
  .panel .k2 > div { background: var(--bg); border-radius: 12px; padding: 10px 12px; }
  .panel .k2 .k { font-size: 13px; color: var(--muted); }
  .panel .k2 .n { font-size: 28px; font-weight: 800; line-height: 1.2; }
  .panel .k2 .n small { font-size: 14px; font-weight: 700; }
  .panel h3 { font-size: 15px; margin: 14px 0 6px; }
  .panel h3 small { font-weight: 400; font-size: 12px; color: var(--muted); margin-left: 4px; }
  .panel .hbar .fill { background: #4C6EB8; }
  .panel .chart rect.bar { fill: #4C6EB8; }
  .panel ul.recent { list-style: none; }
  .panel ul.recent li { padding: 7px 0; border-top: 1px solid var(--line); font-size: 14px; line-height: 1.5; }
  .panel ul.recent .date { color: var(--muted); font-variant-numeric: tabular-nums; margin-right: 6px; }
  .panel ul.recent .hz { margin-right: 6px; }
  .panel .btn { background: var(--navy); font-size: 15px; padding: 11px 12px; border-radius: 10px; }
  .panel .hint { font-size: 13px; color: var(--muted); background: var(--bg); border-radius: 10px; padding: 9px 12px; margin-bottom: 12px; }
  .panel { box-shadow: 0 10px 30px rgba(14,42,71,.16); border: 0; }
  .card { border-color: transparent; box-shadow: 0 4px 18px rgba(14,42,71,.08); }
  .mapcard.card { box-shadow: none; }
  .below { display: grid; grid-template-columns: minmax(0, 1fr) 440px; gap: 16px; margin-top: 16px; align-items: stretch; }   /* 오늘의 피해·책 소개 높이 같게 */
  .below > .today { max-height: none !important; min-height: 0 !important; }
  .vsec { margin-bottom: 18px; }
  .vbars { display: flex; align-items: stretch; gap: 6px; height: 230px; overflow-x: auto; padding: 8px 2px 2px; scrollbar-width: thin; }
  .vwrap { position: relative; }
  .vwrap::before, .vwrap::after { content: ""; position: absolute; top: 0; bottom: 0; width: 44px; pointer-events: none; opacity: 0; transition: opacity .2s; z-index: 1; }
  .vwrap::before { left: 0; background: linear-gradient(90deg, #fff, rgba(255,255,255,0)); }
  .vwrap::after { right: 0; background: linear-gradient(270deg, #fff, rgba(255,255,255,0)); }
  .vwrap.more-l::before, .vwrap.more-r::after { opacity: 1; }
  .vhint { display: none; font-size: 12px; color: var(--muted); margin: 2px 0 0; text-align: right; }
  .vwrap.more-r + .vhint, .vwrap.more-l + .vhint { display: block; }
  .vbar { flex: 1 0 34px; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; text-decoration: none; color: var(--galaxy); border-radius: 8px; padding: 0 2px 4px; }
  .vbar .bw { flex: 1 1 auto; min-height: 0; width: 100%; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; }
  .vbar .v { font-size: 12px; font-variant-numeric: tabular-nums; color: var(--muted); margin-bottom: 3px; }
  .vbar .b { width: 72%; max-width: 46px; background: #A9BCE2; border-radius: 6px 6px 0 0; min-height: 2px; }
  .vbar .l { font-size: 13px; margin-top: 6px; white-space: nowrap; }
  .vbar:hover .b { background: #4C6EB8; }
  .vbar.on .b { background: var(--navy); } .vbar.on .v, .vbar.on .l { color: var(--navy); font-weight: 800; }
  .vsec + .flow > .crumb { display: none; }
  @media (max-width: 1180px) { header .search { width: 220px; } nav.tabsnav a { padding: 7px 8px; } }
  @media (max-width: 1023px) {
    .stage { grid-template-columns: 1fr; }
    .panel { position: static; max-height: none; }
    .panel.sheet { position: fixed; left: 0; right: 0; bottom: 0; top: auto; z-index: 40; max-height: 68vh; border-radius: 16px 16px 0 0; box-shadow: 0 -8px 30px rgba(14,42,71,.28); }
    .panel.sheet::before { content: ""; display: block; width: 40px; height: 4px; border-radius: 2px; background: #C9D2DD; margin: 8px auto 0; }
    .below { grid-template-columns: 1fr; }
    .top-in { flex-wrap: wrap; }
    nav.tabsnav { order: 3; width: 100%; overflow-x: auto; margin: 0; }
    header .search { margin-left: auto; }
  }
  @media (max-width: 599px) {
    header.top { position: sticky; }
    header .search { width: 100%; order: 2; }
    .mapcard .mapflex { grid-template-columns: 1fr; }
    .mapcard .mapwrap svg.map { min-height: 0; max-height: 62vh; }
    .hzbtns .hzt { display: none; }
    .mapcard .mapbtns { top: 6px; bottom: auto; }
    .mapwrap .legend.ov { position: static; flex-direction: row; flex-wrap: wrap; box-shadow: none; border: 0; padding: 8px 0 0; background: none; }
    .menu-btn { display: none; }
  }
"""
rep("</style>", CSS + "</style>")

# 색: FEMA형 5단계(낮음 파랑 → 높음 빨강), 0일은 연회색. 5분위로 나눈다
rep("""  return `<div class="legend" aria-label="범례"><b>피해 발생일</b>` + legendRanges(breaks).map((t, i) => `<span><span class="sw ${i ? '' : 'zero'}" style="background:${i ? SHADE[i] : HATCH}"></span>${['없음', '매우 낮음', '낮음', '보통', '높음', '매우 높음'][i]} <span class="note" style="margin:0">${/이상$/.test(t) ? t.replace(' 이상', '일 이상') : t + '일'}</span></span>`).join('') + `</div>`;""",
    """  const n = SHADE.length - 1;   // 높은 단계가 위
  return `<div class="legend ov" aria-label="범례"><b>피해 발생일</b>` + legendRanges(breaks).reverse().map((t, i) => `<span><span class="sw ${i === n ? 'zero' : ''}" style="background:${n - i ? SHADE[n - i] : HATCH}"></span>${['매우 높음', '높음', '보통', '낮음', '매우 낮음', '없음'][i]} <span class="note" style="margin:0">${/이상$/.test(t) ? t.replace(' 이상', '일 이상') : t + '일'}</span></span>`).join('') + `</div>`;""")

# 상단: 남색 바 + 탭 + 검색
rep("""function renderTop(route) {
  document.getElementById('top').innerHTML = `""", """const TAB_OF = { main: 'main', provinces: 'provinces', province: 'provinces', hazards: 'hazards', hazard: 'hazards', trend: 'trend', about: 'about' };
function renderTop(route) {
  const cur = TAB_OF[route] || '';
  const tab = (k, p, t) => `<a href="${link(p)}" ${cur === k ? 'aria-current="page"' : ''}>${t}</a>`;
  document.getElementById('top').innerHTML = `
    <a class="brand" href="${link('/')}"><svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2C7.6 2 4 5.5 4 9.9 4 15.5 12 22 12 22s8-6.5 8-12.1C20 5.5 16.4 2 12 2z"/><circle cx="12" cy="10" r="3.2"/></svg>우리동네 기후위험 지도</a>
    <nav class="tabsnav" aria-label="화면">${tab('main', '/', '전국 지도')}${tab('provinces', '/provinces', '광역별')}${tab('hazards', '/hazards', '재해 유형별')}${tab('trend', '/trend', '추이')}${tab('about', '/about', '자료·방법')}</nav>
    ${YEARS.length > 1 ? `<span class="yrs">${YEARS.map(y => `<a href="#/?year=${y}" ${y === YEAR ? 'aria-current="true"' : ''}>${y}년</a>`).join('')}</span>` : ''}
    ${searchHTML()}`;
  wireSearch();
}
function renderTopOld(route) {
  document.getElementById('top').innerHTML = `""")
rep('placeholder="시군구 이름으로 찾기 (예: 남원, 해운대, 중구)"', 'placeholder="지역 찾기 (예: 남원, 해운대)"')
rep("""  document.addEventListener('click', e => { if (!e.target.closest('.search')) box.hidden = true; });""",
    """  box.addEventListener('click', () => { box.hidden = true; q.value = ''; });
  if (!window.__sugg) { window.__sugg = 1; document.addEventListener('click', e => { if (!e.target.closest('.search')) { const b = document.getElementById('sugg'); if (b) b.hidden = true; } }); }""")

# 지도 클릭: 팝업 대신 오른쪽 창(opt.onPick)
rep("""    const p = ev.target.closest('path.rgn'); closePop(); if (!p) return;
    p.classList.add('sel'); p.parentNode.insertBefore(p, svg.querySelector('path.mesh'));""",
    """    const p = ev.target.closest('path.rgn'); closePop(); if (!p) return;
    p.classList.add('sel'); p.parentNode.insertBefore(p, svg.querySelector('path.mesh'));
    if (opt.onPick) { opt.onPick(p.dataset.code); return; }""")

# 새 화면: 광역별 · 재해 유형별 = 세로 막대(누르면 아래에 그 정보)
rep("V.region = ([code]) => {", r"""function vbars(rows, sel, href) {
  const max = Math.max(1, ...rows.map(r => r[1]));
  return `<div class="vwrap"><div class="vbars">` + rows.map(([label, v, key]) => `<a class="vbar ${key === sel ? 'on' : ''}" href="${href(key)}" ${key === sel ? 'aria-current="true"' : ''} title="${label} ${v}일"><span class="bw"><span class="v">${v}</span><span class="b" style="height:${(v / max * 82).toFixed(1)}%"></span></span><span class="l">${label}</span></a>`).join('') + `</div></div><p class="vhint">← 옆으로 밀어서 더 보기 →</p>`;
}
function wireVbars() {   // 막대가 넘치면 가려진 쪽 끝을 흐리게, 고른 막대가 보이게
  document.querySelectorAll('.vwrap').forEach(w => {
    const sc = w.querySelector('.vbars');
    const upd = () => { w.classList.toggle('more-l', sc.scrollLeft > 4); w.classList.toggle('more-r', sc.scrollLeft + sc.clientWidth < sc.scrollWidth - 4); };
    const on = sc.querySelector('.vbar.on');
    if (on && sc.scrollWidth > sc.clientWidth) sc.scrollLeft = Math.max(0, on.offsetLeft - sc.clientWidth / 2 + on.offsetWidth / 2);
    sc.addEventListener('scroll', upd, { passive: true }); upd();
  });
}
addEventListener('resize', () => wireVbars && document.querySelectorAll('.vwrap').forEach(w => w.querySelector('.vbars').dispatchEvent(new Event('scroll'))));
const provRows = () => SIDO_ORDER.map(s => [s, nDays(evs({ sido: s })), s]).sort((a, b) => b[1] - a[1]);
const hazRows = () => HAZ.map(h => [h, Object.values(byRegion(evs({ hz: h }))).reduce((a, b) => a + b, 0), h]).filter(x => x[1] > 0).sort((a, b) => b[1] - a[1]);
V.provinces = () => V.province([provRows()[0][0]]);
V.hazards = () => V.hazard([hazRows()[0][0]]);

V.region = ([code]) => {""")
rep("V.trend = () => {", r"""{ const P0 = V.province, H0 = V.hazard;
  V.province = ([sido]) => { if (!SIDO_ORDER.includes(sido)) sido = provRows()[0][0]; P0([sido]);
    app.insertAdjacentHTML('afterbegin', `<section class="card vsec"><h2>광역지자체별 피해 발생일</h2><p class="sub">${PERIOD} · 시군구 합계 · 막대를 누르면 아래에 그 광역 정보</p>${vbars(provRows(), sido, k => link('/province/' + k))}</section>`); };
  V.hazard = ([hz]) => { if (!HAZ.includes(hz)) hz = hazRows()[0][0]; H0([hz]);
    app.insertAdjacentHTML('afterbegin', `<section class="card vsec"><h2>재해 유형별 피해 발생일</h2><p class="sub">${PERIOD} · 시군구 합계 · 막대를 누르면 아래에 그 유형 정보</p>${vbars(hazRows(), hz, k => link('/hazard/' + k))}</section>`); }; }

V.trend = () => {""")



# 메인: 지도 + 오른쪽 요약 창
a = s.index("V.main = () => {"); b = s.index("function vbars(rows, sel, href) {")
s = s[:a] + r"""V.main = () => {
  const list = evs(); const vals = byRegion(list); const br = quantBreaks(Object.values(vals));   // 색 구간은 전체 유형 기준으로 고정
  let selHz = HAZ.includes(S.q.get('hz')) ? S.q.get('hz') : '';
  let selR = REG_BY[S.q.get('r')] ? S.q.get('r') : '';
  const hzCount = h => list.filter(e => e.hz === h).length;
  const hzBtns = `<div class="hzt">재해 유형</div>` + [['', '전체', nDays(list)], ...HAZ.map(h => [h, h, hzCount(h)])]
    .map(([k, t, n]) => `<button type="button" data-hz="${k}" aria-pressed="${k === selHz}" ${k && !n ? 'disabled' : ''} title="${k ? `${k}${HAZ_NOTE[k] ? '(' + HAZ_NOTE[k] + ')' : ''}` : '모든 유형'} 피해 발생일 시군구 합계 ${n}일">${t}<small>${n}</small></button>`).join('');
  app.innerHTML = `
    <p class="lead"><b>${PERIOD}</b>, <span id="leadHz">${selHz ? `<b>${selHz}</b> ` : '기후 재해 '}</span>피해가 일어난 날을 시군구별로 세었습니다. <span class="note">뉴스로 확인된 피해만 셉니다.</span></p>
    <div class="stage">
      <section class="card mapcard" aria-label="지도">
        <div class="mapflex">
          <div class="hzbtns" role="group" aria-label="재해 유형으로 지도 바꾸기">${hzBtns}</div>
          <div class="mapwrap" id="mw">${mapHTML('m1', vals, br, true)}${MAPBTNS}${legendHTML(br)}</div>
        </div>
        ${warnLegend('시군구를 누르면 그 동네 요약이 나옵니다.')}
      </section>
      <aside class="card panel" id="panel" aria-live="polite"></aside>
    </div>
    <div class="below">${TODAY ? todayHTML() : ''}${booksHTML()}</div>`;
  wireBooks();
  const shown = { ...vals };
  const recent = l => l.slice().sort((a, b) => b.m - a.m || b.d - a.d);
  const hzRows = l => HAZ.map(h => [h, nDays(l.filter(e => e.hz === h)), h]).filter(x => x[1] > 0).sort((a, b) => b[1] - a[1]);
  const pane = document.getElementById('panel');
  const drawPanel = () => {
    const narrow = innerWidth < 1024;
    if (!selR) {
      const l = evs({ hz: selHz }); const v = selHz ? byRegion(l) : vals;
      const prov = SIDO_ORDER.map(s => [s, nDays(l.filter(e => REG_BY[e.code].sidoShort === s)), s]).filter(x => x[1] > 0).sort((a, b) => b[1] - a[1]);
      pane.classList.remove('sheet');
      pane.innerHTML = `<div class="phd"><div><h2>전국 ${selHz ? esc(selHz) + ' ' : ''}요약</h2><small>${PERIOD}</small></div></div><div class="pbd">
        <div class="k2"><div><div class="k">피해 발생일 합계</div><div class="n">${Object.values(v).reduce((a, b) => a + b, 0)}<small>일</small></div></div>
          <div><div class="k">피해가 난 시군구</div><div class="n">${Object.values(v).filter(x => x > 0).length}<small>곳 / 229</small></div></div></div>
        <h3>광역지자체별<small>시군구 합계 · 누르면 광역 화면</small></h3><div class="pprov">${hbars(prov, k => link('/province/' + k, { hz: selHz }), { isNew: k => l.some(e => e.new && REG_BY[e.code].sidoShort === k) })}</div>
        ${selHz ? '' : `<h3>재해 유형별<small>시군구 합계 · 누르면 유형 화면</small></h3><div class="pprov">${hbars(HAZ.map(h => [h, Object.values(byRegion(evs({ hz: h }))).reduce((a, b) => a + b, 0), h]).filter(x => x[1] > 0).sort((a, b) => b[1] - a[1]), k => link('/hazard/' + k), { isNew: k => list.some(e => e.new && e.hz === k) })}</div>`}
      </div>`;
      return;
    }
    const r = REG_BY[selR]; const all = evs({ code: selR }); const l = all.filter(e => !selHz || e.hz === selHz);
    const nArt = l.reduce((a, e) => a + e.articles.length, 0); const mon = byMonth(l);
    pane.classList.toggle('sheet', narrow);
    pane.innerHTML = `<div class="phd"><div><h2>${r.name}</h2><small>${r.sido}${selHz ? ` · ${esc(selHz)}만` : ''} · ${PERIOD}</small></div><button class="x" id="pX" aria-label="요약 닫기">×</button></div><div class="pbd">
      ${warnBanner(selR)}
      <div class="k2"><div><div class="k">피해 발생일</div><div class="n">${nDays(l)}<small>일</small></div></div>
        <div><div class="k">관련 기사</div><div class="n">${nArt}<small>건</small></div></div></div>
      ${!selHz && hzRows(all).length ? `<h3>재해 유형별<small>피해 발생일</small></h3>${hbars(hzRows(all), k => link('/region/' + selR, { hz: k }))}` : ''}
      <h3>월별 피해 발생일</h3><div class="chart">${colChart({ cats: MONTHS.map((m, i) => [0, 5, 11].includes(i) ? m : ''), vals: mon, partialIdx: FINAL ? -1 : NOW.m - 1, w: 340, h: 96, small: true, tipFn: i => `${i + 1}월: ${mon[i]}일` }).replace(/#5F9479/g, '#4C6EB8').replace(/#93BFA2/g, '#9FB4DE')}</div>
      <h3>최근 사건</h3>${l.length ? `<ul class="recent">${recent(l).slice(0, 3).map(e => `<li><span class="date">${fmtDate(e)}</span><b class="hz">${esc(e.hz)}</b>${esc(e.summary)}</li>`).join('')}</ul>` : `<p class="note">${PERIOD}에 집계된 피해 보도가 없습니다.</p>`}
      <a class="btn full" href="${link('/region/' + selR, { hz: selHz })}">지역 상세정보 보기 →</a>
    </div>`;
    document.getElementById('pX').onclick = () => pick(''); };
  const mark = () => document.querySelectorAll('#m1 path.rgn').forEach(p => { const on = p.dataset.code === selR; p.classList.toggle('sel', on); if (on) p.parentNode.insertBefore(p, p.parentNode.querySelector('path.mesh')); });
  const pick = code => { selR = code; history.replaceState(null, '', link('/', { hz: selHz, r: selR })); mark(); drawPanel(); };
  const paint = () => {
    const v = selHz ? byRegion(evs({ hz: selHz })) : vals;
    Object.assign(shown, v);
    document.querySelectorAll('#m1 path.rgn').forEach(p => p.setAttribute('fill', SHADE[level(shown[p.dataset.code], br)]));
    document.querySelectorAll('.hzbtns button').forEach(b => b.setAttribute('aria-pressed', b.dataset.hz === selHz));
    document.getElementById('leadHz').innerHTML = selHz ? `<b>${esc(selHz)}</b> ` : '기후 재해 ';
    drawPanel();
  };
  document.querySelectorAll('.hzbtns button').forEach(b => b.onclick = () => {
    selHz = b.dataset.hz === selHz ? '' : b.dataset.hz;
    history.replaceState(null, '', link('/', { hz: selHz, r: selR }));
    document.querySelectorAll('#mw .pop').forEach(p => p.remove());
    paint();
  });
  wireMap(document.getElementById('mw'), shown, { hz: () => selHz, onPick: pick });
  paint(); mark(); fitMap();
};
function fitMap() {   // PC: 지도를 오른쪽 요약 창 높이만큼 키워 둘의 아래끝을 맞춘다(지도 밑 빈칸 없게). 동네를 골라 창이 짧아져도 지도는 그대로
  const svg = document.querySelector('.mapcard svg.map'), card = document.querySelector('.mapcard'), pane = document.getElementById('panel');
  if (!svg || !pane) return; svg.style.maxHeight = '';
  if (innerWidth < 1024) return;
  const need = pane.offsetHeight - (card.offsetHeight - svg.getBoundingClientRect().height);
  if (need > svg.getBoundingClientRect().height) svg.style.maxHeight = Math.round(need) + 'px';
}
addEventListener('resize', () => { if (document.querySelector('.mapcard')) fitMap(); });
if (document.fonts) document.fonts.ready.then(() => { if (document.querySelector('.mapcard')) fitMap(); });

""" + s[b:]

# 같은 화면에서 r·hz만 바뀌면(검색·상위 5곳·유형 막대) 다시 그린다(확대 상태는 처음으로)
# ── 시안 3: 특보 아이콘·0일 빗금·휴대폰 헤더·평균 비교·상자형 하위 화면·배경 레이어 ──
rep("</style>", """  body:not(.home) { background: linear-gradient(180deg, #DCEBF8 0, #EAF3FB 380px, #F4F8FD 100%); }
  .flow { margin-bottom: 16px; }
  .flow > :last-child { margin-bottom: 0; }
  .flow table.ev { border: 0; border-radius: 0; }
  .warnline .key { margin-left: 3px; }
  .panel .cmp { font-size: 13.5px; color: var(--galaxy); background: #EEF3FA; border-radius: 10px; padding: 8px 12px; margin: -6px 0 12px; }
  .panel .cmp b { color: var(--navy); }
  .pprov .hbars { gap: 0; } .pprov .hbar { padding: 1px 6px; font-size: 13.5px; } .pprov .hbar .fill { height: 11px; } .pprov .hbar .v { font-size: 12.5px; }   /* 17줄이라 촘촘하게 */
  .sbtn { display: none; }
  @media (max-width: 599px) {
    .demo-note { font-size: 12px; padding: 5px 10px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .top-in { padding: 8px 14px 6px; gap: 6px 10px; }
    .sbtn { display: inline-flex; align-items: center; justify-content: center; margin-left: auto; width: 38px; height: 38px; border: 0; border-radius: 10px; background: var(--navy2); cursor: pointer; }
    header .search { display: none; }
    header.top.sopen .search { display: block; }
    nav.tabsnav a { padding: 6px 10px; font-size: 14px; }
    .lead { font-size: 14px; margin-bottom: 6px; } .lead .note { display: none; }
    main { padding-top: 10px; }
  }
</style>""")
rep("""    ${searchHTML()}`;
  wireSearch();""", """    <button class="sbtn" id="sBtn" aria-label="지역 찾기" aria-expanded="false"><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="#fff" stroke-width="2.4"/><path d="M15.5 15.5 21 21" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/></svg></button>${searchHTML()}`;
  wireSearch();
  document.getElementById('sBtn').onclick = () => { const h = document.querySelector('header.top'); const o = h.classList.toggle('sopen'); document.getElementById('sBtn').setAttribute('aria-expanded', o); if (o) document.getElementById('q').focus(); };""")
rep("  const pane = document.getElementById('panel');", """  const cmp = n => {   // 전국 시군구와 견주기(지금 고른 유형 기준)
    const v = Object.values(selHz ? byRegion(evs({ hz: selHz })) : vals); const avg = v.reduce((a, b) => a + b, 0) / v.length;
    if (!n) return `전국 시군구 평균 ${avg.toFixed(1)}일 · 이 기간 피해 보도 없음`;
    const r = n / avg, rank = 1 + v.filter(x => x > n).length;
    return `전국 ${v.length}곳 중 <b>${rank}위</b> · 평균 ${avg.toFixed(1)}일${r >= 1.1 ? `의 <b>${r.toFixed(1)}배</b>` : r <= .9 ? '보다 적음' : '과 비슷'}`; };
  const pane = document.getElementById('panel');""")
rep("""        <div><div class="k">관련 기사</div><div class="n">${nArt}<small>건</small></div></div></div>""", """        <div><div class="k">관련 기사</div><div class="n">${nArt}<small>건</small></div></div></div>
      <p class="cmp">${cmp(nDays(l))}</p>""")
rep("function render() {", """function boxify() {   // 하위 화면: 상자 밖에 떠 있는 제목·설명·필터·목록을 이어지는 것끼리 흰 상자로 묶는다
  const stop = el => el.matches('.card, .vsec, .kpis, .two, .grid-main, details.prov, .empty');
  let box = null;
  for (const el of [...app.children]) {
    if (stop(el)) { box = null; continue; }
    if (!box) { box = document.createElement('section'); box.className = 'card flow'; el.before(box); }
    box.appendChild(el);
  }
}
function render() {""")
rep("""document.body.classList.toggle('home', home);
""", """document.body.classList.toggle('home', home); if (!home) { boxify(); wireVbars(); }
""")
open(dst, 'w').write(s)
print('ok', len(s))
