"""네이버 뉴스 검색 API 응답(JSON)을 읽어 기사마다 판정 결과를 JSON Lines로 낸다.

    python3 -m collector.classify 응답.json [응답2.json ...] [--rules-only] [--strict] [--only-damage]

ANTHROPIC_API_KEY가 없거나 --rules-only면 규칙만 쓴다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

from .gazetteer import Gazetteer
from .pipeline import classify


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='기사 실제 피해 판정')
    ap.add_argument('files', nargs='+', help='네이버 뉴스 검색 API 응답 JSON 파일')
    ap.add_argument('--rules-only', action='store_true', help='LLM 없이 규칙만')
    ap.add_argument('--strict', action='store_true', help='소급 수집용 엄격 규칙')
    ap.add_argument('--only-damage', action='store_true', help='실제 피해 기사만 출력')
    ap.add_argument('--model', default=None, help='LLM 모델 ID(기본: CLIMATE_LLM_MODEL 또는 claude-haiku-5-5)')
    args = ap.parse_args(argv)

    client = None
    if not args.rules_only and (os.environ.get('ANTHROPIC_API_KEY') or os.environ.get('ANTHROPIC_AUTH_TOKEN')):
        import anthropic
        client = anthropic.Anthropic()

    gaz = Gazetteer()
    seen: set[str] = set()
    stats: Counter = Counter()
    for path in args.files:
        with open(path, encoding='utf-8') as f:
            items = json.load(f).get('items', [])
        for item in items:
            key = item.get('originallink') or item.get('link')
            if key in seen:
                continue
            seen.add(key)
            kw = {'model': args.model} if args.model else {}
            j = classify(item, gaz, client=client, strict=args.strict, **kw)
            stats[j.rule_verdict] += 1
            stats['damage' if j.actual_damage else 'no_damage'] += 1
            if j.actual_damage or not args.only_damage:
                d = j.to_dict()
                d['region_names'] = [gaz.name_of(c) for c in j.region_codes]
                print(json.dumps(d, ensure_ascii=False))
    mode = 'rules-only' if client is None else 'rules+llm'
    print(f'[{mode}] 기사 {len(seen)}건 · 규칙 {dict((k, stats[k]) for k in ("reject", "uncertain", "likely"))} '
          f'· 실제 피해 {stats["damage"]}건', file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
