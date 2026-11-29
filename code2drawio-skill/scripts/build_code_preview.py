#!/usr/bin/env python3
"""Gate the shared draw.io preview builder on pinned code evidence and create analysis artifacts."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

from build_preview import build
from check_evidence import inspect
from preview_files import atomic_write, revision


def analysis_hash(flow):
    data = deepcopy(flow)
    if isinstance(data.get('review'), dict):
        data['review'].pop('visual', None)
        data['review'].pop('visual_note', None)
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()


def qualifications(flow):
    unverified_deploy = any(r['deployment']['status'] != 'verified' for r in flow['repositories'])
    unverified_config = any(r['configuration']['status'] == 'unverified' for r in flow['repositories'])
    boundaries = [label for condition, label in ((unverified_deploy, '生产部署版本未核实'),
             (unverified_config, '运行配置未核实')) if condition]
    if flow.get('schema_version') == 1:
        boundaries.append('旧版清单：未执行 v2 关系检查')
    elif flow.get('scope', {}).get('scenario_status') == 'unverified':
        boundaries.append('业务场景未核实')
    if any(o.get('order_status') == 'unverified' for o in flow.get('orchestrations', [])):
        boundaries.append('部分编排顺序未核实')
    if any(e.get('message', {}).get('unknown_id') for e in flow['edges'] if e.get('kind') == 'async'):
        boundaries.append('部分消息路由未核实')
    return boundaries


def report(flow, diagram_revision):
    lines = ['# 代码实现流程分析', '', '<!-- review-state -->',
             '代码依据状态：初始分析版本（手工编辑后需重新核实）', '',
             f'图文件 SHA-256：`{diagram_revision}`', '',
             '证据脚本检查版本、片段和图形映射；代码语义由 agent 复核，不代表实际请求轨迹。', '']
    for key in ('request', 'entry', 'start', 'end', 'detail'):
        lines.append(f'- {key}：{flow["scope"][key]}')
    for key in ('domain', 'product_line', 'channel', 'entry_kind', 'scenario_status', 'figure_role'):
        if key in flow['scope']:
            lines.append(f'- {key}：{flow["scope"][key]}')
    if flow.get('navigation'):
        lines += ['', '## 业务导航（检索线索）', '',
                  'Wiki/业务资料用于候选定位；以下选择不替代目标 commit 的代码依据。', '',
                  '```json', json.dumps(flow['navigation'], ensure_ascii=False, indent=2), '```']
    lines += ['', '## 版本与边界', '']
    for repo in flow['repositories']:
        lines += [f'- `{repo["name"]}@{repo["commit"]}`；登记：{repo["registration"]}',
                  f'  - 生产部署：{repo["deployment"]["status"]}；{repo["deployment"].get("basis", "未取得部署映射")}',
                  f'  - 运行配置：{repo["configuration"]["status"]}；{repo["configuration"].get("basis", "只描述代码允许路径")}']
    lines += ['', '## 泳道', '']
    lines += [f'- {p["label"]}（`{p["id"]}`）：{p.get("basis", "见关联代码依据")}' for p in flow['participants']]
    lines += ['', '## 代码依据', '']
    for ev in flow['evidence']:
        position = f'，行 {ev["start_line"]}–{ev["end_line"]}' if 'start_line' in ev and 'end_line' in ev else ''
        lines.append(f'- `{ev["id"]}`：`{ev["repo_id"]}` / `{ev["path"]}` / `{ev["symbol"]}`{position}；commit `{ev["commit"]}`')
    lines += ['', '## 步骤与连线映射', '']
    for item in flow['steps'] + flow['edges']:
        label = item.get('label') or f'{item["source"]} → {item["target"]}'
        lines.append(f'- `{item["id"]}` {label}；依据：{", ".join(item.get("evidence_ids", [])) or "未确认"}；未知项：{item.get("unknown_id", "无")}')
    if flow.get('schema_version') == 2:
        lines += ['', '## 调用契约、消息与编排', '']
        for edge in flow['edges']:
            for field in ('call', 'message'):
                if edge.get(field):
                    lines += [f'- `{edge["id"]}` {field}：', '', '```json',
                              json.dumps(edge[field], ensure_ascii=False, indent=2), '```', '']
            if edge.get('request_edge'):
                lines.append(f'- `{edge["id"]}` 返回对应请求：`{edge["request_edge"]}`')
        for field in ('orchestrations', 'data_access'):
            lines += [f'### {field}', '', '```json',
                      json.dumps(flow.get(field, []), ensure_ascii=False, indent=2), '```', '']
        if flow.get('related_diagrams'):
            lines += ['## 关联图文件位置', '']
            lines += [f'- {item["label"]}：`{item["folder"]}`（{item.get("relation", "局部展开")}）' for item in flow['related_diagrams']]
    lines += ['', '## 未确认项与省略项', '']
    lines += [f'- `{u["id"]}`：{u["reason"]}' for u in flow['unknowns']]
    lines += [f'- 省略：{item}' for item in flow.get('omissions', [])]
    lines += ['', '## 复核', '', f'- 代码语义：{flow["review"]["semantic"]}',
              f'- PNG 视觉：{flow["review"].get("visual", "pending")}',
              f'- 说明：{flow["review"].get("visual_note", "尚未记录视觉复核结果")}', '']
    return '\n'.join(lines)


def write_report(folder, flow, diagram_revision):
    atomic_write(folder / 'analysis.md', report(flow, diagram_revision).encode('utf-8'))


def create(flow_path, diagram, title, review_png=False, svg=None, artifact_folder=None, png_width=2000):
    flow_path, diagram = Path(flow_path).resolve(), Path(diagram).resolve()
    if flow_path.parent != diagram.parent:
        raise ValueError('flow.json 和 .drawio 必须位于同一输出目录，便于持久交付与复核')
    flow, errors = inspect(flow_path, diagram)
    if errors:
        raise ValueError('\n'.join(errors))
    folder = diagram.parent
    boundary = qualifications(flow)
    qualified_title = title + ('（' + '；'.join(boundary) + '）' if boundary else '')
    notes = {'assumptions': ['依据指定 commit 的代码分析；代码依据映射检查不等同于运行态验证。'],
             'questions': boundary + [u['reason'] for u in flow['unknowns']]}
    atomic_write(folder / 'notes.json', json.dumps(notes, ensure_ascii=False, indent=2).encode('utf-8'))
    result = build(diagram, folder, qualified_title, notes, svg, None, review_png, png_width, artifact_folder)
    skill_version = int((Path(__file__).resolve().parents[1] / 'VERSION').read_text().strip())
    meta = {'skill_version': skill_version, 'diagram_sha256': result['revision'], 'flow_analysis_sha256': analysis_hash(flow),
            'flow_file': flow_path.name, 'built_at': datetime.now(timezone.utc).isoformat(),
            'qualifications': boundary}
    atomic_write(folder / 'provenance.json', json.dumps(meta, ensure_ascii=False, indent=2).encode('utf-8'))
    page = Path(result['html'])
    page.write_text(page.read_text(encoding='utf-8').replace('{{CODE_REVIEW_JSON}}',
                    json.dumps({'status': 'mapped', 'qualifications': boundary}, ensure_ascii=False).replace('<', '\\u003c')), encoding='utf-8')
    write_report(folder, flow, result['revision'])
    result.update({'flow': str(flow_path), 'analysis': str(folder / 'analysis.md'),
                   'provenance': str(folder / 'provenance.json')})
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('flow', type=Path)
    p.add_argument('diagram', type=Path)
    p.add_argument('--title', required=True)
    p.add_argument('--review-png', action='store_true')
    p.add_argument('--png-width', type=int, default=2000)
    p.add_argument('--svg', type=Path)
    p.add_argument('--artifact-folder')
    a = p.parse_args()
    try:
        print(json.dumps(create(a.flow, a.diagram, a.title, a.review_png, a.svg,
                                a.artifact_folder, a.png_width), ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, ET.ParseError, RuntimeError, subprocess.SubprocessError) as exc:
        p.exit(1, f'error: {exc}\n')


if __name__ == '__main__':
    main()
