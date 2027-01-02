import json

from collector import region_pages as rp

REG = [{'code': '11010', 'sido': '서울특별시', 'sidoShort': '서울', 'name': '종로구'},
       {'code': '11020', 'sido': '서울특별시', 'sidoShort': '서울', 'name': '중구'},
       {'code': '29010', 'sido': '세종특별자치시', 'sidoShort': '세종', 'name': '세종시'}]


def _site(tmp_path):
    (tmp_path / 'data').mkdir()
    (tmp_path / 'korea-sigungu.js').write_text('window.KOREA_SGG = ' + json.dumps({'regions': REG}, ensure_ascii=False) + ';', encoding='utf-8')
    ev = [{'code': '11010', 'm': 7, 'd': 1, 'hz': '호우', 'summary': '도로 <침수>', 'articles': [{'title': 't', 'press': 'KBS', 'link': 'https://e.com/a?x=1&y=2', 'm': 7, 'd': 1}]},
          {'code': '11010', 'm': 7, 'd': 1, 'hz': '강풍', 'summary': '간판 떨어짐', 'articles': []},
          {'code': '11020', 'm': 8, 'd': 3, 'hz': '폭염', 'summary': '온열질환', 'articles': []},
          {'code': '11020', 'm': 8, 'd': 4, 'hz': '폭염', 'summary': '온열질환', 'articles': []}]
    (tmp_path / 'data' / 'news-2026.js').write_text('window.CLIMATE_NEWS = ' + json.dumps({'year': 2026, 'final': True, 'updated': '2027-01-02 06:00', 'through': {'m': 12, 'd': 31}, 'events': ev}, ensure_ascii=False) + ';', encoding='utf-8')
    (tmp_path / 'data' / 'news-2027.js').write_text('window.CLIMATE_NEWS = ' + json.dumps({'year': 2027, 'final': False, 'updated': '2027-01-02 06:00', 'through': {'m': 1, 'd': 2}, 'events': []}) + ';', encoding='utf-8')
    return tmp_path


def test_build_pages_and_sitemap(tmp_path):
    site = _site(tmp_path)
    assert rp.build(site) == 3
    jongno = (site / 'data' / 'r' / '11010.html').read_text(encoding='utf-8')
    assert '<title>서울특별시 종로구 기후 재해 기록' in jongno
    assert '피해가 난 날은 <b>1일</b>' in jongno                      # 같은 날 호우·강풍은 하루
    assert '2번째로 많아요' in jongno                                  # 중구 2일 > 종로구 1일
    assert '&lt;침수&gt;' in jongno and '<침수>' not in jongno          # 요약은 이스케이프
    assert 'href="https://e.com/a?x=1&amp;y=2"' in jongno
    assert jongno.index('<h2>2026년</h2>') < jongno.index('<h2>2027년</h2>')   # 다 센 해가 먼저
    assert 'href="/r/11020"' in jongno and 'href="/r/11010"' not in jongno
    sejong = (site / 'data' / 'r' / '29010.html').read_text(encoding='utf-8')
    assert '피해는 없었어요' in sejong and '다른 시군구' not in sejong
    sm = (site / 'data' / 'sitemap.xml').read_text(encoding='utf-8')
    assert sm.count('<url>') == 4 and '<loc>https://climateinlife.kr/r/29010</loc>' in sm and '<lastmod>2027-01-02</lastmod>' in sm


def test_tie_rank():
    n = {'a': 2, 'b': 2, 'c': 5}
    assert rp.rank(n, ['a', 'b', 'c'], 'a') == (2, True)
    assert rp.rank(n, ['a', 'b', 'c'], 'c') == (1, False)
