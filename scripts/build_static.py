"""Build a standalone static site bundle in dist/ for GitHub Pages, Vercel, or Cloudflare Pages."""
import json
import os
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import serve  # noqa: E402

ROOT = SCRIPT_DIR.parent
DIST_DIR = ROOT / 'dist'
CONTACT_MISSING = 'To be added before this site is published.'


def build_static():
    """Generate dist/ with static HTML, assets, JSON catalog chunks, search index, and guides."""
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True)

    shutil.copytree(ROOT / 'assets', DIST_DIR / 'assets')

    api_dir = DIST_DIR / 'api'
    api_dir.mkdir(parents=True)
    serve.reload_state()
    (api_dir / 'catalog.json').write_bytes(serve.STATE['catalog_json'])

    for (topic_id, slug), raw in serve.STATE['skill_map'].items():
        skill_dir = api_dir / 'skill' / topic_id
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / f'{slug}.json').write_bytes(raw)

    (api_dir / 'search_index.json').write_bytes(serve.search_index_json(serve.STATE['all_items']))

    for key, (label, path) in serve.ALLOWED_GUIDES.items():
        content = path.read_text() if path.exists() else ''
        (api_dir / f'guide_{key}.json').write_text(json.dumps({'title': label, 'markdown': content}))

    if CONTACT_MISSING in (ROOT / 'PRIVACY.md').read_text():
        message = 'PRIVACY.md still needs a contact for privacy requests (replace "To be added").'
        if os.environ.get('CI'):
            raise SystemExit(message)  # never publish a privacy page without a contact
        print('Warning:', message)

    html = serve.HTML_PAGE.replace(
        '<script>',
        '<script>window.__STATIC_MODE__ = true;</script>\n  <script>',
        1,
    )
    (DIST_DIR / 'index.html').write_text(html)
    print(
        f'Static site built in {DIST_DIR} ({len(serve.STATE["skill_map"])} skill JSON files, '
        f'{len(serve.STATE["all_items"]):,} indexed resources)'
    )


if __name__ == '__main__':
    build_static()
