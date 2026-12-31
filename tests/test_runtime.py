"""Portable offline tests for the public navigation entry."""
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runtime = load('tested_runtime', ROOT / 'scripts/skill_lab.py')
checker_path = ROOT / '.github/scripts/check_release.py'
checker = load('tested_release_check', checker_path) if checker_path.exists() else None
SHA = 'a' * 40


def catalog():
    return {'schema_version': 2, 'tools': [{'id': 'sample-skill', 'access': 'public',
            'repository': 'buluslan/sample-skill', 'commit': SHA, 'skill_name': 'sample-skill'}]}


def package(name='sample-skill', unsafe=False):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w:gz') as archive:
        for path, data, mode in [
            ('wrapper/SKILL.md', ('---\nname: ' + name + '\ndescription: Example\n---\n').encode(), 0o644),
            ('wrapper/scripts/example.sh', b'#!/bin/sh\nexit 0\n', 0o755),
            ('wrapper/../escape' if unsafe else 'wrapper/references/info.md', b'Example\n', 0o644)]:
            member = tarfile.TarInfo(path)
            member.size, member.mode = len(data), mode
            archive.addfile(member, io.BytesIO(data))
    return raw.getvalue()


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        for target in ('socket.create_connection', 'socket.socket.connect', 'subprocess.Popen'):
            patch = mock.patch(target, side_effect=AssertionError('offline test: no external I/O'))
            patch.start()
            self.addCleanup(patch.stop)

    def test_real_catalog_is_strict_and_matches_homepage_entries(self):
        obj = runtime.validate_catalog(json.loads((ROOT / 'catalog.json').read_text()))
        import re
        identifiers = set(re.findall(r'\|.*?`([a-z0-9]+(?:-[a-z0-9]+)*)`', (ROOT / 'README.md').read_text()))
        self.assertEqual(identifiers, {item['id'] for item in obj['tools']})
        self.assertFalse(any(item['repository'] == 'buluslan/skill-lab' for item in obj['tools']))

    def test_foreign_repository_rejected(self):
        obj = catalog()
        obj['tools'][0]['repository'] = 'other/sample-skill'
        with self.assertRaises(runtime.NavError):
            runtime.validate_catalog(obj)

    def test_unpinned_commit_rejected(self):
        obj = catalog()
        obj['tools'][0]['commit'] = 'main'
        with self.assertRaises(runtime.NavError):
            runtime.validate_catalog(obj)

    def test_duplicate_catalog_keys_rejected(self):
        with self.assertRaises(ValueError):
            runtime._json(b'{"tools":[],"tools":[]}')

    def test_preview_does_not_create_target_or_download(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'skills'
            fetch = mock.Mock(side_effect=AssertionError('no download'))
            result = runtime.install(catalog(), 'sample-skill', target, fetch)
            self.assertEqual(result['status'], 'preview')
            self.assertFalse(target.exists())
            fetch.assert_not_called()

    def test_complete_install_permissions_reuse_and_local_edits(self):
        payload = package()
        with tempfile.TemporaryDirectory() as folder:
            calls = []
            def fetch(repository, commit, path):
                calls.append((repository, commit))
                Path(path).write_bytes(payload)
            root = Path(folder) / 'skills'
            self.assertEqual(runtime.install(catalog(), 'sample-skill', root, fetch, apply=True)['status'], 'installed')
            target = root / 'sample-skill'
            import stat
            self.assertEqual(stat.S_IMODE((target / 'SKILL.md').stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((target / 'scripts/example.sh').stat().st_mode), 0o700)
            self.assertTrue((target / 'references/info.md').is_file())
            self.assertEqual(runtime.install(catalog(), 'sample-skill', root, fetch, apply=True)['status'], 'already_installed')
            (target / 'SKILL.md').write_text('local customization')
            with self.assertRaises(runtime.NavError) as caught:
                runtime.install(catalog(), 'sample-skill', root, fetch, apply=True)
            self.assertEqual(caught.exception.code, 'CONFLICT')
            self.assertEqual((target / 'SKILL.md').read_text(), 'local customization')
            self.assertEqual(calls, [('buluslan/sample-skill', SHA)])

    def test_alias_uses_declared_skill_name(self):
        obj = catalog()
        obj['tools'][0]['skill_name'] = 'actual-name'
        with tempfile.TemporaryDirectory() as folder:
            def fetch(repository, commit, path):
                Path(path).write_bytes(package('actual-name'))
            result = runtime.install(obj, 'sample-skill', folder, fetch, apply=True)
            self.assertEqual(Path(result['target']).name, 'actual-name')

    def test_unsafe_archive_is_rejected_without_partial_target(self):
        with tempfile.TemporaryDirectory() as folder:
            def fetch(repository, commit, path):
                Path(path).write_bytes(package(unsafe=True))
            with self.assertRaises(runtime.NavError):
                runtime.install(catalog(), 'sample-skill', folder, fetch, apply=True)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_welcome_uses_real_catalog_counts(self):
        tools = runtime.validate_catalog(json.loads((ROOT / 'catalog.json').read_text()))['tools']
        welcome = runtime.welcome_text(tools)
        self.assertTrue(welcome.startswith('欢迎来到 bulus Skill Lab\n让 AI 真正参与到你的跨境电商生意中。'))
        self.assertIn(f'{len(tools)} 个工具', welcome)
        for access, label in [('public', '免费'), ('member', '会员')]:
            count = sum(item['access'] == access for item in tools)
            self.assertIn(f'{count} 个{label}', welcome)
        self.assertTrue(welcome.endswith('不用拘泥于这些选项，直接跟我聊天就行。'))

    def test_local_entry_has_valid_version(self):
        self.assertEqual(runtime._entry_version((ROOT / 'SKILL.md').read_bytes()), '0.2.0')

    def test_versions_use_numeric_order_and_never_request_downgrade(self):
        self.assertLess(runtime._version_order('0.9.0', '0.10.0'), 0)
        self.assertGreater(runtime._version_order('1.0.0', '1.0.0-rc.1'), 0)
        self.assertEqual(runtime._version_order('1.0.0+one', '1.0.0+two'), 0)

    def test_version_check_is_read_only_and_does_not_use_gh(self):
        import base64
        data = (ROOT / 'SKILL.md').read_bytes()
        public = mock.Mock()
        public.read_json.return_value = {'type': 'file', 'encoding': 'base64',
                                         'content': base64.b64encode(data).decode()}
        public.archive.side_effect = AssertionError('no package download')
        with mock.patch.object(runtime, 'GitHub', side_effect=AssertionError('no gh')):
            result = runtime.check_entry_update(public, SHA, ROOT / 'SKILL.md')
        self.assertEqual(result['status'], 'same_version')
        self.assertIs(result['same_skill_file'], True)
        self.assertFalse(result['updated'])
        public.archive.assert_not_called()
        public.read_json.assert_called_once_with('repos/buluslan/skill-lab/contents/SKILL.md?ref=' + SHA)

    def test_version_failure_is_unknown_not_latest(self):
        public = mock.Mock()
        public.read_json.side_effect = RuntimeError('private raw response')
        result = runtime.check_entry_update(public, SHA, ROOT / 'SKILL.md')
        self.assertEqual(result['status'], 'unknown')
        self.assertNotIn('private raw response', json.dumps(result))


class ReleaseCheckTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(checker, 'combined directory-entry release checker is not implemented')
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for relative in ['README.md', 'SKILL.md', 'catalog.json', 'release.yml', 'LICENSE', 'CHANGELOG.md']:
            shutil.copyfile(ROOT / relative, self.root / relative)
        shutil.copytree(ROOT / 'assets', self.root / 'assets')
        shutil.copytree(ROOT / 'references', self.root / 'references')
        shutil.copytree(ROOT / '.github', self.root / '.github')
        shutil.copytree(ROOT / 'scripts', self.root / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))

    def test_real_release_passes_without_modifying_homepage(self):
        self.assertEqual(checker.check(self.root), [])

    def test_homepage_change_is_blocked(self):
        with (self.root / 'README.md').open('a') as file:
            file.write('\nchanged\n')
        self.assertTrue(any('homepage' in error for error in checker.check(self.root)))

    def test_version_mismatch_is_blocked(self):
        file = self.root / 'release.yml'
        file.write_text(file.read_text().replace('version: 0.2.0', 'version: 0.2.1'))
        self.assertTrue(any('version' in error for error in checker.check(self.root)))

    def test_missing_rights_notice_is_blocked(self):
        (self.root / 'LICENSE').unlink()
        self.assertTrue(any('copyright' in error for error in checker.check(self.root)))

    def test_extra_private_configuration_is_blocked(self):
        (self.root / 'config.json').write_text('{}')
        self.assertTrue(any('private' in error for error in checker.check(self.root)))


if __name__ == '__main__':
    unittest.main()
