"""Checks that the web app refuses edits it should not accept. Never changes the real catalog."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'api')]

import insights  # noqa: E402
import serve  # noqa: E402
import submit  # noqa: E402


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = serve.ReusableTCPServer(('127.0.0.1', 0), serve.Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, method, path, body=None, **headers):
        conn = HTTPConnection('127.0.0.1', self.port, timeout=20)
        conn.request(method, path, None if body is None else json.dumps(body),
                     {k.replace('_', '-'): v for k, v in headers.items()})
        status = conn.getresponse().status
        conn.close()
        return status

    def test_only_own_page_can_edit(self):
        # The link does not exist, so an accepted edit answers 404 and changes nothing.
        edit = {'topic': 'ads', 'skill_slug': 'ad-101', 'action': 'remove', 'old_url': 'https://missing.example'}
        own = {'Content_Type': 'application/json', 'Origin': f'http://127.0.0.1:{self.port}'}
        self.assertEqual(self.call('POST', '/api/fix-link', edit, **own), 404)
        for bad in (
            {'Origin': 'https://evil.example'},
            {'Origin': 'null'},
            {'Content_Type': 'text/plain'},
            {'Host': f'evil.example:{self.port}', 'Origin': f'http://evil.example:{self.port}'},
        ):
            self.assertEqual(self.call('POST', '/api/fix-link', edit, **{**own, **bad}), 403, bad)

    def test_edit_stays_inside_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'x.json'
            target.write_text('{"resources": [{"url": "https://a.example"}]}')
            before = target.read_text()
            body = {'topic': os.path.relpath(tmp, serve.RESOURCES_DIR), 'skill_slug': 'x', 'url': 'https://a.example', 'level': 2}
            with patch.object(serve.catalog_builder, 'build'):
                self.assertEqual(self.call('POST', '/api/rate-resource', body, Content_Type='application/json'), 404)
            self.assertEqual(target.read_text(), before)

    def test_bad_numbers_still_get_an_answer(self):
        self.assertEqual(self.call('GET', '/api/unrated?topic=ads&slug=ad-101&limit=abc'), 200)

    def test_level_guesses(self):
        # Hide every fifth rating, guess it, and compare with the real one.
        items = serve.STATE['all_items']
        hidden = {i['url']: i['level'] for i in [i for i in items if i['level']][::5]}
        guesses = insights.guess_levels([{**i, 'level': None} if i['url'] in hidden else i for i in items])
        checked = [guesses[url] == level for url, level in hidden.items() if url in guesses]
        self.assertGreater(len(checked), len(hidden) / 2)
        self.assertGreater(sum(checked) / len(checked), 0.8)
        self.assertEqual(insights.guess_levels([]), {})

    def test_find_duplicates(self):
        titles = ['LoRA vs Full Fine-tuning: An Illusion', 'LoRA vs full fine tuning - an illusion', 'Introduction', 'Introduction']
        groups = insights.find_duplicates([{'title': t} for t in titles])
        self.assertEqual([[i['title'] for i in g] for g in groups], [titles[:2]])

    def test_usernames_are_forgotten(self):
        now = serve.datetime.now(serve.timezone.utc)
        old = (now - serve.timedelta(days=serve.KEEP_USERNAME_DAYS + 1)).isoformat()
        with tempfile.TemporaryDirectory() as tmp, patch.object(serve, 'COMMUNITY_LOG_PATH', Path(tmp) / 'log.json'):
            serve._save_community_log({'pending': [{'timestamp': old, 'contributor': 'Old'}], 'recent': [
                {'timestamp': now.isoformat(), 'contributor': 'Ann'}, {'timestamp': now.isoformat(), 'contributor': 'Bob'}]})
            self.assertEqual(serve.forget('@ann'), 1)
            saved = json.loads(serve.COMMUNITY_LOG_PATH.read_text())
            self.assertEqual([e['contributor'] for e in saved['pending'] + saved['recent']], ['', '', 'Bob'])

    def test_ip_addresses_are_dropped(self):
        with patch.dict(serve.RATE_BUCKET, {'1.2.3.4': [serve.time.time() - 61]}, clear=True), patch.object(serve.threading, 'Timer') as timer:
            self.assertEqual([serve._check_rate_limit('5.6.7.8') for _ in range(13)], [True] * 12 + [False])
            self.assertEqual(timer.call_args.args, (61, serve._drop_ip, ['5.6.7.8']))
            for ip in ('1.2.3.4', '5.6.7.8', 'unknown'):
                serve._drop_ip(ip)
            self.assertEqual(list(serve.RATE_BUCKET), ['5.6.7.8'])

    def test_submission_cap(self):
        def waiting(n):
            return [{'head': {'ref': f'submit-ads-{i}'}} for i in range(n)] + [{'head': {'ref': 'my-fix'}}]
        for count, full in ((submit.MAX_OPEN_SUBMISSIONS - 1, False), (submit.MAX_OPEN_SUBMISSIONS, True)):
            with patch.object(submit, '_gh_api', return_value=waiting(count)):
                self.assertEqual(submit._submissions_full('me/repo', 'x'), full)


if __name__ == '__main__':
    unittest.main()
