"""Synthetic local fixtures: no company repositories or credentials are needed."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'code2drawio-skill/scripts'))
from capture_source import capture
from check_evidence import inspect
from build_code_preview import create
from finalize_review import finalize
from serve_code_preview import CodeHandler
import preview_server

SHA = '1' * 40


def fixture(folder):
    folder = Path(folder)
    response = folder / 'evidence/response.json'
    response.parent.mkdir(parents=True, exist_ok=True)
    response.write_text(json.dumps({'data': {'content': 'def query(stock):\n    response = stock.available()\n    return response\n'}}))
    capture(response, 'data.content', response.parent / 'order.py', 'example/order', SHA,
            'src/order.py', f'xteam codebase file 1 src/order.py -b {SHA} -o json')
    flow = {'schema_version': 1,
        'scope': {'request': '测试库存查询', 'entry': 'query', 'start': '接收请求', 'end': '返回结果', 'detail': 'standard'},
        'repositories': [{'id': 'repo-order', 'name': 'example/order', 'commit': SHA, 'registration': 'registered',
            'deployment': {'status': 'unverified'}, 'configuration': {'status': 'unverified'}}],
        'participants': [{'id': 'lane-order', 'label': '订单服务', 'evidence_ids': ['ev-query']},
                         {'id': 'lane-stock', 'label': '库存接口', 'evidence_ids': ['ev-query']}],
        'steps': [{'id': 'step-start', 'label': '接收请求', 'participant': 'lane-order', 'type': 'start', 'evidence_ids': ['ev-query']},
                  {'id': 'step-stock', 'label': '库存接口（内部未展开）', 'participant': 'lane-stock', 'type': 'external', 'evidence_ids': ['ev-query'], 'unknown_id': 'u-stock'},
                  {'id': 'step-end', 'label': '返回结果', 'participant': 'lane-order', 'type': 'end', 'evidence_ids': ['ev-query']}],
        'edges': [{'id': 'edge-call', 'source': 'step-start', 'target': 'step-stock', 'kind': 'sync', 'label': '查询', 'evidence_ids': ['ev-query']},
                  {'id': 'edge-return', 'source': 'step-stock', 'target': 'step-end', 'kind': 'return', 'label': '结果', 'evidence_ids': ['ev-query']}],
        'evidence': [{'id': 'ev-query', 'repo_id': 'repo-order', 'commit': SHA, 'path': 'src/order.py', 'symbol': 'query',
            'source': 'evidence/order.py', 'metadata': 'evidence/order.py.source.json', 'snippet': 'response = stock.available()',
            'start_line': 2, 'end_line': 2}],
        'unknowns': [{'id': 'u-stock', 'reason': '库存接口的下游仓库未确认，内部未展开'}],
        'omissions': ['此为本地合成测试，不代表真实业务实现'], 'queries': [],
        'review': {'semantic': 'completed', 'visual': 'pending'}}
    flow_path = folder / 'flow.json'
    flow_path.write_text(json.dumps(flow, ensure_ascii=False), encoding='utf-8')
    mxfile = ET.Element('mxfile')
    page = ET.SubElement(mxfile, 'diagram', {'name': '合成测试', 'id': 'test'})
    model = ET.SubElement(page, 'mxGraphModel', {'background': '#FFFFFF'})
    root = ET.SubElement(model, 'root')
    ET.SubElement(root, 'mxCell', {'id': '0'})
    ET.SubElement(root, 'mxCell', {'id': '1', 'parent': '0'})
    colors = 'fillColor=#FFFFFF;strokeColor=#000000;fontColor=#000000;'
    def vertex(cid, label, parent, style, x, y, w, h):
        c = ET.SubElement(root, 'mxCell', {'id': cid, 'value': label, 'parent': parent, 'vertex': '1', 'style': style + colors})
        ET.SubElement(c, 'mxGeometry', {'x': str(x), 'y': str(y), 'width': str(w), 'height': str(h), 'as': 'geometry'})
    lane_style = 'swimlane;horizontal=1;startSize=40;html=1;collapsible=0;'
    vertex('pool', '合成代码分析测试', '1', lane_style, 20, 20, 600, 940)
    for index, part in enumerate(flow['participants']):
        vertex(part['id'], part['label'], 'pool', lane_style, index * 300, 40, 300, 900)
    for index, step in enumerate(flow['steps']):
        vertex(step['id'], step['label'], step['participant'], 'rounded=0;whiteSpace=wrap;html=1;', 60, 100 + index * 200, 180, 70)
    for edge in flow['edges']:
        c = ET.SubElement(root, 'mxCell', {'id': edge['id'], 'value': edge['label'], 'source': edge['source'], 'target': edge['target'], 'parent': '1', 'edge': '1',
            'style': 'edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;strokeColor=#000000;fontColor=#000000;endArrow=block;exitX=0.5;exitY=1;entryX=0.5;entryY=0;'})
        ET.SubElement(c, 'mxGeometry', {'as': 'geometry', 'relative': '1'})
    diagram = folder / 'diagram.drawio'
    ET.ElementTree(mxfile).write(diagram, encoding='utf-8', xml_declaration=True)
    svg = folder / 'fixture.svg'
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="600" height="940"><text x="10" y="30">Test</text></svg>')
    return flow_path, diagram, svg


class CodeEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = Path(self.temporary.name)
        self.flow_path, self.diagram, self.svg = fixture(self.folder)
    def tearDown(self):
        self.temporary.cleanup()
    def change(self, mutate):
        flow = json.loads(self.flow_path.read_text())
        mutate(flow)
        self.flow_path.write_text(json.dumps(flow, ensure_ascii=False))
    def test_valid(self):
        self.assertEqual(inspect(self.flow_path, self.diagram)[1], [])
    def test_wrong_commit(self):
        self.change(lambda f: f['evidence'][0].update(commit='2' * 40))
        self.assertTrue(inspect(self.flow_path)[1])
    def test_wrong_lines(self):
        self.change(lambda f: f['evidence'][0].update(start_line=1, end_line=1))
        self.assertTrue(any('行号' in e for e in inspect(self.flow_path)[1]))
    def test_mutated_snapshot(self):
        (self.folder / 'evidence/order.py').write_text('return wrong')
        self.assertTrue(any('hash' in e for e in inspect(self.flow_path)[1]))
    def test_ownership(self):
        tree = ET.parse(self.diagram)
        tree.find('.//mxCell[@id="step-start"]').set('parent', 'lane-stock')
        tree.write(self.diagram)
        self.assertTrue(any('指定泳道' in e for e in inspect(self.flow_path, self.diagram)[1]))
    def test_production_requirement(self):
        self.change(lambda f: f['scope'].update(requires_production=True))
        self.assertTrue(any('部署尚未核实' in e for e in inspect(self.flow_path)[1]))
    def test_missing_edge_evidence(self):
        self.change(lambda f: f['edges'][0].update(evidence_ids=[]))
        self.assertTrue(inspect(self.flow_path)[1])
    def test_empty_capture(self):
        response = self.folder / 'empty.json'
        response.write_text('{"content":""}')
        with self.assertRaises(ValueError):
            capture(response, 'content', self.folder / 'empty.py', 'example/order', SHA,
                    'src/order.py', f'xteam codebase file 1 src/order.py -b {SHA}')
    def test_build_finalize_and_reject_changed_diagram(self):
        result = create(self.flow_path, self.diagram, '测试', svg=self.svg)
        text = Path(result['html']).read_text()
        self.assertNotIn('{{', text)
        self.assertIn('生产部署版本未核实', text)
        self.assertIn('codeStatus', text)
        self.change(lambda f: f['review'].update(visual='unavailable', visual_note='合成测试未做图像理解'))
        finalize(self.flow_path, self.diagram)
        self.diagram.write_bytes(self.diagram.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            finalize(self.flow_path, self.diagram)
    def test_manual_edit_marks_report(self):
        create(self.flow_path, self.diagram, '测试', svg=self.svg)
        handler = object.__new__(CodeHandler)
        handler.directory_path = self.folder
        handler.command = 'POST'
        with patch.object(preview_server.DiagramHandler, 'send_json') as send:
            handler.send_json(200, {'revision': 'changed'})
            self.assertEqual(send.call_args.args[1]['codeReview']['status'], 'modified')
        self.assertIn('手工修改', (self.folder / 'analysis.md').read_text())
    def test_next_version_does_not_overwrite(self):
        spec = importlib.util.spec_from_file_location('package_code2drawio', ROOT / 'package_code2drawio.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch.object(module, 'ROOT', self.folder), patch.object(module, 'SKILL', self.folder / 'skill'), patch.object(module, 'sync_shared'):
            (self.folder / 'skill').mkdir()
            (self.folder / 'skill/VERSION').write_text('1')
            first = module.package()
            second = module.package()
            self.assertEqual(first.name, 'code2drawio-skill-v1.zip')
            self.assertEqual(second.name, 'code2drawio-skill-v2.zip')
            with self.assertRaises(ValueError):
                module.package(1)


if __name__ == '__main__':
    unittest.main()
