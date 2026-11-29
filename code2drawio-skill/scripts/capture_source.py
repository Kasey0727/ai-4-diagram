#!/usr/bin/env python3
"""Extract a pinned XTeam file response into a local source snapshot and metadata."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import shlex


def check_command(command, commit, path=None, repo=None):
    args = shlex.split(command)
    if args[:3] != ['xteam', 'codebase', 'file']:
        raise ValueError('证据读取必须是 xteam codebase file')
    if '-b' not in args or args.index('-b') + 1 >= len(args) or args[args.index('-b') + 1] != commit:
        raise ValueError('读取命令须用 -b 绑定相同完整 commit')
    if path is not None and (len(args) < 5 or args[4] != path):
        raise ValueError('读取命令文件路径与证据不一致')
    if repo is not None and '--repo' in args:
        index = args.index('--repo')
        if index + 1 >= len(args) or args[index + 1] != repo:
            raise ValueError('读取命令 --repo 与证据仓库不一致')
    return args


def capture(response, key, output, repo, commit, path, command):
    if not re.fullmatch(r'[0-9a-fA-F]{40}', commit):
        raise ValueError('commit 必须是完整 40 位 SHA')
    check_command(command, commit, path, repo)
    raw = response.read_bytes()
    value = json.loads(raw)
    for part in key.split('.'):
        value = value[part]
    if not isinstance(value, str) or not value.strip():
        raise ValueError('空 content：读取未确认，不能作为代码证据')
    output.parent.mkdir(parents=True, exist_ok=True)
    data = value.encode('utf-8')
    output.write_bytes(data)
    metadata = {'repo': repo, 'commit': commit.lower(), 'path': path,
                'command': command, 'captured_at': datetime.now(timezone.utc).isoformat(),
                'source_sha256': sha256(data).hexdigest(), 'response_sha256': sha256(raw).hexdigest(),
                'content_key': key}
    meta_path = output.with_name(output.name + '.source.json')
    meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return {'source': str(output), 'metadata': str(meta_path)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('response', type=Path)
    p.add_argument('--content-key', required=True, help='Actual response field, e.g. data.content')
    p.add_argument('--output', type=Path, required=True)
    for key in ('repo', 'commit', 'path', 'command'):
        p.add_argument('--' + key, required=True)
    a = p.parse_args()
    try:
        print(json.dumps(capture(a.response, a.content_key, a.output, a.repo, a.commit,
                                 a.path, a.command), ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.exit(1, f'error: {exc}\n')


if __name__ == '__main__':
    main()
