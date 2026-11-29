"""v2 regression tests use synthetic repos; Wiki routing never counts as code evidence."""
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from test_code2drawio import fixture, SHA
from capture_source import capture
from check_evidence import inspect
from build_code_preview import create, qualifications
from route_business import route, CATALOG


def fixture_v2(folder):
    flow_path, diagram, svg = fixture(folder)
    flow = json.loads(flow_path.read_text())
    flow['schema_version'] = 2
    flow['scope'].update(domain='合成库存业务', product_line='测试产品', channel='测试接口',
                         entry_kind='request', scenario_status='resolved')
    flow['participants'][0].update(kind='service', repo_ids=['repo-order'], identity={'evidence_ids': ['ev-query']})
    flow['participants'][1].update(kind='external', repo_ids=[], identity={'evidence_ids': ['ev-query']})
    flow['edges'][0]['call'] = {'protocol': 'RPC', 'contract': 'Stock.available', 'resolution': 'boundary',
                               'caller_evidence_ids': ['ev-query'], 'unknown_id': 'u-stock'}
    flow['edges'][1]['request_edge'] = 'edge-call'
    flow.update(orchestrations=[], data_access=[])
    flow_path.write_text(json.dumps(flow, ensure_ascii=False), encoding='utf-8')
    return flow_path, diagram, svg


