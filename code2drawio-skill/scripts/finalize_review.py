#!/usr/bin/env python3
"""Update review reporting without rendering again; reject changed diagram or analysis."""
import argparse
import json
from pathlib import Path

from build_code_preview import analysis_hash, write_report
from check_evidence import inspect
from preview_files import revision


def finalize(flow_path, diagram):
    flow_path, diagram = Path(flow_path).resolve(), Path(diagram).resolve()
    if flow_path.parent != diagram.parent:
        raise ValueError('流程清单和图须在同一目录')
    flow, errors = inspect(flow_path, diagram)
    if errors:
        raise ValueError('\n'.join(errors))
    provenance = json.loads((diagram.parent / 'provenance.json').read_text(encoding='utf-8'))
    if (revision(diagram.read_bytes()) != provenance['diagram_sha256']
            or analysis_hash(flow) != provenance['flow_analysis_sha256']):
        raise ValueError('图或分析已变更，必须重新构建和复核')
    if flow['review'].get('visual') not in ('completed', 'unavailable') or not flow['review'].get('visual_note'):
        raise ValueError('填写 review.visual=completed/unavailable 和 visual_note')
    if flow['review']['visual'] == 'completed':
        png = diagram.with_suffix('.preview.png')
        if not png.is_file() or not png.stat().st_size:
            raise ValueError('缺少复核 PNG，不能记录视觉复核已完成')
    write_report(diagram.parent, flow, provenance['diagram_sha256'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('flow', type=Path)
    p.add_argument('diagram', type=Path)
    a = p.parse_args()
    try:
        finalize(a.flow, a.diagram)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        p.exit(1, f'error: {exc}\n')
    print('review report updated; no rendering performed')


if __name__ == '__main__':
    main()
