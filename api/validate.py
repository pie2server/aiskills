"""Serverless validation endpoint (Vercel Python runtime) reusing scripts/validator.py."""
import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / 'scripts'
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import serve  # noqa: E402
import validator  # noqa: E402


class handler(BaseHTTPRequestHandler):
    """Handle POST /api/validate on serverless platforms."""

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
        self._send_json(result, 200 if result['ok'] else 422)

    def _send_json(self, obj, status=200):
        body = json.dumps(obj).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