class RelationsV2Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.path, self.diagram, self.svg = fixture_v2(self.folder)
        self.flow = json.loads(self.path.read_text())
    def tearDown(self):
        self.temp.cleanup()
    def errors(self, diagram=None):
        self.path.write_text(json.dumps(self.flow, ensure_ascii=False), encoding='utf-8')
        return inspect(self.path, diagram)[1]
    def expand_target(self):
        response = self.folder / 'evidence/stock-response.json'
        response.write_text(json.dumps({'content': 'def available():\n    return stock_db.read()\n# subscribe stock-topic\n'}))
        capture(response, 'content', self.folder / 'evidence/stock.py', 'example/stock', '2'*40,
                'src/stock.py', f'xteam codebase file 2 src/stock.py -b {"2"*40} -o json')
        repo = dict(self.flow['repositories'][0], id='repo-stock', name='example/stock', commit='2'*40)
        self.flow['repositories'].append(repo)
        self.flow['evidence'].append({'id': 'ev-stock', 'repo_id': 'repo-stock', 'commit': '2'*40, 'path': 'src/stock.py',
            'symbol': 'available', 'source': 'evidence/stock.py', 'metadata': 'evidence/stock.py.source.json',
            'snippet': 'return stock_db.read()'})
        self.flow['participants'][1].update(kind='service', repo_ids=['repo-stock'], identity={'evidence_ids': ['ev-stock']})
        self.flow['steps'][1].update(type='process', label='处理库存查询', evidence_ids=['ev-stock'])
        self.flow['steps'][1].pop('unknown_id')
        self.flow['edges'][0]['call'].update(resolution='expanded', target_identity_evidence_ids=['ev-query'], provider_evidence_ids=['ev-stock'])
        tree = ET.parse(self.diagram)
        tree.find('.//mxCell[@id="step-stock"]').set('value', '处理库存查询')
        tree.write(self.diagram, encoding='utf-8', xml_declaration=True)
    def make_async(self):
        self.expand_target()
        self.flow['edges'] = self.flow['edges'][:1]
        edge = self.flow['edges'][0]
        edge['kind'] = 'async'
        edge.pop('call')
        edge['message'] = {'stage': 'deliver', 'transport': 'JMQ', 'topic': 'stock-topic',
            'producer_topic': 'stock-topic', 'consumer_topic': 'stock-topic', 'routing_status': 'matched',
            'producer_evidence_ids': ['ev-query'], 'consumer_evidence_ids': ['ev-stock'], 'subscription_evidence_ids': ['ev-stock']}
    def orchestration(self):
        self.flow['orchestrations'] = [{'id': 'orch', 'entry_step': 'step-start', 'order_status': 'static',
            'selection_evidence_ids': ['ev-query'], 'definition_evidence_ids': ['ev-query'],
            'node_evidence_ids': ['ev-query'], 'ordered_step_ids': ['step-start', 'step-stock', 'step-end']}]
    def test_valid_boundary_and_expanded_mapping(self):
        self.assertEqual(self.errors(self.diagram), [])
        self.expand_target()
        self.assertEqual(self.errors(self.diagram), [])
    def test_missing_product_line(self):
        del self.flow['scope']['product_line']
        self.assertTrue(any('product_line' in e for e in self.errors()))
    def test_scenario_unverified_requires_reason(self):
        self.flow['scope']['scenario_status'] = 'unverified'
        self.assertTrue(self.errors())
        self.flow['scope']['unknown_id'] = 'u-stock'
        self.assertEqual(self.errors(), [])
    def test_expanded_call_requires_provider_repo(self):
        self.expand_target()
        self.flow['edges'][0]['call']['provider_evidence_ids'] = ['ev-query']
        self.assertTrue(any('下游实现' in e for e in self.errors()))
    def test_boundary_cannot_omit_caller(self):
        del self.flow['edges'][0]['call']['caller_evidence_ids']
        self.assertTrue(any('调用点' in e for e in self.errors()))
    def test_missing_target_identity(self):
        self.expand_target()
        del self.flow['edges'][0]['call']['target_identity_evidence_ids']
        self.assertTrue(any('目标身份' in e for e in self.errors()))
    def test_return_links_sync_request(self):
        self.flow['edges'][1]['request_edge'] = 'not-found'
        self.assertTrue(any('request_edge' in e for e in self.errors()))
    def test_valid_async_and_topic_mismatch(self):
        self.make_async()
        self.assertEqual(self.errors(), [])
        self.flow['edges'][0]['message']['consumer_topic'] = 'other-topic'
        self.assertTrue(any('producer_topic/consumer_topic' in e for e in self.errors()))
    def test_async_subscription_or_unknown(self):
        self.make_async()
        self.flow['edges'][0]['message']['subscription_evidence_ids'] = []
        self.assertTrue(any('消费订阅' in e for e in self.errors()))
        self.flow['edges'][0]['message']['unknown_id'] = 'u-stock'
        self.assertEqual(self.errors(), [])
        self.assertIn('部分消息路由未核实', qualifications(self.flow))
    def test_no_invented_retry(self):
        self.make_async()
        self.flow['edges'][0]['message']['retry'] = {'description': '自动重试'}
        self.assertTrue(any('retry' in e for e in self.errors()))
    def test_publish_uses_queue_lane(self):
        self.flow['edges'] = self.flow['edges'][:1]
        edge = self.flow['edges'][0]
        edge['kind'] = 'async'
        edge.pop('call')
        edge['message'] = {'stage': 'publish', 'transport': 'JMQ', 'topic': 'stock-topic', 'producer_evidence_ids': ['ev-query']}
        self.flow['participants'][1]['kind'] = 'queue'
        self.assertEqual(self.errors(), [])
        self.flow['participants'][1]['kind'] = 'external'
        self.assertTrue(any('publish 目标' in e for e in self.errors()))
    def test_consumer_evidence_belongs_to_consumer(self):
        self.expand_target()
        self.flow['participants'][0].update(kind='queue', repo_ids=[])
        self.flow['edges'] = self.flow['edges'][:1]
        edge = self.flow['edges'][0]
        edge['kind'] = 'async'
        edge.pop('call')
        edge['message'] = {'stage': 'consume', 'transport': 'JMQ', 'topic': 'stock-topic',
                           'consumer_evidence_ids': ['ev-stock'], 'subscription_evidence_ids': ['ev-stock']}
        self.assertEqual(self.errors(), [])
        edge['message']['consumer_evidence_ids'] = ['ev-query']
        self.assertTrue(any('消费实现' in e for e in self.errors()))
    def test_static_order_needs_definition(self):
        self.orchestration()
        self.assertEqual(self.errors(), [])
        self.flow['orchestrations'][0]['definition_evidence_ids'] = []
        self.assertTrue(any('静态编排定义' in e for e in self.errors()))
    def test_unknown_order_cannot_claim_sequence(self):
        self.orchestration()
        self.flow['orchestrations'][0].update(order_status='unverified', unknown_id='u-stock')
        self.assertTrue(any('ordered_step_ids' in e for e in self.errors()))
        self.flow['orchestrations'][0]['ordered_step_ids'] = []
        self.assertEqual(self.errors(), [])
    def test_scheduled_entry_needs_registration_or_unknown(self):
        self.flow['scope']['entry_kind'] = 'scheduled'
        self.assertTrue(self.errors())
        self.flow['scope']['trigger'] = {'description': '定时注册未取得', 'unknown_id': 'u-stock'}
        self.assertEqual(self.errors(), [])
    def test_facade_not_storage_owner(self):
        self.expand_target()
        self.flow['data_access'] = [{'id': 'access', 'step': 'step-start', 'entity': 'stock', 'operation': 'write',
            'access_evidence_ids': ['ev-query'], 'owner_status': 'confirmed', 'owner_participant': 'lane-stock', 'owner_evidence_ids': ['ev-stock']}]
        self.assertTrue(any('实际写入' in e for e in self.errors()))
        self.flow['data_access'][0]['operation'] = 'forward'
        self.assertEqual(self.errors(), [])
    def test_report_and_legacy_disclosure(self):
        self.assertEqual(self.errors(), [])
        result = create(self.path, self.diagram, 'v2 合成测试', svg=self.svg)
        report = Path(result['analysis']).read_text()
        self.assertIn('合成库存业务', report)
        self.assertIn('Stock.available', report)
        self.assertNotIn('旧版清单', Path(result['html']).read_text())
        self.flow['schema_version'] = 1
        self.errors()
        result = create(self.path, self.diagram, 'v1 兼容', svg=self.svg)
        self.assertIn('旧版清单', Path(result['html']).read_text())
    def test_navigation_remains_a_hint(self):
        result = route('金条还款减免')
        self.assertEqual(result['domains'][0]['id'], 'repayment')
        self.assertEqual(result['source']['verified_code'], False)
        self.assertEqual(route('xjd/jrm_bullion')['domains'], [])
        catalog = json.loads(CATALOG.read_text())
        self.assertEqual(sum(len(d['repositories']) for d in catalog['domains']), 21)


if __name__ == '__main__':
    unittest.main()
