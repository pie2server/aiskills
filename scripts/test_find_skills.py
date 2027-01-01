"""Checks for scripts/find_skills.py. Uses made-up GitHub answers, so it needs no internet."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import find_skills as fs


def github(url, limit=0):
    if '/search/' in url:
        return json.dumps({'items': [repo('a/one', 500), repo('b/broken', 900)]})
    if '/git/trees/' in url:
        if 'b/broken' in url:
            raise fs.FindError('down')
        return json.dumps({'tree': [{'type': 'blob', 'path': p} for p in ('skills/x/SKILL.md', 'docs/fr/x/SKILL.md', 'README.md')]})
    if 'raw.githubusercontent.com' in url:
        return '---\nname: x\ndescription: Sorts your files neatly. Use when messy.\n---\nbody'
    return json.dumps(repo(url.split('/repos/')[1], 5))


def repo(name, stars):
    return {'full_name': name, 'default_branch': 'main', 'description': 'd', 'stargazers_count': stars, 'private': name == 'c/secret', 'topics': ['codex-skill', 'claude-code']}


class FindSkillsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (patch.object(fs, 'OUTPUT', Path(tmp.name) / 'out.json'), patch.object(fs, '_get', github)):
            p.start()
            self.addCleanup(p.stop)

    def test_repo_names(self):
        for text in ('a/b', 'https://github.com/a/b', 'https://github.com/a/b.git', ' a/b/ ', 'https://github.com/a/b/tree/main/x'):
            self.assertEqual(fs.parse_repo(text), 'a/b')
        for text in ('', 'a', 'https://evil.example/a/b', 'a/..', 'a b/c', None):
            self.assertRaises(fs.FindError, fs.parse_repo, text)

    def test_read_skill(self):
        self.assertEqual(fs.read_skill('---\nname: "t"\ndescription: >-\n  Makes tidy\n  tables. More text.\n---'), ('t', 'Makes tidy tables.'))
        self.assertIsNone(fs.read_skill('# No header'))
        self.assertIsNone(fs.read_skill('---\nname: t\n---'))
        self.assertIsNone(fs.read_skill('---\nname: t\ndescription: Best online casino bonus codes\n---'))

    def test_pick_paths(self):
        self.assertEqual(fs.pick_paths(['docs/fr/x/SKILL.md', 'skills/x/SKILL.md', 'tests/y/SKILL.md', 'SKILL.md', 'a.md']), ['', 'skills/x'])
        self.assertEqual(fs.pick_paths(['.claude/skills/dev/SKILL.md', 'skills/x/SKILL.md']), ['skills/x'])
        self.assertEqual(fs.pick_paths(['.claude/skills/x/SKILL.md']), ['.claude/skills/x'])

    def test_update(self):
        fs.update('a/mine')
        data = fs.update()
        self.assertEqual([p['name'] for p in data['plugins']], ['a/one', 'a/mine'], 'keeps added repos, skips a broken one')
        self.assertEqual(data['plugins'][0]['apps'], ['claude', 'codex'])
        self.assertEqual(data['plugins'][0]['skills'], [{'name': 'x', 'summary': 'Sorts your files neatly.', 'source': 'https://github.com/a/one/tree/main/skills/x'}])
        self.assertEqual(data, fs.load())
        self.assertRaises(fs.FindError, fs.update, 'c/secret')

    def test_oldest_first(self):
        with patch.object(fs, 'MAX_CALLS', 1), patch.dict(fs.os.environ, {'GITHUB_TOKEN': ''}):
            fs.update('a/one')  # checked today, so b/broken goes first and a/one is left as it was
            with patch.object(fs, 'scan', wraps=fs.scan) as scan:
                data = fs.update()
        self.assertEqual([c.args[0]['full_name'] for c in scan.call_args_list], ['b/broken'])
        self.assertEqual([p['name'] for p in data['plugins']], ['a/one'])

    def test_apps(self):
        self.assertEqual(fs.apps_for({'full_name': 'openai/plugins'}), ['codex'])
        self.assertEqual(fs.apps_for({'full_name': 'x/y', 'topics': ['antigravity-skills']}), ['antigravity'])
        self.assertEqual(fs.apps_for({'full_name': 'x/y', 'topics': ['agent-skills']}), [])


if __name__ == '__main__':
    unittest.main()
