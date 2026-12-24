#!/usr/bin/env python3
"""Offline release checks for the combined homepage and navigation entry."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

# Item 3: e333/e341 approved the baseline; e409 authorizes release after service acceptance.
# Coordinator message msg_5f1dd4c643da confirms only the two release-status edits.
# This records delegated scope interpretation, not direct owner approval of this hash.
HOMEPAGE_SHA256 = '4f4ba596c68a10a18168b06ffbcccdc8337bcc9f67d211bf023549d76dfe4d17'


def check(root):
    root = Path(root)
    errors = []
    try:
        homepage = (root / 'README.md').read_bytes()
        if hashlib.sha256(homepage).hexdigest() != HOMEPAGE_SHA256:
            errors.append('homepage changed: retain the approved directory homepage')
        text = homepage.decode('utf-8')
        for link in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)', text):
            if '://' not in link and not link.startswith('#') and not (root / link.split('#')[0]).is_file():
                errors.append('homepage asset missing: ' + link)
    except (OSError, UnicodeError):
        errors.append('homepage missing or invalid')
        text = ''
    try:
        values = {}
        for line in (root / 'release.yml').read_text().splitlines():
            if not line.strip() or line.startswith('#'):
                continue
            key, value = line.split(':', 1)
            if key in values:
                raise ValueError
            values[key] = value.strip()
        expected = {'name': 'bulus-skill-lab', 'display_name': 'bulus Skill Lab',
                    'developer': 'buluslan', 'brand': '新西楼.AI', 'visibility': 'public',
                    'github_owner': 'buluslan', 'repository': 'buluslan/skill-lab',
                    'license': 'LicenseRef-All-Rights-Reserved',
                    'publish_tencent': 'false', 'publish_xhs': 'false'}
        if any(values.get(key) != value for key, value in expected.items()):
            errors.append('release metadata identity, rights or platform mismatch')
    except (OSError, ValueError, UnicodeError):
        values = {}
        errors.append('release metadata missing or invalid')
    try:
        runtime_path = root / 'scripts/skill_lab.py'
        ast.parse(runtime_path.read_text())
        spec = importlib.util.spec_from_file_location('checked_navigation_runtime', runtime_path)
        runtime = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runtime)
        version = runtime._entry_version((root / 'SKILL.md').read_bytes())
        if values.get('version') != version or ('## ' + version + '\n') not in (root / 'CHANGELOG.md').read_text():
            errors.append('version mismatch between entry, release metadata and changelog')
        catalog = runtime.validate_catalog(runtime._json((root / 'catalog.json').read_bytes()))
        identifiers = set(re.findall(r'\|.*?`([a-z0-9]+(?:-[a-z0-9]+)*)`', text))
        if identifiers != {item['id'] for item in catalog['tools']}:
            errors.append('catalog does not match homepage tool entries')
        skill = (root / 'SKILL.md').read_text()
        if not all(marker in skill for marker in ['调用Skill时必须介绍', 'buluslan', '新西楼.AI', '实战圈介绍与加入指引']):
            errors.append('entry attribution or community guidance missing')
        for link in re.findall(r'\]\(([^)]+)\)', skill):
            if '://' not in link and not link.startswith('#') and not (root / link.split('#')[0]).is_file():
                errors.append('entry reference missing: ' + link)
    except Exception:
        errors.append('entry version, catalog or runtime validation failed')
    try:
        rights = (root / 'LICENSE').read_text()
        if 'All rights reserved.' not in rights or 'No open-source license' not in rights:
            errors.append('copyright notice does not reserve rights')
    except OSError:
        errors.append('copyright notice missing')
    if not (root / '.github/workflows/ci.yml').is_file():
        errors.append('offline CI workflow missing')
    for file in root.rglob('*'):
        relative = file.relative_to(root)
        if '.git' in relative.parts or '__pycache__' in relative.parts or not file.is_file():
            continue
        if file.name in {'.env', '.mcp.json', 'config.json', 'ledger.json'} or any(
                part in {'state', 'logs', 'reports', 'output', 'outputs'} for part in relative.parts):
            errors.append('private configuration or output in release tree: ' + str(relative))
        if file.suffix == '.py':
            try:
                ast.parse(file.read_text())
            except (SyntaxError, UnicodeError):
                errors.append('invalid Python: ' + str(relative))
    return errors


if __name__ == '__main__':
    problems = check(Path(__file__).resolve().parents[2])
    print(json.dumps({'status': 'BLOCK' if problems else 'PASS', 'errors': problems}, ensure_ascii=False))
    sys.exit(2 if problems else 0)
