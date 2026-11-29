#!/usr/bin/env python3
"""Sync shared resources, increment release number, and create a self-contained skill ZIP."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / 'code2drawio-skill'
SHARED = ROOT / 'text2drawio-skill'
RESOURCES = ['LICENSE', 'assets/viewer.html.template'] + [
    'scripts/' + name for name in ('validate.py', 'check_conventions.py', 'normalize_geometry.py',
    'build_preview.py', 'render_svg.py', 'drawio_cli.py', 'preview_files.py', 'preview_server.py', 'edgeports.py')
] + ['references/' + name for name in ('swimlane-quickstart.md', 'diagram-types.md', 'xml-authoring.md')]


def sync_shared():
    hashes = {}
    for relative in RESOURCES:
        source, target = SHARED / relative, SKILL / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        hashes[relative] = sha256(source.read_bytes()).hexdigest()
    template = SKILL / 'assets/viewer.html.template'
    text = template.read_text(encoding='utf-8')
    changes = {
        '<footer><span id="status"': '<footer><span id="codeStatus" role="status"></span> · <span id="status"',
        '    function notify(message) {': '''    function setCodeReview(state) {
      const status = state && state.status;
      const label = status === 'mapped' ? '代码依据映射有效（语义由 agent 复核）'
        : status === 'modified' ? '手工修改，代码依据待重新核实' : '代码依据状态未确认';
      $('#codeStatus').textContent = label + ((state && state.qualifications || []).length
        ? '；' + state.qualifications.join('；') : '');
    }
    setCodeReview({{CODE_REVIEW_JSON}});
    function notify(message) {''',
        '        currentXml = data.xml; currentRevision = data.revision;':
        '        currentXml = data.xml; currentRevision = data.revision;\n        setCodeReview(data.codeReview);',
        '        currentXml = xml; currentRevision = body.revision;':
        '        currentXml = xml; currentRevision = body.revision;\n        setCodeReview(body.codeReview);',
    }
    for old, new in changes.items():
        if text.count(old) != 1:
            raise ValueError(f'共享模板结构已变化，需重新核对接入点：{old}')
        text = text.replace(old, new)
    template.write_text(text, encoding='utf-8')
    (SKILL / 'shared-resources.json').write_text(json.dumps({
        'source': 'text2drawio-skill', 'sha256': hashes,
        'adapted': {'assets/viewer.html.template': 'add code-evidence freshness indicator'}
    }, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def package(version=None):
    releases = [int(re.fullmatch(r'code2drawio-skill-v(\d+)\.zip', p.name).group(1))
                for p in ROOT.glob('code2drawio-skill-v*.zip')
                if re.fullmatch(r'code2drawio-skill-v(\d+)\.zip', p.name)]
    current = int((SKILL / 'VERSION').read_text().strip())
    version = version if version is not None else max(current, max(releases, default=0) + 1)
    if version <= max(releases, default=0):
        raise ValueError('新版本号必须大于现有发布版本；不覆盖旧 ZIP')
    sync_shared()
    (SKILL / 'VERSION').write_text(str(version) + '\n', encoding='utf-8')
    archive_path = ROOT / f'code2drawio-skill-v{version}.zip'
    files = sorted(p for p in SKILL.rglob('*') if p.is_file()
                   and '__pycache__' not in p.parts and p.name != '.DS_Store')
    directories = {SKILL}
    for p in files:
        directories.update(parent for parent in p.parents if parent == SKILL or SKILL in parent.parents)
    with ZipFile(archive_path, 'x') as archive:
        for p in sorted(directories):
            entry = ZipInfo(p.relative_to(ROOT).as_posix() + '/')
            entry.create_system = 3
            entry.external_attr = (0o40755 << 16) | 0x10
            entry.compress_type = ZIP_STORED
            archive.writestr(entry, b'')
        for p in files:
            entry = ZipInfo(p.relative_to(ROOT).as_posix())
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            entry.compress_type = ZIP_DEFLATED
            archive.writestr(entry, p.read_bytes())
    with ZipFile(archive_path) as archive:
        assert archive.testzip() is None
    print(f'{archive_path}: version {version}, {len(files)} files')
    return archive_path


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', type=int, help='Optional explicit release number; must exceed existing releases')
    args = parser.parse_args()
    try:
        package(args.version)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'error: {exc}\n')
