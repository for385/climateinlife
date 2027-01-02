// 《절대 지켜, 사라지는 섬!》 절별 PDF 만들기.
// 사이트를 띄운 뒤(예: docs/climate-map에서 python3 -m http.server 8765) 실행한다.
//   node tools/book2-pdf.js http://localhost:8765/main.html
// 결과: docs/climate-map/pdf/book2/<절 id>.pdf, 용어 카드 terms.pdf (data/book2.js를 고치면 다시 만든다)
const { chromium } = require('playwright');
const path = require('path'), fs = require('fs');
(async () => {
  const base = process.argv[2] || 'http://localhost:8765/main.html';
  const out = path.join(__dirname, '..', 'docs', 'climate-map', 'pdf', 'book2');
  fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch(), p = await b.newPage();
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  // 책 자료(data/book2.js)는 절 화면을 열 때 읽으므로 절 하나를 먼저 연다
  await p.goto(base + '#/book/1-1'); await p.waitForFunction(() => typeof BOOK_UNITS !== 'undefined', null, { timeout: 20000 });
  const ids = await p.evaluate(() => BOOK_UNITS.map(u => u.id).concat('terms'));
  for (const id of ids) {
    await p.goto(`${base}#/book/${id}/print`); await p.waitForSelector('.bkp-pg'); if (await p.evaluate(() => !location.hash.includes('/print'))) throw new Error(id + ' 인쇄 화면이 열리지 않음');
    await p.evaluate(() => document.fonts.ready);
    const f = path.join(out, id + '.pdf');
    await p.pdf({ path: f, format: 'A4', printBackground: true, preferCSSPageSize: true, displayHeaderFooter: true, headerTemplate: '<span></span>',
      footerTemplate: '<div style="width:100%;text-align:right;padding-right:14mm;font-size:9px;color:#5A6B80;font-family:Pretendard,sans-serif"><span class="pageNumber"></span> / <span class="totalPages"></span></div>' });
    console.log(id, Math.round(fs.statSync(f).size / 1024) + 'KB');
  }
  await b.close();
  if (errs.length) { console.error('page errors:', errs); process.exit(1); }
})();
