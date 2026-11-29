#!/usr/bin/env python3
"""Rank product-Wiki hints for discovery only; never resolve a repository or prove a call."""
import argparse
import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / 'assets/jintiao-domains.json'


def route(query, limit=3):
    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    query = query.casefold()
    ranked = []
    for domain in catalog['domains']:
        terms = domain['keywords'] + domain['repositories']
        matches = [term for term in terms if term.casefold() in query]
        score = sum(5 if term in domain['repositories'] else 1 for term in matches)
        if score:
            ranked.append((score, dict(domain, matches=matches)))
    ranked.sort(key=lambda pair: -pair[0])
    return {'source': catalog['source'], 'warning': catalog['scope_note'],
            'domains': [domain for _, domain in ranked[:limit]],
            'resolution': 'resolve_full_repository_and_verify_code_before_drawing',
            'unresolved_aliases': catalog['unresolved_aliases']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('query')
    parser.add_argument('--limit', type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.limit <= 7:
        parser.error('--limit must be 1..7')
    print(json.dumps(route(args.query, args.limit), ensure_ascii=False, indent=2))
