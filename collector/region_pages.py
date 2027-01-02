"""시군구별 소개 페이지(data/r/<코드>.html 229개)와 data/sitemap.xml을 만든다.

지도(main.html)는 # 뒤 주소로 화면을 바꾸는 한 페이지라 검색 사이트에는 첫 화면 하나만 잡힌다.
동네마다 숫자와 최근 피해를 글로 적은 작은 페이지를 따로 두어 "포항 기후 재해" 같은 검색과
카카오톡 공유 미리보기에 동네 이름과 숫자가 나오게 한다. 주소는 vercel.json에서 /r/<코드>로 바꿔 보인다.

화면용 데이터(data/news-YYYY.js)만 읽는다. 기사 요약문(description)은 원래 저장하지 않으므로 여기에도 없다.
    python3 -m collector.region_pages
"""
from __future__ import annotations

import html
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'docs' / 'climate-map'
BASE = 'https://climateinlife.kr'
HAZ = ['태풍', '호우', '대설', '풍랑', '강풍', '낙뢰', '한파', '우박', '폭염', '산불', '가뭄', '기타']
RECENT = 8   # 최근 피해 기록 몇 건을 적을지


def _json_in(path: Path) -> dict:
    t = path.read_text(encoding='utf-8')
    return json.loads(t[t.index('{'):t.rindex('}') + 1])


def load(site: Path = SITE) -> tuple[list[dict], dict[int, dict]]:
    regions = _json_in(site / 'korea-sigungu.js')['regions']
    years = {}
    for p in sorted((site / 'data').glob('news-*.js')):
        m = re.fullmatch(r'news-(\d{4})\.js', p.name)
        if m:
            years[int(m.group(1))] = _json_in(p)
    return regions, years


def period(y: int, d: dict) -> str:
    th = d.get('through') or {'m': 12, 'd': 31}
    return f'{y}년 한 해' if d.get('final') else f'{y}년 1월 1일부터 {th["m"]}월 {th["d"]}일까지'


def year_stats(regions: list[dict], d: dict) -> dict:
    days, hz_days, evs = defaultdict(set), defaultdict(lambda: defaultdict(set)), defaultdict(list)
    for e in d.get('events', []):
        k = e['m'] * 100 + e['d']
        days[e['code']].add(k)
        hz_days[e['code']][e['hz']].add(k)
        evs[e['code']].append(e)
    n = {r['code']: len(days[r['code']]) for r in regions}
    return {'n': n, 'hz': hz_days, 'evs': evs}


def rank(n: dict, codes: list[str], code: str) -> tuple[int, bool]:
    v = n[code]
    others = [n[c] for c in codes]
    return 1 + sum(1 for x in others if x > v), sum(1 for x in others if x == v) > 1


def esc(s) -> str:
    return html.escape(str(s), quote=True)


CSS = """
*{box-sizing:border-box}body{margin:0;font-family:Pretendard,system-ui,sans-serif;color:#0E2A47;background:#E8F0F8;line-height:1.6}
a{color:#2C4F8F}header{background:#0E2A47;color:#fff;padding:14px 20px}header a{color:#fff;text-decoration:none;font-weight:800;font-size:17px}
main{max-width:860px;margin:20px auto;background:#fff;border:1px solid #DCE3EC;border-radius:20px;padding:28px 36px}
.crumb{font-size:14px;color:#7A8799}.crumb a{color:#7A8799}h1{font-size:30px;margin:6px 0 4px;line-height:1.3}
.lead{font-size:18px;color:#33475E;margin:10px 0 18px}.lead b{color:#0E2A47}
.go{display:inline-block;background:#0E2A47;color:#fff;text-decoration:none;font-weight:800;padding:12px 20px;border-radius:12px;margin:4px 0 8px}
section{border-top:1px solid #DCE3EC;padding:22px 0 6px;margin-top:18px}h2{font-size:20px;margin:0 0 10px}
.big{font-size:40px;font-weight:800;line-height:1.1}.big small{font-size:18px}.sub{color:#7A8799;font-size:14px;margin:2px 0 12px}
ul.hz{list-style:none;padding:0;margin:0;display:flex;flex-wrap:wrap;gap:6px 14px}ul.hz li{font-size:15px}ul.hz b{font-weight:800}
.mon{display:grid;grid-template-columns:repeat(12,1fr);gap:4px;align-items:end;height:90px;margin:14px 0 4px}
.mon i{display:block;background:#4C6EB8;border-radius:3px 3px 0 0;min-height:2px}.ml{display:grid;grid-template-columns:repeat(12,1fr);gap:4px;font-size:11px;color:#7A8799;text-align:center}
ol.ev{list-style:none;padding:0;margin:0}ol.ev li{padding:10px 0;border-top:1px solid #EDF1F5;font-size:15px}ol.ev .d{color:#7A8799;margin-right:8px}ol.ev .h{font-weight:800;margin-right:8px}
ol.ev .src{font-size:13px;color:#7A8799}.nb{display:flex;flex-wrap:wrap;gap:6px 12px;font-size:14px}
footer{max-width:860px;margin:0 auto 30px;padding:0 20px;font-size:13px;color:#7A8799}
@media(max-width:600px){main{margin:0;border-radius:0;border:0;padding:22px 18px}h1{font-size:25px}.lead{font-size:16px}}
"""


