#!/usr/bin/env python3
"""Validate flow references, pinned source snapshots and draw.io ownership; not semantic truth."""
import argparse
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from capture_source import check_command
from check_relations import inspect_relations


def label_text(value):
    return re.sub(r'\s+', '', re.sub(r'<[^>]*>', '', unescape(value or '')))


def local_file(base, relative):
    if not isinstance(relative, str) or not relative:
        raise ValueError('缺少相对快照路径')
    path = (base / relative).resolve()
    if Path(relative).is_absolute() or base.resolve() not in path.parents:
        raise ValueError(f'快照必须位于 flow.json 所在目录内：{relative}')
    return path


def inspect(flow_path, diagram=None):
    flow_path = Path(flow_path)
    flow = json.loads(flow_path.read_text(encoding='utf-8'))
    errors = []
    def require(condition, message):
        if not condition:
            errors.append(message)
    require(isinstance(flow, dict), 'flow 须为对象')
    if not isinstance(flow, dict):
        return flow, errors
    require(flow.get('schema_version') in (1, 2), 'schema_version 须为 1 或 2')
    scope = flow.get('scope', {})
    require(isinstance(scope, dict), 'scope 须为对象')
    scope = scope if isinstance(scope, dict) else {}
    for key in ('request', 'entry', 'start', 'end', 'detail'):
        require(bool(scope.get(key)), f'scope 缺少 {key}')
    groups = {}
    for key in ('repositories', 'participants', 'steps', 'edges', 'evidence', 'unknowns'):
        rows = flow.get(key)
        require(isinstance(rows, list), f'{key} 须为数组')
        rows = rows if isinstance(rows, list) else []
        table = {}
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id']:
                errors.append(f'{key} 条目缺少字符串 id')
                continue
            require(row['id'] not in table, f'{key} 重复 id：{row["id"]}')
            table[row['id']] = row
        groups[key] = table
    repos, participants, steps, edges, evidence, unknowns = (groups[k] for k in
        ('repositories', 'participants', 'steps', 'edges', 'evidence', 'unknowns'))
    require(bool(repos) and bool(steps) and bool(participants), '至少需要仓库、参与方和步骤')
    require(bool(evidence), '至少需要一条来自固定版本代码的依据，不能仅凭未知项生成代码实现图')
    require(isinstance(flow.get('queries'), list), 'queries 须为数组；读取命令同时保存在快照元数据中')
    for repo_id, repo in repos.items():
        require(bool(repo.get('name')), f'{repo_id}: 缺少仓库名')
        require(bool(re.fullmatch(r'[0-9a-fA-F]{40}', str(repo.get('commit', '')))), f'{repo_id}: commit 不是完整 SHA')
        require(repo.get('registration') in ('registered', 'unknown'), f'{repo_id}: registration 须为 registered/unknown')
        for field in ('deployment', 'configuration'):
            state = repo.get(field, {})
            require(isinstance(state, dict), f'{repo_id}: {field} 须为对象')
            if not isinstance(state, dict):
                continue
            allowed = ('verified', 'unverified') if field == 'deployment' else ('user_provided', 'unverified')
            require(state.get('status') in allowed, f'{repo_id}: 无效 {field}.status')
            if state.get('status') != 'unverified':
                require(bool(state.get('basis')), f'{repo_id}: 已核实 {field} 缺少 basis')
        if scope.get('requires_production'):
            require(repo.get('deployment', {}).get('status') == 'verified', f'{repo_id}: 用户要求线上版本，部署尚未核实')
    for uid, unknown in unknowns.items():
        require(bool(unknown.get('reason')), f'{uid}: 未确认项缺少 reason')
    for eid, ev in evidence.items():
        repo = repos.get(ev.get('repo_id'))
        require(repo is not None, f'{eid}: 仓库引用不存在')
        if repo is None:
            continue
        require(str(ev.get('commit', '')).lower() == str(repo.get('commit', '')).lower(), f'{eid}: 证据 commit 与仓库不一致')
        for key in ('path', 'symbol', 'snippet', 'source', 'metadata'):
            require(isinstance(ev.get(key), str) and bool(ev[key].strip()), f'{eid}: 缺少 {key}')
        try:
            source = local_file(flow_path.parent, ev.get('source'))
            meta = json.loads(local_file(flow_path.parent, ev.get('metadata')).read_text(encoding='utf-8'))
            if not isinstance(meta, dict):
                raise ValueError('快照元数据须为对象')
            data = source.read_bytes()
            text = data.decode('utf-8')
            require(bool(text.strip()), f'{eid}: 空快照')
            require(sha256(data).hexdigest() == meta.get('source_sha256'), f'{eid}: 快照 hash 不一致')
            require(meta.get('repo') == repo.get('name') and meta.get('commit') == ev.get('commit', '').lower()
                    and meta.get('path') == ev.get('path'), f'{eid}: 快照元数据版本/仓库/路径不匹配')
            check_command(meta.get('command', ''), ev.get('commit', ''), ev.get('path'), repo.get('name'))
            snippet = ev.get('snippet', '')
            require(bool(snippet.strip()) and snippet in text, f'{eid}: 片段不在目标版本快照中')
            if 'start_line' in ev or 'end_line' in ev:
                start, end = ev.get('start_line'), ev.get('end_line')
                lines = text.splitlines()
                valid = type(start) is int and type(end) is int and 1 <= start <= end <= len(lines)
                require(valid, f'{eid}: 行号无效')
                if valid:
                    require(snippet in '\n'.join(lines[start-1:end]), f'{eid}: 片段与行号不符')
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f'{eid}: {exc}')
    all_graph_ids = list(participants) + list(steps) + list(edges)
    require(len(set(all_graph_ids)) == len(all_graph_ids), '泳道、步骤和连线 ID 必须全局唯一')
    for table in (participants, steps, edges):
        for item_id, item in table.items():
            refs = item.get('evidence_ids', [])
            require(isinstance(refs, list), f'{item_id}: evidence_ids 须为数组')
            refs = refs if isinstance(refs, list) else []
            require(all(isinstance(ref, str) and ref in evidence for ref in refs), f'{item_id}: 代码依据引用不存在')
            unknown_id = item.get('unknown_id')
            require(bool(refs) or unknown_id in unknowns, f'{item_id}: 缺少代码依据或明确的未确认项')
            if unknown_id is not None:
                require(unknown_id in unknowns, f'{item_id}: unknown_id 不存在')
    for pid, part in participants.items():
        require(bool(part.get('label')), f'{pid}: 泳道缺少 label')
    for sid, step in steps.items():
        require(step.get('participant') in participants, f'{sid}: 所属泳道不存在')
        require(bool(step.get('label')), f'{sid}: 步骤缺少 label')
        require(step.get('type') in ('start', 'end', 'process', 'decision', 'external'), f'{sid}: 无效步骤 type')
        if step.get('type') == 'external':
            require(step.get('unknown_id') in unknowns, f'{sid}: 未展开外部步骤需 unknown_id')
        if step.get('type') == 'decision':
            outgoing = [e for e in edges.values() if e.get('source') == sid]
            require(len(outgoing) >= 2 and all(e.get('label') for e in outgoing), f'{sid}: 判断须有至少两个带条件文字的出口')
    for eid, edge in edges.items():
        require(edge.get('source') in steps and edge.get('target') in steps, f'{eid}: 起止步骤不存在')
        require(edge.get('kind') in ('flow', 'sync', 'async', 'return'), f'{eid}: 缺少连线 kind')
    review = flow.get('review', {})
    require(isinstance(review, dict) and review.get('semantic') == 'completed', '需要 agent 完成 semantic 语义复核')
    if flow.get('schema_version') == 2 and isinstance(flow.get('scope'), dict):
        try:
            errors.extend(inspect_relations(flow, groups))
        except (TypeError, KeyError, AttributeError) as exc:
            errors.append(f'v2 关系字段类型错误：{exc}')
    if diagram is not None:
        tree = ET.parse(diagram)
        pages = tree.getroot().findall('diagram')
        require(len(pages) == 1, '每次构建仅支持单页；主图与局部图使用独立目录')
        cells = {c.get('id'): c for c in tree.getroot().findall('.//mxCell')}
        for pid in participants:
            c = cells.get(pid)
            require(c is not None and c.get('vertex') == '1' and 'swimlane' in c.get('style', ''), f'{pid}: 缺少对应泳道')
            if c is not None:
                require(label_text(c.get('value')) == label_text(participants[pid].get('label')), f'{pid}: 泳道标签与清单不符')
        for sid, step in steps.items():
            c = cells.get(sid)
            require(c is not None and c.get('vertex') == '1' and c.get('parent') == step.get('participant'), f'{sid}: XML 步骤不在指定泳道内')
            if c is not None:
                require(label_text(c.get('value')) == label_text(step.get('label')), f'{sid}: 步骤标签与清单不符')
                if step.get('type') == 'decision':
                    require('rhombus' in c.get('style', ''), f'{sid}: 判断步骤须用菱形')
        for eid, edge in edges.items():
            c = cells.get(eid)
            require(c is not None and c.get('edge') == '1' and c.get('source') == edge.get('source')
                    and c.get('target') == edge.get('target'), f'{eid}: XML 连线与流程不符')
            if c is not None:
                require(label_text(c.get('value')) == label_text(edge.get('label')), f'{eid}: 连线条件文字与清单不符')
        for cid, c in cells.items():
            if c.get('edge') == '1':
                require(cid in edges, f'{cid}: 图中连线未登记依据')
            elif c.get('vertex') == '1' and 'swimlane' not in c.get('style', ''):
                require(cid in steps or c.get('parent') in edges, f'{cid}: 图中步骤未登记依据')
            elif c.get('vertex') == '1' and 'swimlane' in c.get('style', ''):
                parent = cells.get(c.get('parent'))
                if parent is not None and 'swimlane' in parent.get('style', ''):
                    require(cid in participants, f'{cid}: 图中泳道未登记依据')
    return flow, errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('flow', type=Path)
    p.add_argument('--diagram', type=Path)
    a = p.parse_args()
    try:
        _, errors = inspect(a.flow, a.diagram)
    except (OSError, ValueError, TypeError, ET.ParseError) as exc:
        p.exit(1, f'error: {exc}\n')
    for error in errors:
        print('error:', error)
    print(f'{len(errors)} evidence/mapping error(s); semantic truth requires code review')
    return bool(errors)


if __name__ == '__main__':
    raise SystemExit(main())
