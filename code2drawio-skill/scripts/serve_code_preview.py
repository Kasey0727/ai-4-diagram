#!/usr/bin/env python3
"""Reuse the shared preview server and expose code-evidence freshness after manual edits."""
import json

import preview_server
from build_code_preview import analysis_hash
from check_evidence import inspect, local_file
from preview_files import atomic_write


class CodeHandler(preview_server.DiagramHandler):
    def send_json(self, code, data):
        if code == 200 and 'revision' in data:
            try:
                meta = json.loads((self.directory_path / 'provenance.json').read_text(encoding='utf-8'))
                flow_path = local_file(self.directory_path, meta['flow_file'])
                flow, errors = inspect(flow_path)
                mapped = (data['revision'] == meta['diagram_sha256'] and not errors
                          and analysis_hash(flow) == meta['flow_analysis_sha256'])
                state = {'status': 'mapped' if mapped else 'modified', 'qualifications': meta.get('qualifications', [])}
            except (OSError, ValueError, KeyError, TypeError):
                state = {'status': 'unknown', 'qualifications': []}
            data['codeReview'] = state
            if self.command == 'POST':
                status_text = ('代码依据状态：手工修改，代码依据待重新核实'
                               if state['status'] != 'mapped' else '代码依据状态：初始分析版本')
                report_path = self.directory_path / 'analysis.md'
                try:
                    text = report_path.read_text(encoding='utf-8')
                    lines = text.splitlines()
                    lines = [status_text if line.startswith('代码依据状态：') else line for line in lines]
                    atomic_write(report_path, ('\n'.join(lines) + '\n').encode('utf-8'))
                except OSError as exc:
                    self.log_message('report state update failed: %s', exc)
        super().send_json(code, data)


if __name__ == '__main__':
    preview_server.DiagramHandler = CodeHandler
    preview_server.main()