def page(r: dict, regions: list[dict], years: dict[int, dict], stats: dict[int, dict]) -> str:
    code, name, sido = r['code'], r['name'], r['sido']
    full = f'{sido} {name}' if sido != name else name
    allc = [x['code'] for x in regions]
    sib = [x for x in regions if x['sidoShort'] == r['sidoShort']]
    ys = sorted(years, reverse=True)
    main_y = next((y for y in ys if years[y].get('final')), ys[0])   # 첫 문장은 다 센 해 기준(연초에 숫자가 비지 않게)
    st = stats[main_y]
    n0 = st['n'][code]
    rk, tie = rank(st['n'], allc, code)
    if n0:
        lead = (f'{period(main_y, years[main_y])} 동안 뉴스로 확인된 기후 재해 피해가 난 날은 <b>{n0}일</b>이에요. '
                f'전국 {len(allc)}개 시군구 가운데 {"공동 " if tie else ""}{rk}번째로 많아요.')
        desc = (f'{period(main_y, years[main_y])} {name}에서 뉴스로 확인된 기후 재해 피해 발생일은 {n0}일, '
                f'전국 {len(allc)}곳 중 {"공동 " if tie else ""}{rk}위. 재해별 일수와 최근 피해 기록.')
    else:
        lead = f'{period(main_y, years[main_y])} 동안 뉴스로 확인된 기후 재해 피해는 없었어요.'
        desc = f'{period(main_y, years[main_y])} {name}의 기후 재해 피해 기록. 전국 {len(allc)}개 시군구 기후위험 지도.'
    url = f'{BASE}/r/{code}'
    mapu = f'{BASE}/main.html#/region/{code}'
    out = [f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8" /><meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{esc(full)} 기후 재해 기록 | 우리동네 기후위험 지도</title>
<meta name="description" content="{esc(desc)}" />
<link rel="canonical" href="{url}" />
<meta property="og:type" content="website" /><meta property="og:site_name" content="우리동네 기후위험 지도" />
<meta property="og:title" content="{esc(full)} 기후 재해 기록" /><meta property="og:description" content="{esc(desc)}" />
<meta property="og:url" content="{url}" /><meta property="og:image" content="{BASE}/img/og.png?v=2" />
<meta property="og:image:width" content="1200" /><meta property="og:image:height" content="630" /><meta property="og:locale" content="ko_KR" />
<meta name="twitter:card" content="summary_large_image" />
<link rel="icon" href="/img/favicon.svg" type="image/svg+xml" /><link href="/fonts/pretendard.css" rel="stylesheet" />
<style>{CSS}</style></head><body>
<header><a href="/main.html">우리동네 기후위험 지도</a></header>
<main>
<p class="crumb"><a href="/main.html">전국 지도</a> › <a href="/main.html#/province/{esc(r['sidoShort'])}">{esc(sido)}</a> › {esc(name)}</p>
<h1>{esc(full)} 기후 재해 기록</h1>
<p class="lead">{lead}</p>
<a class="go" href="{mapu}">지도에서 {esc(name)} 자세히 보기</a>"""]
    for y in [main_y] + [y for y in ys if y != main_y]:   # 다 센 해를 먼저, 세는 중인 해는 그다음
        s, d = stats[y], years[y]
        n = s['n'][code]
        rk, tie = rank(s['n'], allc, code)
        rks, ties = rank(s['n'], [x['code'] for x in sib], code)
        hz = sorted(((h, len(v)) for h, v in s['hz'][code].items()), key=lambda x: (-x[1], HAZ.index(x[0]) if x[0] in HAZ else 99))
        mon = [0] * 12
        for k in {e['m'] * 100 + e['d'] for e in s['evs'][code]}:
            mon[k // 100 - 1] += 1
        mx = max(mon) or 1
        out.append(f'<section><h2>{y}년</h2><p class="sub">{period(y, d)}</p>')
        out.append(f'<div class="big">{n}<small>일</small></div>')
        if n:
            out.append(f'<p class="sub">전국 {len(allc)}곳 중 {"공동 " if tie else ""}{rk}위'
                       + (f', {esc(r["sidoShort"])} {len(sib)}곳 중 {"공동 " if ties else ""}{rks}위' if len(sib) > 1 else '') + '</p>')
            out.append('<ul class="hz">' + ''.join(f'<li>{esc(h)} <b>{c}일</b></li>' for h, c in hz) + '</ul>')
            out.append('<div class="mon" aria-hidden="true">' + ''.join(f'<i style="height:{v / mx * 100:.0f}%"></i>' if v else '<span></span>' for v in mon) + '</div>')
            out.append('<div class="ml" aria-hidden="true">' + ''.join(f'<span>{m}월</span>' for m in range(1, 13)) + '</div>')
            out.append('<p class="sub" style="margin-top:6px">' + ', '.join(f'{m + 1}월 {v}일' for m, v in enumerate(mon) if v) + '</p>')
        else:
            out.append('<p class="sub">뉴스로 확인된 피해가 없었어요.</p>')
        out.append('</section>')
    recent = sorted((dict(e, y=y) for y in ys for e in stats[y]['evs'][code]), key=lambda e: (e['y'], e['m'], e['d']), reverse=True)[:RECENT]
    if recent:
        out.append('<section><h2>최근 피해 기록</h2><ol class="ev">')
        for e in recent:
            a = (e.get('articles') or [{}])[0]
            src = f' <a class="src" href="{esc(a["link"])}" rel="nofollow noopener" target="_blank">{esc(a.get("press", "기사"))}</a>' if a.get('link') else ''
            out.append(f'<li><span class="d">{e["y"]}년 {e["m"]}월 {e["d"]}일</span><span class="h">{esc(e["hz"])}</span>{esc(e.get("summary", ""))}{src}</li>')
        out.append('</ol></section>')
    if len(sib) > 1:
        out.append(f'<section><h2>{esc(sido)}의 다른 시군구</h2><div class="nb">'
                   + ''.join(f'<a href="/r/{x["code"]}">{esc(x["name"])}</a>' for x in sib if x['code'] != code) + '</div></section>')
    out.append(f"""</main>
<footer>뉴스 기사로 확인된 기후 재해 피해가 일어난 날을 시군구별로 센 기록이에요. 자동 판정이라 틀릴 수 있어요.
<a href="/main.html#/about">어떻게 셌나요</a></footer>
</body></html>
""")
    return '\n'.join(out)


def sitemap(regions: list[dict], updated: str) -> str:
    urls = [f'{BASE}/main.html'] + [f'{BASE}/r/{r["code"]}' for r in regions]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + ''.join(f'<url><loc>{u}</loc><lastmod>{updated}</lastmod></url>\n' for u in urls) + '</urlset>\n')


def build(site: Path = SITE) -> int:
    regions, years = load(site)
    if not years:
        return 0
    stats = {y: year_stats(regions, d) for y, d in years.items()}
    out = site / 'data' / 'r'
    out.mkdir(parents=True, exist_ok=True)
    for r in regions:
        (out / f'{r["code"]}.html').write_text(page(r, regions, years, stats), encoding='utf-8')
    upd = max((d.get('updated') or '')[:10] for d in years.values()) or '2026-12-31'
    (site / 'data' / 'sitemap.xml').write_text(sitemap(regions, upd), encoding='utf-8')
    return len(regions)


if __name__ == '__main__':
    print(build(), 'pages')
