"""Serverless submission endpoint that validates sources and opens a GitHub PR or Issue."""
import base64
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / 'scripts'
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import serve  # noqa: E402
import validator  # noqa: E402


# shortcut: one shared cap, so a flood also pauses real submissions; add a per-person limit if that happens.
MAX_OPEN_SUBMISSIONS = 20


def _gh_api(method, path, token, payload=None):
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    req = Request(
        f'https://api.github.com{path}',
        data=data,
        method=method,
        headers={
            'Authorization': f'Bearer {token}',
            'Accept': 'application/vnd.github+json',
            'User-Agent': 'aiskills-bot/1.0',
            'Content-Type': 'application/json',
        },
    )
    with urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _submissions_full(repo, token):
    """Count waiting submissions on GitHub, because serverless instances share no memory."""
    pulls = _gh_api('GET', f'/repos/{repo}/pulls?state=open&per_page=100', token)
    return sum(p['head']['ref'].startswith('submit-') for p in pulls) >= MAX_OPEN_SUBMISSIONS


def _create_github_pr(clean, score, repo, token):
    """Create a branch, commit the updated/new skill JSON, and open a GitHub PR."""
    repo_info = _gh_api('GET', f'/repos/{repo}', token)
    base_branch = repo_info.get('default_branch', 'main')
    ref = _gh_api('GET', f'/repos/{repo}/git/ref/heads/{base_branch}', token)
    base_sha = ref['object']['sha']

    branch = f'submit-{clean["topic"]}-{int(time.time())}'
    _gh_api('POST', f'/repos/{repo}/git/refs', token, {'ref': f'refs/heads/{branch}', 'sha': base_sha})

    record = {'title': clean['title'], 'type': clean['type'], 'url': clean['url']}
    if clean['level'] is not None:
        record['level'] = clean['level']
    if clean['author']:
        record['author'] = clean['author']

    if clean['mode'] == 'skill':
        slug = validator.next_skill_slug(clean['topic'])
        rel_path = f'resources/{clean["topic"]}/{slug}.json'
        content_obj = {'skill': clean['skill_name'], 'resources': [record]}
        file_sha = None
        pr_title = f'Add skill "{clean["skill_name"]}" ({slug.upper()})'
    else:
        slug = clean['skill_slug']
        rel_path = f'resources/{clean["topic"]}/{slug}.json'
        existing = _gh_api('GET', f'/repos/{repo}/contents/{rel_path}?ref={base_branch}', token)
        file_sha = existing['sha']
        content_obj = json.loads(base64.b64decode(existing['content']).decode('utf-8'))
        content_obj['resources'].append(record)
        pr_title = f'Add "{clean["title"][:60]}" to {slug.upper()}'

    encoded = base64.b64encode((json.dumps(content_obj, indent=2, ensure_ascii=False) + '\n').encode('utf-8')).decode('ascii')
    put_body = {'message': pr_title, 'content': encoded, 'branch': branch}
    if file_sha:
        put_body['sha'] = file_sha
    _gh_api('PUT', f'/repos/{repo}/contents/{rel_path}', token, put_body)

    contrib_line = f'\nContributor: @{clean["contributor"]}' if clean.get('contributor') else ''
    pr = _gh_api('POST', f'/repos/{repo}/pulls', token, {
        'title': pr_title,
        'head': branch,
        'base': base_branch,
        'body': f'Automated validated submission from aiskills.\n\n- Source: {clean["url"]}\n- Trust Score: {score}/100{contrib_line}',
    })
    return pr.get('html_url')


class handler(BaseHTTPRequestHandler):
    """Handle POST /api/submit on serverless platforms."""

    def do_POST(self):
        length = int(self.headers.get('Content-Length') or 0)
        if length <= 0 or length > 32768:
            self._send_json({'ok': False, 'score': 0, 'checks': [{'label': 'Request check', 'passed': False, 'detail': 'Invalid payload size'}]}, 400)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode('utf-8'))
        except Exception:
            self._send_json({'ok': False, 'score': 0, 'checks': [{'label': 'JSON parse', 'passed': False, 'detail': 'Invalid JSON payload'}]}, 400)
            return

        result = validator.validate_submission(
            payload,
            serve.STATE['existing_urls'],
            serve.STATE['topics_by_id'],
            existing_canonical=serve.STATE['existing_canonical'],
            skill_titles_map=serve.STATE['skill_titles_map'],
        )
        if not result['ok']:
            self._send_json(result, 422)
            return

        clean = result['sanitized']
        token = os.environ.get('GITHUB_TOKEN', '').strip()
        repo = os.environ.get('AISKILLS_GITHUB_REPO', '').strip()
        if token and repo:
            try:
                if _submissions_full(repo, token):
                    self._send_json({'ok': False, 'score': result['score'], 'checks': [*result['checks'], {'label': 'Submission limit', 'passed': False, 'detail': 'Too many submissions are waiting for review; please try again later'}]}, 429)
                    return
                pr_url = _create_github_pr(clean, result['score'], repo, token)
                self._send_json({**result, 'pr_url': pr_url}, 200)
                return
            except Exception as e:
                self._send_json({'ok': False, 'score': result['score'], 'checks': [*result['checks'], {'label': 'GitHub PR creation', 'passed': False, 'detail': str(e)}]}, 502)
                return

        if repo:
            title_q = quote(f'Verified submission: {clean["title"][:80]}')
            body_q = quote(f'Topic: {clean["topic"]}\nSkill: {clean["skill_name"] or clean["skill_slug"]}\nURL: {clean["url"]}\nTrust Score: {result["score"]}/100')
            issue_url = f'https://github.com/{repo}/issues/new?title={title_q}&body={body_q}'
            self._send_json({**result, 'issue_url': issue_url}, 200)
            return

        self._send_json({
            'ok': False,
            'score': result['score'],
            'checks': [*result['checks'], {'label': 'Deployment config', 'passed': False, 'detail': 'Set GITHUB_TOKEN and AISKILLS_GITHUB_REPO env vars to enable automatic PR creation'}],
        }, 501)

    def _send_json(self, obj, status=200):
        body = json.dumps(obj).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
