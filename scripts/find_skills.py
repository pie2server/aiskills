"""Collect public skills for Claude, ChatGPT Codex and Antigravity from GitHub into assets/github-skills.json.

    python3 scripts/find_skills.py               # refresh the most-starred skill repositories
    python3 scripts/find_skills.py owner/repo    # add or refresh one repository

Keeps only each skill's name, a one-sentence summary and a link. Set GITHUB_TOKEN to raise GitHub's hourly limit.
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import validator

OUTPUT = Path(__file__).resolve().parents[1] / 'assets' / 'github-skills.json'
TOPICS = ('claude-skills', 'claude-code-skills', 'agent-skills', 'codex-skills', 'codex-skill', 'antigravity-skills', 'antigravity-skill')
# The makers' own collections are always included, and in full.
OFFICIAL = {
    'anthropics/skills': 'claude',
    'openai/plugins': 'codex',
    'openai/skills': 'codex',
    'google/skills': 'antigravity',
    'google-gemini/gemini-skills': 'antigravity',
    'google-labs-code/stitch-skills': 'antigravity',
}
APP_WORDS = {'claude': ('claude',), 'codex': ('codex', 'chatgpt'), 'antigravity': ('antigravity',)}
MIN_STARS = 100
MAX_REPOS = 40  # per topic
MAX_PER_APP = 50
MAX_SKILLS = 60  # per repository, unless it is official
# shortcut: GitHub allows 60 calls an hour without a token, so each run reads the 50 repositories checked longest ago.
MAX_CALLS = 50


class FindError(Exception):
    """A problem worth showing to the person who asked."""


def _get(url, limit=40_000_000):
    headers = {'User-Agent': 'aiskills-skill-finder'}
    if url.startswith('https://api.github.com/') and os.environ.get('GITHUB_TOKEN'):
        headers['Authorization'] = f'Bearer {os.environ["GITHUB_TOKEN"]}'
    with urlopen(Request(url, headers=headers), timeout=20) as resp:
        return resp.read(limit).decode('utf-8', errors='replace')


def _api(path):
    try:
        return json.loads(_get(f'https://api.github.com{path}'))
    except HTTPError as e:
        if e.code in (403, 429):
            raise FindError('GitHub’s hourly limit is used up. Try again in an hour.') from e
        if e.code == 404:
            raise FindError('That repository was not found, or it is private.') from e
        raise FindError(f'GitHub answered with an error ({e.code}). Try again later.') from e
    except (URLError, TimeoutError, OSError, ValueError) as e:
        raise FindError('GitHub could not be reached. Check your connection and try again.') from e


def parse_repo(text):
    """Accept owner/repo or any github.com link to it."""
    m = re.fullmatch(r'(?:https?://(?:www\.)?github\.com/)?([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?(?:/.*)?', str(text or '').strip())
    if not m or m[2] in ('.', '..'):
        raise FindError('Enter a GitHub repository such as owner/repo.')
    return f'{m[1]}/{m[2]}'


def read_skill(text):
    """Return (name, one-sentence summary) from a SKILL.md header, or None when it is missing or looks like spam."""
    head = re.match(r'\ufeff?---[ \t]*\r?\n(.*?)\r?\n---', text, re.S)
    if not head:
        return None
    fields, key = {}, None
    for line in head[1].splitlines():
        m = re.match(r'([A-Za-z_-]+):\s*(.*)', line)
        if m:
            key = m[1].lower()
            fields[key] = '' if re.fullmatch(r'[>|][+-]?', m[2].strip()) else m[2]
        elif key and line.startswith((' ', '\t')):
            fields[key] += ' ' + line.strip()
    name, about = (re.sub(r'[\s\x00-\x1f]+', ' ', fields.get(k, '')).strip().strip('"\'').strip() for k in ('name', 'description'))
    about = re.split(r'(?<=[.!?。])\s+|\s+(?:Use (?:when|this|for)|Triggers?\b)', about)[0].strip()
    if len(about) > 170:
        about = about[:168].rsplit(' ', 1)[0].rstrip(',;:—-') + '…'
    if not name or len(name) > 80 or len(about) < 10 or validator._has_spam_text(f'{name} {about}'):
        return None
    return name, about


def pick_paths(paths):
    """One SKILL.md per skill folder name: many repositories keep translated or per-tool copies."""
    paths = [p for p in paths if p.split('/')[-1] == 'SKILL.md']
    # Hidden folders such as .claude/ usually hold a project's own developer skills.
    paths = [p for p in paths if not re.search(r'(^|/)\.', p)] or paths
    best = {}
    for path in paths:
        parts = path.split('/')
        if {'node_modules', 'test', 'tests', 'fixtures', 'template', 'templates'} & set(parts):
            continue
        folder = '/'.join(parts[:-1])
        rank = (not folder.startswith('skills/'), len(parts), len(folder), folder)
        name = parts[-2] if len(parts) > 1 else ''
        if name not in best or rank < best[name]:
            best[name] = rank
    return sorted(rank[-1] for rank in best.values())


def apps_for(info):
    """Which apps a repository is for, going by the topics its owner gave it."""
    own = OFFICIAL.get(info['full_name'].lower())
    topics = ' '.join(info.get('topics') or [])
    return [app for app, words in APP_WORDS.items() if app == own or any(w in topics for w in words)]


def scan(info, pool):
    """Read one repository's skills. `info` is GitHub's description of the repository."""
    repo, branch = info['full_name'], info['default_branch']
    tree = _api(f'/repos/{repo}/git/trees/{quote(branch, safe="")}?recursive=1')
    folders = pick_paths(x['path'] for x in tree['tree'] if x['type'] == 'blob')

    def read(folder):
        path = f'{folder}/SKILL.md' if folder else 'SKILL.md'
        try:
            return read_skill(_get(f'https://raw.githubusercontent.com/{repo}/{quote(branch)}/{quote(path)}', 65536))
        except (URLError, TimeoutError, OSError):
            return None

    official = repo.lower() in OFFICIAL
    listed = folders if official else folders[:MAX_SKILLS]
    found = [(folder, skill) for folder, skill in zip(listed, pool.map(read, listed)) if skill]
    base = f'https://github.com/{repo}'
    return {
        'name': repo,
        'summary': ' '.join((info.get('description') or '').split())[:200] + (' (No longer updated by its owner.)' if info.get('archived') else ''),
        'apps': apps_for(info),
        'official': official,
        'checked': date.today().isoformat(),
        'source': base,
        'stars': info['stargazers_count'],
        'total': len(folders),
        'skills': [
            {'name': name, 'summary': about, 'source': f'{base}/tree/{quote(branch)}/{quote(folder)}' if folder else base}
            for folder, (name, about) in found
        ],
    }


def load():
    return json.loads(OUTPUT.read_text()) if OUTPUT.exists() else {'updated': '', 'plugins': []}


def update(only=None):
    """Refresh every repository, or add just one, then save and return the whole list."""
    saved = {p['name'].lower(): p for p in load()['plugins']}
    with ThreadPoolExecutor(24) as pool:
        if only:
            info = _api(f'/repos/{parse_repo(only)}')
            if info['private']:
                raise FindError('Only public repositories can be added.')
            entry = scan(info, pool)
            if not entry['skills']:
                raise FindError('No skills were found in that repository.')
            saved[entry['name'].lower()] = {**entry, 'added': True}
        else:
            repos = {}
            searches = [f'topic:{topic} stars:>={MIN_STARS} archived:false' for topic in TOPICS]
            for query in map(quote, [*searches, ' '.join(f'repo:{name}' for name in OFFICIAL)]):
                for info in _api(f'/search/repositories?q={query}&sort=stars&per_page={MAX_REPOS}')['items']:
                    repos[info['full_name'].lower()] = info
            ranked = sorted(repos.values(), key=lambda r: -r['stargazers_count'])
            wanted = {key for key in repos if key in OFFICIAL} | {r['full_name'].lower() for r in ranked[:MAX_REPOS]}
            for app in APP_WORDS:
                wanted.update([r['full_name'].lower() for r in ranked if app in apps_for(r)][:MAX_PER_APP])
            fresh = {key: p for key, p in saved.items() if p.get('added') or key in wanted}
            top = sorted((repos[key] for key in wanted), key=lambda r: (saved.get(r['full_name'].lower(), {}).get('checked', ''), -r['stargazers_count']))
            if not os.environ.get('GITHUB_TOKEN'):
                top = top[:MAX_CALLS]

            def scan_or_keep(info):
                try:
                    return scan(info, pool)
                except FindError as e:
                    print(f'{info["full_name"]}: {e}', file=sys.stderr)
                    return saved.get(info['full_name'].lower())  # keep what we had

            with ThreadPoolExecutor(6) as repo_pool:
                entries = list(repo_pool.map(scan_or_keep, top))
            for info, entry in zip(top, entries):
                key = info['full_name'].lower()
                if entry:  # one without skills is kept too, so the next run does not read it first again
                    fresh[key] = {**entry, **({'added': True} if saved.get(key, {}).get('added') else {})}
            if not any(p['skills'] for p in fresh.values()):
                raise FindError('No skills could be read from GitHub. The old list was kept.')
            saved = fresh
    data = {'updated': date.today().isoformat(), 'plugins': sorted(saved.values(), key=lambda p: (not p.get('official'), -p['stars']))}
    partial = OUTPUT.with_suffix('.tmp')
    partial.write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n')
    partial.replace(OUTPUT)
    return data


if __name__ == '__main__':
    try:
        result = update(sys.argv[1] if len(sys.argv) > 1 else None)
    except FindError as error:
        sys.exit(str(error))
    print(f'{sum(len(p["skills"]) for p in result["plugins"]):,} skills from {sum(bool(p["skills"]) for p in result["plugins"])} repositories')
