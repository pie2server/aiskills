"""Local web server and refined interactive explorer for the aiskills catalog."""
import argparse
import http.server
import json
import mimetypes
import socketserver
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import catalog as catalog_builder  # noqa: E402
import validator  # noqa: E402

ROOT = SCRIPT_DIR.parent
RESOURCES_DIR = ROOT / 'resources'
BROWSE_DIR = ROOT / 'browse'
ASSETS_DIR = ROOT / 'assets'
COMMUNITY_LOG_PATH = SCRIPT_DIR / '.community_log.json'

ALLOWED_GUIDES = {
    'readme': ('Overview (README)', ROOT / 'README.md'),
    'contributing': ('Contribution Guide', ROOT / 'CONTRIBUTING.md'),
    'articles': ('Community Guides', ROOT / 'articles' / 'README.md'),
    'template': ('Article Template', ROOT / 'articles' / 'TEMPLATE.md'),
}

CATEGORY_GROUPS = [
    ('Getting Started', ['foundations', 'professions']),
    ('Engineering', ['vibecoding', 'agents', 'localai', 'robotics']),
    ('Research', ['ml', 'evals', 'quant']),
    ('Creative Work', ['imagegen', 'filmmaking', 'motion', 'audio', 'spatial', 'gamedev']),
    ('Publishing & Growth', ['creators', 'ads']),
]

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>aiskills — AI Learning Roadmap</title>
  <style>
    :root {
      --bg: #06080d;
      --surface: #0c1018;
      --surface-2: #131926;
      --surface-hover: #182030;
      --border: rgba(255, 255, 255, 0.08);
      --border-strong: rgba(255, 255, 255, 0.16);
      --text: #f3f4f6;
      --muted: #94a3b8;
      --dim: #64748b;
      --accent: #fb923c;
      --accent-strong: #f97316;
      --accent-soft: rgba(251, 146, 60, 0.13);
      --accent-border: rgba(251, 146, 60, 0.42);
      --green: #34d399;
      --green-soft: rgba(16, 185, 129, 0.12);
      --red: #f87171;
      --red-soft: rgba(248, 113, 113, 0.12);
      --amber: #fbbf24;
      --amber-soft: rgba(245, 158, 11, 0.12);
      --radius: 14px;
    }
    [data-theme="light"] {
      --bg: #f4f6fb;
      --surface: #ffffff;
      --surface-2: #f8fafc;
      --surface-hover: #eef2f6;
      --border: rgba(15, 23, 42, 0.1);
      --border-strong: rgba(15, 23, 42, 0.2);
      --text: #0f172a;
      --muted: #475569;
      --dim: #64748b;
      --accent: #ea580c;
      --accent-strong: #ea580c;
      --accent-soft: rgba(234, 88, 12, 0.1);
      --accent-border: rgba(234, 88, 12, 0.42);
      --green: #059669;
      --green-soft: rgba(16, 185, 129, 0.12);
      --red: #dc2626;
      --red-soft: rgba(239, 68, 68, 0.1);
      --amber: #d97706;
      --amber-soft: rgba(245, 158, 11, 0.12);
    }
    [data-theme="light"] .stat-btn.active,
    [data-theme="light"] .topic-btn.active,
    [data-theme="light"] .skill-tab.active,
    [data-theme="light"] .filter-pill.active,
    [data-theme="light"] .mode-tab.active {
      color: #c2410c;
    }
    [data-theme="light"] .badge.lvl-1 { color: #047857; }
    [data-theme="light"] .badge.lvl-2 { color: #0369a1; }
    [data-theme="light"] .badge.lvl-3 { color: #b45309; }
    [data-theme="light"] .badge.lvl-4 { color: #be185d; }
    [data-theme="light"] .badge.type-tag { color: #334155; }
    .mini-progress {
      width: 100%;
      height: 4px;
      border-radius: 999px;
      background: rgba(148, 163, 184, 0.18);
      overflow: hidden;
      margin-top: 5px;
    }
    .mini-progress-fill {
      height: 100%;
      background: var(--green);
      border-radius: 999px;
      transition: width 0.2s ease;
    }
    .note-box {
      margin-top: 5px;
      padding: 5px 9px;
      border-radius: 8px;
      background: var(--accent-soft);
      border: 1px solid var(--accent-border);
      font-size: 12px;
      color: var(--text);
    }
    .note-editor {
      display: flex;
      gap: 6px;
      margin-top: 6px;
      align-items: center;
      flex-wrap: wrap;
    }
    .note-editor input {
      flex: 1;
      min-width: 180px;
      background: var(--bg);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 8px;
      padding: 5px 9px;
      font-size: 12.5px;
      outline: none;
    }
    .triage-card {
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 18px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; }
    body {
      margin: 0;
      background:
        radial-gradient(1100px 500px at 80% -10%, rgba(251, 146, 60, 0.08), transparent 60%),
        radial-gradient(900px 420px at 10% 0%, rgba(56, 189, 248, 0.05), transparent 55%),
        var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }
    a { color: inherit; text-decoration: none; }
    button { font-family: inherit; }

    ::-webkit-scrollbar { width: 7px; height: 7px; }
    ::-webkit-scrollbar-track { background: transparent; }
    ::-webkit-scrollbar-thumb { background: rgba(255, 255, 255, 0.12); border-radius: 999px; }
    ::-webkit-scrollbar-thumb:hover { background: rgba(255, 255, 255, 0.22); }

    .container {
      max-width: 1320px;
      margin: 0 auto;
      padding: 20px 24px 56px;
    }

    /* Hero */
    .hero {
      position: relative;
      border-radius: 18px;
      overflow: hidden;
      border: 1px solid var(--border);
      background: var(--surface);
      margin-bottom: 22px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.45);
    }
    .hero-media { position: relative; background: #04060a; }
    .hero-media img {
      width: 100%;
      max-height: 260px;
      object-fit: cover;
      object-position: center;
      display: block;
    }
    .hero-media::after {
      content: "";
      position: absolute;
      inset: 0;
      background: linear-gradient(to bottom, transparent 55%, var(--surface) 100%);
      pointer-events: none;
    }
    .hero-bar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      padding: 14px 22px 18px;
      background: var(--surface);
    }
    .hero-desc { color: var(--muted); font-size: 14px; max-width: 580px; }
    .hero-desc strong { color: var(--text); font-weight: 600; }

    /* Interactive Stat & Action Bar */
    .stats { display: flex; gap: 7px; flex-wrap: wrap; align-items: center; }
    .stat-btn {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 7px 12px;
      border-radius: 999px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--text);
      font-size: 12.5px;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
      cursor: pointer;
      transition: all 0.16s ease;
    }
    .stat-btn:hover {
      background: var(--surface-hover);
      border-color: var(--accent-border);
      transform: translateY(-1px);
    }
    .stat-btn.active {
      background: var(--accent-soft);
      border-color: var(--accent-border);
      color: #fed7aa;
      box-shadow: 0 0 0 1px rgba(251, 146, 60, 0.2);
    }
    .stat-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--dim); }
    .stat-btn.active .stat-dot, .stat-btn:hover .stat-dot { background: var(--accent); }

    .cta-btn {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 7px 14px;
      border-radius: 999px;
      background: linear-gradient(135deg, var(--accent-strong), #ea580c);
      border: 1px solid rgba(255, 255, 255, 0.16);
      color: #fff;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.16s ease;
      box-shadow: 0 6px 18px rgba(249, 115, 22, 0.26);
    }
    .cta-btn:hover { filter: brightness(1.08); transform: translateY(-1px); }

    /* Main Grid */
    .layout { display: grid; grid-template-columns: 276px 1fr; gap: 20px; align-items: start; }
    @media (max-width: 920px) { .layout { grid-template-columns: 1fr; } }
    .panel {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px;
    }
    .sidebar {
      position: sticky;
      top: 18px;
      max-height: calc(100vh - 36px);
      overflow-y: auto;
      padding: 14px 12px;
    }
    @media (max-width: 920px) { .sidebar { position: static; max-height: none; } }
    .sidebar-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 2px 8px 10px;
      margin-bottom: 6px;
      border-bottom: 1px solid var(--border);
    }
    .sidebar-title {
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.09em;
      color: var(--dim);
    }
    .sidebar-reset {
      background: none;
      border: none;
      color: var(--accent);
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      padding: 2px 6px;
      border-radius: 6px;
    }
    .sidebar-reset:hover { background: var(--accent-soft); }

    .topic-list { display: flex; flex-direction: column; gap: 3px; }
    .topic-btn {
      width: 100%;
      text-align: left;
      background: transparent;
      border: 1px solid transparent;
      color: var(--muted);
      padding: 8px 10px;
      border-radius: 10px;
      cursor: pointer;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 13.5px;
      transition: all 0.14s ease;
    }
    .topic-btn:hover { background: var(--surface-2); color: var(--text); }
    .topic-btn.active {
      background: var(--accent-soft);
      border-color: var(--accent-border);
      color: #fed7aa;
      font-weight: 600;
    }
    .topic-count {
      font-size: 11.5px;
      color: var(--dim);
      font-variant-numeric: tabular-nums;
      background: rgba(255, 255, 255, 0.04);
      padding: 1px 7px;
      border-radius: 999px;
    }
    .topic-btn.active .topic-count { color: #fdba74; background: rgba(251, 146, 60, 0.15); }

    /* Skill Tabs */
    .skill-tabs { display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 14px; }
    .skill-tab {
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--muted);
      padding: 7px 12px;
      border-radius: 10px;
      cursor: pointer;
      font-size: 13px;
      font-variant-numeric: tabular-nums;
      transition: all 0.14s ease;
    }
    .skill-tab:hover { color: var(--text); border-color: var(--border-strong); background: var(--surface-hover); }
    .skill-tab.active {
      background: var(--accent-soft);
      border-color: var(--accent-border);
      color: #fed7aa;
      font-weight: 600;
    }

    /* View Header & Progress */
    .header-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      margin-bottom: 12px;
      flex-wrap: wrap;
    }
    .view-title { margin: 0; font-size: 21px; font-weight: 700; letter-spacing: -0.015em; }
    .header-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .view-subtitle { font-size: 13px; color: var(--muted); font-variant-numeric: tabular-nums; }
    .progress-chip {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-size: 12px;
      color: var(--green);
      background: var(--green-soft);
      border: 1px solid rgba(52, 211, 153, 0.25);
      padding: 3px 10px;
      border-radius: 999px;
      font-variant-numeric: tabular-nums;
    }

    /* Search & Filter Controls */
    .controls { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 10px; align-items: center; }
    .search-wrap { position: relative; flex: 1; min-width: 220px; }
    .search-input {
      width: 100%;
      background: var(--bg);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 10px;
      padding: 9px 36px 9px 13px;
      font-size: 13.5px;
      outline: none;
    }
    .search-input:focus { border-color: var(--accent-border); }
    .kbd-hint {
      position: absolute;
      right: 10px;
      top: 50%;
      transform: translateY(-50%);
      font-size: 11px;
      color: var(--dim);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 1px 6px;
      pointer-events: none;
    }
    .mini-btn {
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 10px;
      padding: 8px 12px;
      font-size: 12.5px;
      font-weight: 500;
      cursor: pointer;
      transition: all 0.14s ease;
    }
    .mini-btn:hover { border-color: var(--accent-border); background: var(--surface-hover); }
    .mini-btn.approve { color: var(--green); border-color: rgba(52, 211, 153, 0.35); background: var(--green-soft); }
    .mini-btn.reject { color: var(--red); border-color: rgba(248, 113, 113, 0.35); background: var(--red-soft); }

    .filter-row { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; align-items: center; }
    .filter-pill {
      background: rgba(255, 255, 255, 0.03);
      border: 1px solid var(--border);
      color: var(--muted);
      padding: 5px 11px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 500;
      font-variant-numeric: tabular-nums;
      cursor: pointer;
      transition: all 0.14s ease;
    }
    .filter-pill:hover { color: var(--text); border-color: var(--border-strong); }
    .filter-pill.active {
      background: var(--accent-soft);
      border-color: var(--accent-border);
      color: #fed7aa;
      font-weight: 600;
    }

    /* Directory Grid */
    .directory-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(245px, 1fr)); gap: 10px; }
    .dir-card {
      text-align: left;
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px 15px;
      cursor: pointer;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 8px;
      transition: all 0.15s ease;
      color: var(--text);
    }
    .dir-card:hover { background: var(--surface-hover); border-color: var(--accent-border); transform: translateY(-1px); }
    .dir-card-kicker { font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--accent); font-weight: 600; }
    .dir-card-title { font-size: 14.5px; font-weight: 600; line-height: 1.35; }
    .dir-card-meta { font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }

    /* Visual Skill Tree */
    .tree-section { margin-bottom: 24px; }
    .tree-cat-title {
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.09em;
      color: var(--accent);
      margin: 0 0 10px;
    }
    .tree-topic-row {
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
      margin-bottom: 10px;
    }
    .tree-topic-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; font-size: 14px; font-weight: 600; }
    .tree-chain { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
    .tree-node {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 8px 12px;
      cursor: pointer;
      color: var(--text);
      text-align: left;
      min-width: 165px;
      max-width: 240px;
      transition: all 0.14s ease;
    }
    .tree-node:hover { border-color: var(--accent-border); background: var(--surface-hover); transform: translateY(-1px); }
    .tree-node-slug { font-size: 10.5px; font-weight: 700; color: var(--accent); text-transform: uppercase; letter-spacing: 0.06em; }
    .tree-node-name { font-size: 12.5px; font-weight: 600; margin: 2px 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .tree-node-meta { font-size: 11px; color: var(--dim); font-variant-numeric: tabular-nums; }
    .tree-arrow { color: var(--dim); font-size: 14px; user-select: none; }

    /* Roadmap Builder */
    .roadmap-controls {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 10px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
      margin-bottom: 16px;
    }
    .week-card {
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px 16px;
      margin-bottom: 12px;
    }
    .week-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 10px;
      gap: 10px;
      flex-wrap: wrap;
    }
    .week-badge {
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      color: var(--accent);
      background: var(--accent-soft);
      border: 1px solid var(--accent-border);
      padding: 2px 9px;
      border-radius: 999px;
    }

    /* Guides Markdown Reader */
    .doc-prose {
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px 22px;
      font-size: 14px;
      color: var(--muted);
      line-height: 1.65;
    }
    .doc-prose h1, .doc-prose h2, .doc-prose h3 { color: var(--text); margin-top: 18px; margin-bottom: 8px; }
    .doc-prose h1:first-child, .doc-prose h2:first-child { margin-top: 0; }
    .doc-prose code { background: var(--bg); padding: 2px 6px; border-radius: 5px; color: #fed7aa; font-size: 12.5px; }
    .doc-prose pre { background: var(--bg); border: 1px solid var(--border); padding: 12px; border-radius: 10px; overflow-x: auto; color: var(--text); }
    .doc-prose a { color: var(--accent); text-decoration: underline; }
    .doc-prose ul, .doc-prose ol { padding-left: 20px; }
    .doc-prose table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 13px; }
    .doc-prose th, .doc-prose td { border: 1px solid var(--border); padding: 8px 10px; text-align: left; }
    .doc-prose th { background: var(--bg); color: var(--text); font-weight: 600; }

    /* Resource Rows */
    .resource-list { display: flex; flex-direction: column; gap: 7px; }
    .resource-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 11px 14px;
      border-radius: 11px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      transition: all 0.14s ease;
    }
    .resource-item:hover { background: var(--surface-hover); border-color: var(--accent-border); }
    .resource-item.is-done { opacity: 0.72; }
    .resource-left { display: flex; align-items: flex-start; gap: 10px; min-width: 0; flex: 1; }
    .icon-btn {
      background: rgba(255, 255, 255, 0.03);
      border: 1px solid var(--border);
      color: var(--dim);
      width: 28px;
      height: 28px;
      border-radius: 8px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      flex-shrink: 0;
      font-size: 13px;
    }
    .icon-btn:hover { color: var(--text); border-color: var(--border-strong); }
    .icon-btn.done-active { background: var(--green-soft); border-color: rgba(52, 211, 153, 0.4); color: var(--green); }
    .icon-btn.save-active { background: var(--accent-soft); border-color: var(--accent-border); color: var(--accent); }
    .resource-link { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 3px; }
    .resource-title { font-size: 14px; font-weight: 500; color: var(--text); word-break: break-word; }
    .resource-item.is-done .resource-title { text-decoration: line-through; text-decoration-color: rgba(255,255,255,0.28); }
    .resource-sub { font-size: 12px; color: var(--dim); display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
    .resource-meta { display: flex; gap: 6px; flex-shrink: 0; align-items: center; flex-wrap: wrap; }
    .badge {
      font-size: 11px;
      font-weight: 500;
      padding: 2px 8px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: rgba(255, 255, 255, 0.04);
      color: var(--muted);
      white-space: nowrap;
    }
    .badge.lvl-1 { color: #6ee7b7; border-color: rgba(52, 211, 153, 0.28); background: rgba(16, 185, 129, 0.1); }
    .badge.lvl-2 { color: #7dd3fc; border-color: rgba(56, 189, 248, 0.28); background: rgba(14, 165, 233, 0.1); }
    .badge.lvl-3 { color: #fcd34d; border-color: rgba(251, 191, 36, 0.28); background: rgba(245, 158, 11, 0.1); }
    .badge.lvl-4 { color: #f9a8d4; border-color: rgba(244, 114, 182, 0.28); background: rgba(236, 72, 153, 0.1); }
    .badge.type-tag { color: #cbd5e1; background: rgba(148, 163, 184, 0.1); }
    .badge.pending-tag { color: var(--amber); border-color: rgba(251, 191, 36, 0.35); background: var(--amber-soft); }

    .load-more {
      margin-top: 14px;
      width: 100%;
      padding: 10px 14px;
      border-radius: 10px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--text);
      cursor: pointer;
      font-size: 13px;
      font-weight: 600;
    }
    .load-more:hover { background: var(--surface-hover); border-color: var(--accent-border); }
    .empty-state {
      padding: 28px 16px;
      text-align: center;
      color: var(--muted);
      font-size: 14px;
      border: 1px dashed var(--border);
      border-radius: 12px;
    }

    /* Modals & Command Palette */
    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(3, 5, 9, 0.78);
      backdrop-filter: blur(6px);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 18px;
      z-index: 100;
    }
    .modal-backdrop.open { display: flex; }
    .modal {
      width: 100%;
      max-width: 600px;
      max-height: 92vh;
      overflow-y: auto;
      background: var(--surface);
      border: 1px solid var(--border-strong);
      border-radius: 18px;
      padding: 22px;
      box-shadow: 0 30px 70px rgba(0, 0, 0, 0.65);
    }
    .palette-modal {
      max-width: 560px;
      padding: 14px;
      align-self: flex-start;
      margin-top: 8vh;
    }
    .palette-list {
      margin-top: 10px;
      max-height: 360px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .palette-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      width: 100%;
      text-align: left;
      background: transparent;
      border: 1px solid transparent;
      color: var(--text);
      padding: 9px 12px;
      border-radius: 10px;
      cursor: pointer;
      font-size: 13.5px;
    }
    .palette-item:hover, .palette-item.selected {
      background: var(--accent-soft);
      border-color: var(--accent-border);
      color: #fed7aa;
    }
    .modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
    .modal-head h3 { margin: 0; font-size: 18px; }
    .mode-switch {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
      background: var(--bg);
      padding: 4px;
      border-radius: 11px;
      border: 1px solid var(--border);
      margin-bottom: 14px;
    }
    .mode-tab {
      background: transparent;
      border: none;
      color: var(--muted);
      padding: 8px;
      border-radius: 8px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }
    .mode-tab.active { background: var(--accent-soft); color: #fed7aa; }
    .form-grid { display: flex; flex-direction: column; gap: 12px; }
    .form-row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    @media (max-width: 520px) { .form-row-2 { grid-template-columns: 1fr; } }
    .field label { display: block; font-size: 12px; font-weight: 600; color: var(--muted); margin-bottom: 5px; }
    .field input, .field select {
      width: 100%;
      background: var(--bg);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 10px;
      padding: 9px 11px;
      font-size: 13.5px;
      outline: none;
    }
    .field input:focus, .field select:focus { border-color: var(--accent-border); }
    .hp-field { position: absolute; left: -9999px; opacity: 0; height: 0; width: 0; }
    .verify-box {
      border: 1px solid var(--border);
      background: var(--bg);
      border-radius: 12px;
      padding: 12px 14px;
      font-size: 13px;
      display: none;
    }
    .verify-box.visible { display: block; }
    .verify-score {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-weight: 700;
      margin-bottom: 8px;
      padding-bottom: 8px;
      border-bottom: 1px solid var(--border);
    }
    .check-line { display: flex; gap: 8px; align-items: flex-start; margin: 6px 0; font-size: 12.5px; }
    .check-pass { color: var(--green); font-weight: 700; }
    .check-fail { color: var(--red); font-weight: 700; }
    .modal-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 14px; flex-wrap: wrap; }
  </style>
</head>
<body>
  <div class="container">
    <header class="hero">
      <div class="hero-media">
        <img src="/assets/library-2.png" alt="aiskills banner" />
      </div>
      <div class="hero-bar">
        <div class="hero-desc">
          <strong>aiskills</strong> — A free learning roadmap for AI. Browse tutorials, courses, research papers, and GitHub projects by skill and difficulty.
        </div>
        <div class="stats" id="global-stats"></div>
      </div>
    </header>

    <main class="layout">
      <aside class="panel sidebar">
        <div class="sidebar-header">
          <span class="sidebar-title">Topics</span>
          <button type="button" class="sidebar-reset" id="btn-all-topics">All topics</button>
        </div>
        <div class="topic-list" id="topic-list"></div>
      </aside>

      <section class="panel" id="main-panel">
        <div class="skill-tabs" id="skill-tabs"></div>

        <div class="header-row">
          <h2 class="view-title" id="view-title">Loading…</h2>
          <div class="header-right" id="header-right">
            <span class="progress-chip" id="skill-progress" style="display:none;"></span>
            <span class="view-subtitle" id="result-count"></span>
          </div>
        </div>

        <div class="controls" id="controls-bar">
          <div class="search-wrap">
            <input class="search-input" id="search-input" type="search" placeholder="Search titles, authors, or domains..." />
            <span class="kbd-hint">/</span>
          </div>
          <button type="button" class="mini-btn" id="btn-surprise" title="Pick a random resource">Surprise me</button>
        </div>

        <div class="filter-row" id="level-pills"></div>
        <div class="filter-row" id="type-pills"></div>
        <div id="content-area"></div>
        <button type="button" class="load-more" id="load-more" style="display:none;">Show more</button>
      </section>
    </main>
  </div>

  <!-- Command Palette (Cmd+K / Ctrl+K) -->
  <div class="modal-backdrop" id="palette-modal" role="dialog" aria-modal="true" aria-label="Command palette">
    <div class="modal palette-modal">
      <input class="search-input" id="palette-input" type="search" placeholder="Jump to any topic, skill, view, or search catalog..." />
      <div class="palette-list" id="palette-list"></div>
    </div>
  </div>

  <!-- Submit Skill / Resource Modal -->
  <div class="modal-backdrop" id="submit-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
    <div class="modal">
      <div class="modal-head">
        <h3 id="modal-title">Add Verified Skill or Resource</h3>
        <button type="button" class="icon-btn" id="btn-close-modal" aria-label="Close">✕</button>
      </div>
      <div class="mode-switch">
        <button type="button" class="mode-tab active" data-submode="skill">New Skill</button>
        <button type="button" class="mode-tab" data-submode="resource">Add to Existing Skill</button>
      </div>

      <form class="form-grid" id="submit-form">
        <input class="hp-field" type="text" name="website_hp" tabindex="-1" autocomplete="off" />

        <div class="form-row-2">
          <div class="field">
            <label for="sub-topic">Topic</label>
            <select id="sub-topic" required></select>
          </div>
          <div class="field" id="wrap-existing-skill" style="display:none;">
            <label for="sub-skill-slug">Target Skill</label>
            <select id="sub-skill-slug"></select>
          </div>
          <div class="field" id="wrap-new-skill">
            <label for="sub-skill-name">New Skill Name</label>
            <input id="sub-skill-name" type="text" placeholder="e.g. Browser Use & Web Agents" maxlength="80" />
          </div>
        </div>

        <div class="field">
          <label for="sub-url">Canonical Source URL (GitHub repo, arXiv, Docs, YouTube, PyPI, etc.)</label>
          <input id="sub-url" type="url" placeholder="https://github.com/owner/repo" required />
        </div>

        <div class="field">
          <label for="sub-title">Resource Title (auto-filled after verification if blank)</label>
          <input id="sub-title" type="text" placeholder="Title of the repo, paper, docs, or course" maxlength="180" />
        </div>

        <div class="form-row-2">
          <div class="field">
            <label for="sub-type">Resource Type</label>
            <select id="sub-type">
              <option value="Repo">Repo</option>
              <option value="Docs">Docs</option>
              <option value="Course">Course</option>
              <option value="Paper">Paper</option>
              <option value="Article">Article</option>
              <option value="Tool">Tool</option>
              <option value="Video">Video</option>
              <option value="X">X</option>
            </select>
          </div>
          <div class="field">
            <label for="sub-level">Difficulty Level</label>
            <select id="sub-level">
              <option value="1">1 · Beginner</option>
              <option value="2">2 · Intermediate</option>
              <option value="3">3 · Advanced</option>
              <option value="4">4 · Expert</option>
              <option value="">Unrated</option>
            </select>
          </div>
        </div>

        <div class="form-row-2">
          <div class="field">
            <label for="sub-author">Author / Organization (optional)</label>
            <input id="sub-author" type="text" placeholder="Auto-detected when available" maxlength="80" />
          </div>
          <div class="field">
            <label for="sub-contributor">Your GitHub Handle (optional, verified)</label>
            <input id="sub-contributor" type="text" placeholder="@octocat" maxlength="40" />
          </div>
        </div>

        <div class="verify-box" id="verify-box">
          <div class="verify-score">
            <span id="verify-status-text">Verification Report</span>
            <span id="verify-score-badge"></span>
          </div>
          <div id="verify-checks"></div>
        </div>

        <div class="modal-actions">
          <button type="button" class="mini-btn" id="btn-verify-source">Verify Source Live</button>
          <button type="submit" class="cta-btn" id="btn-submit-form">Validate & Add</button>
        </div>
      </form>
    </div>
  </div>

  <script>
    const LEVEL_LABELS = { 1: 'Beginner', 2: 'Intermediate', 3: 'Advanced', 4: 'Expert' };
    const STORAGE_SAVED = 'aiskills_saved_v1';
    const STORAGE_DONE = 'aiskills_done_v1';
    const STORAGE_DONE_META = 'aiskills_done_meta_v1';
    const STORAGE_NOTES = 'aiskills_notes_v1';
    const STORAGE_THEME = 'aiskills_theme_v1';
    const STATIC_MODE = Boolean(window.__STATIC_MODE__);

    let catalog = null;
    let viewMode = 'skill'; // 'topics' | 'skills' | 'tree' | 'roadmap' | 'guides' | 'community' | 'global' | 'saved' | 'skill'
    let activeTopic = null;
    let activeSkill = null;
    let activeLevel = 'all';
    let activeType = 'all';
    let allResources = [];
    let filteredResources = [];
    let globalItems = [];
    let globalTotal = 0;
    let staticSearchIndex = null;
    let staticSearchMatches = [];
    let visibleLimit = 60;
    let searchTimer = null;
    let submitMode = 'skill';
    let communityTab = 'feed';
    let triageState = { topic: '', slug: '', items: [], index: 0, totalUnrated: 0 };

    let savedMap = loadJsonStore(STORAGE_SAVED);
    let doneMap = loadJsonStore(STORAGE_DONE);
    let doneMetaMap = loadJsonStore(STORAGE_DONE_META);
    let notesMap = loadJsonStore(STORAGE_NOTES);

    function applyTheme(theme) {
      document.documentElement.setAttribute('data-theme', theme);
      try { localStorage.setItem(STORAGE_THEME, theme); } catch (_) {}
      const btn = document.getElementById('stat-theme');
      if (btn) btn.querySelector('span').textContent = theme === 'light' ? '☾ Dark' : '☀ Light';
    }
    applyTheme((() => { try { return localStorage.getItem(STORAGE_THEME) || 'dark'; } catch (_) { return 'dark'; } })());

    function loadJsonStore(key) {
      try { return JSON.parse(localStorage.getItem(key) || '{}'); } catch (_) { return {}; }
    }
    function saveJsonStore(key, obj) {
      try { localStorage.setItem(key, JSON.stringify(obj)); } catch (_) {}
    }
    function getTopicDoneCount(topicId) {
      let c = 0;
      for (const [url, isDone] of Object.entries(doneMap)) {
        if (isDone && doneMetaMap[url] && doneMetaMap[url].topic === topicId) c++;
      }
      return c;
    }
    function getSkillDoneCount(topicId, slug) {
      let c = 0;
      for (const [url, isDone] of Object.entries(doneMap)) {
        if (isDone && doneMetaMap[url] && doneMetaMap[url].topic === topicId && doneMetaMap[url].slug === slug) c++;
      }
      return c;
    }

    async function fetchJson(path, staticFallback) {
      const target = STATIC_MODE && staticFallback ? staticFallback : path;
      const res = await fetch(target);
      return res.json();
    }

    async function init() {
      catalog = await fetchJson('/api/catalog', 'api/catalog.json');
      populateSubmitTopics();
      renderGlobalStats();
      renderTopicsSidebar();
      await routeFromHash();
      window.addEventListener('hashchange', routeFromHash);
    }

    async function routeFromHash() {
      const h = (location.hash || '').replace(/^#/, '');
      if (h === 'topics') return showAllTopics(false);
      if (h === 'skills') return showAllSkills(false);
      if (h === 'tree') return showSkillTree(false);
      if (h === 'roadmap' || h.startsWith('roadmap?')) {
        const qs = new URLSearchParams(h.split('?')[1] || '');
        return showRoadmapBuilder(false, qs.get('track'), qs.get('level'), qs.get('pace'));
      }
      if (h === 'guides') return showGuidesView(false);
      if (h === 'community') return showCommunityView(false);
      if (h === 'search') return showGlobalResources(false);
      if (h === 'saved') return showSavedView(false);
      if (h.includes('/')) {
        const [tid, slug] = h.split('/');
        const topic = catalog.topics.find(t => t.id === tid);
        if (topic) return selectTopic(tid, slug, false);
      }
      const exactTopic = catalog.topics.find(t => t.id === h);
      if (exactTopic) return selectTopic(exactTopic.id, null, false);
      if (catalog.topics.length > 0) {
        await selectTopic(catalog.topics[0].id, null, false);
      }
    }

    function setHash(val) {
      if (location.hash !== '#' + val) history.replaceState(null, '', '#' + val);
    }

    function renderGlobalStats() {
      const savedCount = Object.keys(savedMap).length;
      const curTheme = document.documentElement.getAttribute('data-theme') || 'dark';
      const statsEl = document.getElementById('global-stats');
      statsEl.innerHTML = `
        <button type="button" class="stat-btn" id="stat-topics"><span class="stat-dot"></span><span>${catalog.topics.length} topics</span></button>
        <button type="button" class="stat-btn" id="stat-skills"><span class="stat-dot"></span><span>${catalog.skill_count} skills</span></button>
        <button type="button" class="stat-btn" id="stat-resources"><span class="stat-dot"></span><span>${catalog.resource_count.toLocaleString()} resources</span></button>
        <button type="button" class="stat-btn" id="stat-tree"><span class="stat-dot"></span><span>Skill Tree</span></button>
        <button type="button" class="stat-btn" id="stat-roadmap"><span class="stat-dot"></span><span>Roadmap</span></button>
        <button type="button" class="stat-btn" id="stat-guides"><span class="stat-dot"></span><span>Guides</span></button>
        ${STATIC_MODE ? '' : '<button type="button" class="stat-btn" id="stat-community"><span class="stat-dot"></span><span>Community</span></button>'}
        <button type="button" class="stat-btn" id="stat-saved"><span class="stat-dot"></span><span>Saved (${savedCount})</span></button>
        <button type="button" class="stat-btn" id="stat-palette" title="Command Palette (⌘K / Ctrl+K)"><span>⌘K</span></button>
        <button type="button" class="stat-btn" id="stat-theme" title="Toggle Light / Dark theme"><span>${curTheme === 'light' ? '☾ Dark' : '☀ Light'}</span></button>
        ${STATIC_MODE ? '' : '<button type="button" class="cta-btn" id="btn-open-submit">+ Add Skill</button>'}
      `;
      document.getElementById('stat-topics').onclick = () => showAllTopics(true);
      document.getElementById('stat-skills').onclick = () => showAllSkills(true);
      document.getElementById('stat-resources').onclick = () => showGlobalResources(true);
      document.getElementById('stat-tree').onclick = () => showSkillTree(true);
      document.getElementById('stat-roadmap').onclick = () => showRoadmapBuilder(true);
      document.getElementById('stat-guides').onclick = () => showGuidesView(true);
      if (!STATIC_MODE) {
        document.getElementById('stat-community').onclick = () => showCommunityView(true);
        document.getElementById('btn-open-submit').onclick = openSubmitModal;
      }
      document.getElementById('stat-saved').onclick = () => showSavedView(true);
      document.getElementById('stat-palette').onclick = openPalette;
      document.getElementById('stat-theme').onclick = () => {
        const next = (document.documentElement.getAttribute('data-theme') || 'dark') === 'dark' ? 'light' : 'dark';
        applyTheme(next);
      };
      updateStatButtons();
    }

    function updateStatButtons() {
      const map = {
        topics: document.getElementById('stat-topics'),
        skills: document.getElementById('stat-skills'),
        global: document.getElementById('stat-resources'),
        tree: document.getElementById('stat-tree'),
        roadmap: document.getElementById('stat-roadmap'),
        guides: document.getElementById('stat-guides'),
        community: document.getElementById('stat-community'),
        saved: document.getElementById('stat-saved'),
      };
      Object.entries(map).forEach(([mode, el]) => {
        if (el) el.classList.toggle('active', viewMode === mode);
      });
    }

    function renderTopicsSidebar() {
      const list = document.getElementById('topic-list');
      list.innerHTML = '';
      for (const topic of catalog.topics) {
        const doneN = getTopicDoneCount(topic.id);
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'topic-btn' + (viewMode === 'skill' && activeTopic === topic.id ? ' active' : '');
        const badgeText = doneN > 0 ? `${doneN}✓ · ${topic.skills.length}` : `${topic.skills.length}`;
        btn.innerHTML = `<span>${escapeHtml(topic.title)}</span><span class="topic-count">${badgeText}</span>`;
        btn.onclick = () => selectTopic(topic.id);
        list.appendChild(btn);
      }
    }

    function resetChrome(showSearch, showSurprise) {
      document.getElementById('skill-tabs').innerHTML = '';
      document.getElementById('level-pills').innerHTML = '';
      document.getElementById('type-pills').innerHTML = '';
      document.getElementById('load-more').style.display = 'none';
      document.getElementById('controls-bar').style.display = showSearch ? 'flex' : 'none';
      document.getElementById('btn-surprise').style.display = showSurprise ? '' : 'none';
      document.getElementById('skill-progress').style.display = 'none';
      const oldExport = document.getElementById('saved-actions-bar');
      if (oldExport) oldExport.remove();
    }

    function showAllTopics(pushHash = true) {
      viewMode = 'topics';
      activeTopic = null;
      activeSkill = null;
      if (pushHash) setHash('topics');
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(true, false);
      document.getElementById('view-title').textContent = 'All Topics';
      document.getElementById('search-input').placeholder = 'Filter topics...';
      document.getElementById('search-input').value = '';
      renderTopicsDirectory();
    }

    function renderTopicsDirectory() {
      const q = document.getElementById('search-input').value.trim().toLowerCase();
      const items = catalog.topics.filter(t => !q || t.title.toLowerCase().includes(q) || t.id.toLowerCase().includes(q));
      document.getElementById('result-count').textContent = `${items.length} of ${catalog.topics.length} topics`;
      const area = document.getElementById('content-area');
      if (items.length === 0) { area.innerHTML = '<div class="empty-state">No topics match your filter.</div>'; return; }
      const grid = document.createElement('div');
      grid.className = 'directory-grid';
      for (const t of items) {
        const card = document.createElement('button');
        card.type = 'button';
        card.className = 'dir-card';
        card.innerHTML = `
          <div class="dir-card-kicker">${escapeHtml(t.id)}</div>
          <div class="dir-card-title">${escapeHtml(t.title)}</div>
          <div class="dir-card-meta">${t.skills.length} skills · ${t.resource_count.toLocaleString()} resources</div>
        `;
        card.onclick = () => selectTopic(t.id);
        grid.appendChild(card);
      }
      area.innerHTML = '';
      area.appendChild(grid);
    }

    function showAllSkills(pushHash = true) {
      viewMode = 'skills';
      activeTopic = null;
      activeSkill = null;
      if (pushHash) setHash('skills');
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(true, false);
      document.getElementById('view-title').textContent = 'All Skills';
      document.getElementById('search-input').placeholder = `Search any of the ${catalog.skill_count} skills...`;
      document.getElementById('search-input').value = '';
      renderSkillsDirectory();
    }

    function renderSkillsDirectory() {
      const q = document.getElementById('search-input').value.trim().toLowerCase();
      const flat = [];
      for (const t of catalog.topics) {
        for (const s of t.skills) {
          if (!q || s.name.toLowerCase().includes(q) || s.slug.toLowerCase().includes(q) || t.title.toLowerCase().includes(q)) {
            flat.push({ topicId: t.id, topicTitle: t.title, ...s });
          }
        }
      }
      document.getElementById('result-count').textContent = `${flat.length} of ${catalog.skill_count} skills`;
      const area = document.getElementById('content-area');
      if (flat.length === 0) { area.innerHTML = '<div class="empty-state">No skills match your filter.</div>'; return; }
      const grid = document.createElement('div');
      grid.className = 'directory-grid';
      for (const s of flat) {
        const card = document.createElement('button');
        card.type = 'button';
        card.className = 'dir-card';
        card.innerHTML = `
          <div class="dir-card-kicker">${escapeHtml(s.topicTitle)}</div>
          <div class="dir-card-title">${escapeHtml(s.name)}</div>
          <div class="dir-card-meta">${escapeHtml(s.slug.toUpperCase())} · ${s.count.toLocaleString()} resources</div>
        `;
        card.onclick = () => selectTopic(s.topicId, s.slug);
        grid.appendChild(card);
      }
      area.innerHTML = '';
      area.appendChild(grid);
    }

    function showSkillTree(pushHash = true) {
      viewMode = 'tree';
      activeTopic = null;
      activeSkill = null;
      if (pushHash) setHash('tree');
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(false, false);
      document.getElementById('view-title').textContent = 'Visual Skill Tree';
      document.getElementById('result-count').textContent = `${catalog.topics.length} tracks · ${catalog.skill_count} skill nodes`;

      const area = document.getElementById('content-area');
      area.innerHTML = '';
      const topicById = Object.fromEntries(catalog.topics.map(t => [t.id, t]));
      for (const group of catalog.categories) {
        const sec = document.createElement('div');
        sec.className = 'tree-section';
        sec.innerHTML = `<h3 class="tree-cat-title">${escapeHtml(group.name)}</h3>`;
        for (const tid of group.topics) {
          const t = topicById[tid];
          if (!t) continue;
          const row = document.createElement('div');
          row.className = 'tree-topic-row';
          row.innerHTML = `<div class="tree-topic-head"><span>${escapeHtml(t.title)}</span><span class="view-subtitle">${t.resource_count.toLocaleString()} resources</span></div>`;
          const chain = document.createElement('div');
          chain.className = 'tree-chain';
          t.skills.forEach((s, idx) => {
            if (idx > 0) {
              const arr = document.createElement('span');
              arr.className = 'tree-arrow';
              arr.textContent = '→';
              chain.appendChild(arr);
            }
            const doneN = getSkillDoneCount(t.id, s.slug);
            const pct = s.count > 0 ? Math.min(100, Math.round((doneN / s.count) * 100)) : 0;
            const node = document.createElement('button');
            node.type = 'button';
            node.className = 'tree-node';
            node.innerHTML = `
              <div class="tree-node-slug">${escapeHtml(s.slug)}</div>
              <div class="tree-node-name" title="${escapeHtml(s.name)}">${escapeHtml(s.name)}</div>
              <div class="tree-node-meta">${doneN > 0 ? `${doneN} / ` : ''}${s.count.toLocaleString()} resources</div>
              ${doneN > 0 ? `<div class="mini-progress"><div class="mini-progress-fill" style="width:${pct}%"></div></div>` : ''}
            `;
            node.onclick = () => selectTopic(t.id, s.slug);
            chain.appendChild(node);
          });
          row.appendChild(chain);
          sec.appendChild(row);
        }
        area.appendChild(sec);
      }
    }

    /* Personal Learning Roadmap Builder */
    function showRoadmapBuilder(pushHash = true, initTrack = null, initLevel = null, initPace = null) {
      viewMode = 'roadmap';
      activeTopic = null;
      activeSkill = null;
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(false, false);
      document.getElementById('view-title').textContent = 'Custom Learning Roadmap';
      document.getElementById('result-count').textContent = 'Shareable week-by-week plan';

      const area = document.getElementById('content-area');
      area.innerHTML = `
        <div class="roadmap-controls">
          <div class="field">
            <label for="rm-goal">Focus Track</label>
            <select id="rm-goal">
              <option value="agents">AI Agents & Automation</option>
              <option value="vibecoding">Vibe Coding & Web Apps</option>
              <option value="foundations">AI Foundations & Prompting</option>
              <option value="localai">Local & Edge AI</option>
              <option value="ml">ML & Research</option>
              <option value="filmmaking">AI Filmmaking & Creative</option>
            </select>
          </div>
          <div class="field">
            <label for="rm-level">Starting Level</label>
            <select id="rm-level">
              <option value="1">1 · Beginner</option>
              <option value="2">2 · Intermediate</option>
              <option value="3">3 · Advanced</option>
            </select>
          </div>
          <div class="field">
            <label for="rm-pace">Weekly Pace</label>
            <select id="rm-pace">
              <option value="3">Light (3 resources/week)</option>
              <option value="5" selected>Steady (5 resources/week)</option>
              <option value="8">Intensive (8 resources/week)</option>
            </select>
          </div>
        </div>
        <div class="filter-row" style="margin-bottom:14px;">
          <button type="button" class="mini-btn" id="btn-rm-share">Copy Share Link</button>
          <button type="button" class="mini-btn" id="btn-rm-export">Export Roadmap (.md)</button>
        </div>
        <div id="roadmap-output"></div>
      `;
      if (initTrack && [...document.getElementById('rm-goal').options].some(o => o.value === initTrack)) {
        document.getElementById('rm-goal').value = initTrack;
      }
      if (initLevel && [...document.getElementById('rm-level').options].some(o => o.value === initLevel)) {
        document.getElementById('rm-level').value = initLevel;
      }
      if (initPace && [...document.getElementById('rm-pace').options].some(o => o.value === initPace)) {
        document.getElementById('rm-pace').value = initPace;
      }
      ['rm-goal', 'rm-level', 'rm-pace'].forEach(id => {
        document.getElementById(id).onchange = () => generateRoadmap(true);
      });
      document.getElementById('btn-rm-share').onclick = () => {
        const btn = document.getElementById('btn-rm-share');
        if (navigator.clipboard) navigator.clipboard.writeText(location.href).catch(() => {});
        btn.textContent = 'Link Copied ✓';
        setTimeout(() => { btn.textContent = 'Copy Share Link'; }, 1500);
      };
      generateRoadmap(pushHash);
    }

    async function generateRoadmap(syncHash = true) {
      const tid = document.getElementById('rm-goal').value;
      const lvl = Number(document.getElementById('rm-level').value);
      const pace = Number(document.getElementById('rm-pace').value);
      if (syncHash) setHash(`roadmap?track=${encodeURIComponent(tid)}&level=${lvl}&pace=${pace}`);
      const topic = catalog.topics.find(t => t.id === tid);
      const out = document.getElementById('roadmap-output');
      if (!topic) return;
      out.innerHTML = '<div class="empty-state">Building personalized roadmap…</div>';

      const skillPayloads = await Promise.all(
        topic.skills.map(s => fetchJson(`/api/skill/${tid}/${s.slug}`, `api/skill/${tid}/${s.slug}.json`).then(d => ({ slug: s.slug, ...d })))
      );

      out.innerHTML = '';
      const mdLines = [`# aiskills Roadmap: ${topic.title} (${LEVEL_LABELS[lvl] || 'All'}, ${pace}/week)`, ''];
      skillPayloads.forEach((sk, idx) => {
        const preferred = (sk.resources || []).filter(r => r.level === lvl || (lvl === 1 && !r.level));
        const picks = (preferred.length >= pace ? preferred : sk.resources || []).slice(0, pace);
        mdLines.push(`## Week ${idx + 1}: ${sk.skill} (${sk.slug.toUpperCase()})`);
        picks.forEach(p => mdLines.push(`- [${p.title}](${p.url}) · ${p.type}`));
        mdLines.push('');

        const card = document.createElement('div');
        card.className = 'week-card';
        card.innerHTML = `
          <div class="week-head">
            <div>
              <span class="week-badge">Week ${idx + 1} · ${escapeHtml(sk.slug.toUpperCase())}</span>
              <strong style="margin-left:8px;">${escapeHtml(sk.skill)}</strong>
            </div>
            <button type="button" class="mini-btn" data-jump="${escapeHtml(sk.slug)}">Open full skill →</button>
          </div>
          <div class="resource-list"></div>
        `;
        card.querySelector('[data-jump]').onclick = () => selectTopic(tid, sk.slug);
        const list = card.querySelector('.resource-list');
        for (const item of picks) {
          const a = document.createElement('a');
          a.className = 'resource-item';
          a.href = item.url;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          let host = '';
          try { host = new URL(item.url).hostname.replace(/^www\./, ''); } catch (_) {}
          a.innerHTML = `
            <div class="resource-link">
              <span class="resource-title">${escapeHtml(item.title)}</span>
              <div class="resource-sub"><span>${escapeHtml(host)} ↗</span></div>
            </div>
            <div class="resource-meta">
              <span class="badge type-tag">${escapeHtml(item.type)}</span>
              <span class="badge ${item.level ? 'lvl-' + item.level : ''}">${escapeHtml(item.level ? LEVEL_LABELS[item.level] : 'Unrated')}</span>
            </div>
          `;
          list.appendChild(a);
        }
        out.appendChild(card);
      });
      const expBtn = document.getElementById('btn-rm-export');
      if (expBtn) expBtn.onclick = () => downloadBlob(mdLines.join('\n'), `aiskills-roadmap-${tid}.md`, 'text/markdown');
    }

    /* Guides & Docs Reader */
    async function showGuidesView(pushHash = true, docKey = 'readme') {
      viewMode = 'guides';
      activeTopic = null;
      activeSkill = null;
      if (pushHash) setHash('guides');
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(false, false);
      document.getElementById('view-title').textContent = 'Guides & Documentation';
      document.getElementById('result-count').textContent = 'Repository docs rendered cleanly';

      const tabs = document.getElementById('skill-tabs');
      const docs = [
        ['readme', 'Overview (README)'],
        ['contributing', 'Contribution Guide'],
        ['articles', 'Community Guides'],
        ['template', 'Article Template'],
      ];
      tabs.innerHTML = '';
      for (const [k, label] of docs) {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'skill-tab' + (k === docKey ? ' active' : '');
        b.textContent = label;
        b.onclick = () => showGuidesView(false, k);
        tabs.appendChild(b);
      }

      const area = document.getElementById('content-area');
      area.innerHTML = '<div class="empty-state">Loading guide…</div>';
      const data = await fetchJson(`/api/guide?doc=${encodeURIComponent(docKey)}`, `api/guide_${docKey}.json`);
      area.innerHTML = `<div class="doc-prose">${renderMarkdown(data.markdown || '')}</div>`;
      area.querySelectorAll('[data-guide-doc]').forEach(el => {
        el.onclick = (e) => { e.preventDefault(); showGuidesView(false, el.dataset.guideDoc); };
      });
    }

    function renderMarkdown(md) {
      const lines = md.replace(/\r/g, '').split('\n');
      let out = [];
      let inCode = false;
      let inList = false;
      let tableRows = [];

      const flushList = () => { if (inList) { out.push('</ul>'); inList = false; } };
      const flushTable = () => {
        if (!tableRows.length) return;
        const rows = tableRows.filter(r => !/^\|[\s:|\-]+$/.test(r));
        if (rows.length) {
          out.push('<table>');
          rows.forEach((r, idx) => {
            const cells = r.replace(/^\||\|$/g, '').split('|').map(c => c.trim());
            const tag = idx === 0 ? 'th' : 'td';
            out.push('<tr>' + cells.map(c => `<${tag}>${inlineMd(c)}</${tag}>`).join('') + '</tr>');
          });
          out.push('</table>');
        }
        tableRows = [];
      };

      for (const rawLine of lines) {
        if (rawLine.startsWith('```')) {
          flushList();
          flushTable();
          out.push(inCode ? '</code></pre>' : '<pre><code>');
          inCode = !inCode;
          continue;
        }
        if (inCode) { out.push(escapeHtml(rawLine)); continue; }
        const trimmed = rawLine.trim();
        if (!trimmed) {
          flushList();
          flushTable();
          continue;
        }
        if (trimmed.startsWith('|') && trimmed.endsWith('|')) {
          flushList();
          tableRows.push(trimmed);
          continue;
        }
        flushTable();
        if (/^#{1,3}\s/.test(trimmed)) {
          flushList();
          const lvl = trimmed.match(/^#+/)[0].length;
          const headingText = trimmed.slice(lvl + 1);
          const slug = headingText.toLowerCase().replace(/[^\w -]/g, '').replace(/\s+/g, '-');
          out.push(`<h${lvl} id="doc-${slug}">${inlineMd(headingText)}</h${lvl}>`);
        } else if (/^[-*]\s/.test(trimmed) || /^\d+\.\s/.test(trimmed)) {
          if (!inList) { out.push('<ul>'); inList = true; }
          out.push(`<li>${inlineMd(trimmed.replace(/^(?:[-*]|\d+\.)\s+/, ''))}</li>`);
        } else if (!trimmed.startsWith('<a name=') && !trimmed.startsWith('![')) {
          flushList();
          out.push(`<p>${inlineMd(trimmed)}</p>`);
        }
      }
      flushList();
      flushTable();
      if (inCode) out.push('</code></pre>');
      return out.join('\n');
    }

    function inlineMd(text) {
      let s = escapeHtml(text);
      s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
      s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
      s = s.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, label, href) => {
        if (/^https?:\/\//.test(href)) {
          return `<a href="${href}" target="_blank" rel="noopener noreferrer">${label}</a>`;
        }
        const skillMatch = href.match(/browse\/([a-z0-9-]+)\/([a-z0-9-]+)\.md/i);
        if (skillMatch) return `<a href="#${skillMatch[1]}/${skillMatch[2]}">${label}</a>`;
        const topicMatch = href.match(/browse\/([a-z0-9-]+)\/?$/i);
        if (topicMatch) return `<a href="#${topicMatch[1]}">${label}</a>`;
        if (href.includes('CONTRIBUTING.md')) return `<a href="#guides" data-guide-doc="contributing">${label}</a>`;
        if (href.includes('README.md')) return `<a href="#guides" data-guide-doc="readme">${label}</a>`;
        if (href.includes('TEMPLATE.md')) return `<a href="#guides" data-guide-doc="template">${label}</a>`;
        if (href.includes('articles')) return `<a href="#guides" data-guide-doc="articles">${label}</a>`;
        if (href.startsWith('#')) {
          return `<a href="#guides" onclick="event.preventDefault();const el=document.getElementById('doc-${href.slice(1)}');if(el)el.scrollIntoView({behavior:'smooth'});">${label}</a>`;
        }
        return `<span>${label}</span>`;
      });
      return s;
    }

    /* Community Feed, Link Health Scanner & Unrated Triage */
    async function showCommunityView(pushHash = true, tab = communityTab) {
      viewMode = 'community';
      communityTab = tab || 'feed';
      activeTopic = null;
      activeSkill = null;
      if (pushHash) setHash('community');
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(false, false);
      document.getElementById('view-title').textContent = 'Community & Maintainer Tools';

      const tabs = document.getElementById('skill-tabs');
      [
        ['feed', 'Feed & Review Queue'],
        ['health', 'Link Health Scanner'],
        ['triage', 'Unrated Difficulty Triage'],
      ].forEach(([k, label]) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'skill-tab' + (k === communityTab ? ' active' : '');
        b.textContent = label;
        b.onclick = () => showCommunityView(false, k);
        tabs.appendChild(b);
      });

      if (communityTab === 'health') return renderLinkHealthScanner();
      if (communityTab === 'triage') return renderUnratedTriage();

      const area = document.getElementById('content-area');
      area.innerHTML = '<div class="empty-state">Loading community submissions…</div>';
      const data = await fetchJson('/api/community');
      const pending = data.pending || [];
      const recent = data.recent || [];
      document.getElementById('result-count').textContent = `${pending.length} pending review · ${recent.length} recently added`;

      area.innerHTML = '';
      if (pending.length > 0) {
        const h = document.createElement('h3');
        h.className = 'tree-cat-title';
        h.textContent = 'Pending Maintainer Review (Borderline Score 55–74)';
        area.appendChild(h);
        const list = document.createElement('div');
        list.className = 'resource-list';
        list.style.marginBottom = '20px';
        for (const item of pending) {
          const row = document.createElement('div');
          row.className = 'resource-item';
          row.innerHTML = `
            <div class="resource-link">
              <span class="resource-title">${escapeHtml(item.title)}</span>
              <div class="resource-sub">
                <span>${escapeHtml(item.mode === 'skill' ? 'New Skill: ' + item.skill_name : item.skill_slug.toUpperCase())}</span>
                <span>·</span>
                <span>Score ${item.score}/100</span>
                ${item.contributor ? '<span>·</span><span>@' + escapeHtml(item.contributor) + '</span>' : ''}
                <span>·</span>
                <a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);">${escapeHtml(item.url)} ↗</a>
              </div>
            </div>
            <div class="resource-meta">
              <span class="badge pending-tag">Pending Review</span>
              <button type="button" class="mini-btn approve">Approve</button>
              <button type="button" class="mini-btn reject">Reject</button>
            </div>
          `;
          row.querySelector('.approve').onclick = () => moderateSubmission(item.id, 'approve');
          row.querySelector('.reject').onclick = () => moderateSubmission(item.id, 'reject');
          list.appendChild(row);
        }
        area.appendChild(list);
      }

      const h2 = document.createElement('h3');
      h2.className = 'tree-cat-title';
      h2.textContent = 'Recently Verified Additions';
      area.appendChild(h2);
      if (recent.length === 0) {
        const emp = document.createElement('div');
        emp.className = 'empty-state';
        emp.textContent = 'No community additions logged yet. Click "+ Add Skill" to submit and verify a genuine resource.';
        area.appendChild(emp);
      } else {
        const list2 = document.createElement('div');
        list2.className = 'resource-list';
        for (const item of recent) {
          const a = document.createElement('a');
          a.className = 'resource-item';
          a.href = item.url;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.innerHTML = `
            <div class="resource-link">
              <span class="resource-title">${escapeHtml(item.title)}</span>
              <div class="resource-sub">
                <span>${escapeHtml(item.topic)} / ${escapeHtml(item.skill_name || item.skill_slug)}</span>
                <span>·</span>
                <span>Trust ${item.score}/100</span>
                ${item.contributor ? '<span>·</span><span>Added by @' + escapeHtml(item.contributor) + '</span>' : ''}
              </div>
            </div>
            <div class="resource-meta">
              <span class="badge type-tag">${escapeHtml(item.type)}</span>
              <span class="badge lvl-1">Verified</span>
            </div>
          `;
          list2.appendChild(a);
        }
        area.appendChild(list2);
      }
    }

    function buildSkillSelectorRow(prefix, defaultTopic) {
      const wrap = document.createElement('div');
      wrap.className = 'roadmap-controls';
      wrap.innerHTML = `
        <div class="field"><label for="${prefix}-topic">Topic</label><select id="${prefix}-topic"></select></div>
        <div class="field"><label for="${prefix}-skill">Skill</label><select id="${prefix}-skill"></select></div>
        <div class="field" style="display:flex;align-items:flex-end;"><button type="button" class="cta-btn" id="${prefix}-go" style="width:100%;justify-content:center;"></button></div>
      `;
      const tSel = wrap.querySelector(`#${prefix}-topic`);
      const sSel = wrap.querySelector(`#${prefix}-skill`);
      catalog.topics.forEach(t => {
        const opt = document.createElement('option');
        opt.value = t.id;
        opt.textContent = t.title;
        tSel.appendChild(opt);
      });
      if (defaultTopic) tSel.value = defaultTopic;
      const syncSkills = () => {
        const t = catalog.topics.find(x => x.id === tSel.value);
        sSel.innerHTML = '';
        if (t) t.skills.forEach(s => {
          const opt = document.createElement('option');
          opt.value = s.slug;
          opt.textContent = `${s.slug.toUpperCase()} · ${s.name}`;
          sSel.appendChild(opt);
        });
      };
      tSel.onchange = syncSkills;
      syncSkills();
      return wrap;
    }

    function renderLinkHealthScanner() {
      document.getElementById('result-count').textContent = 'Live URL verification across any skill';
      const area = document.getElementById('content-area');
      area.innerHTML = '';
      const selector = buildSkillSelectorRow('lh', catalog.topics[0]?.id);
      const goBtn = selector.querySelector('#lh-go');
      goBtn.textContent = 'Scan Sample Links (8)';
      const out = document.createElement('div');
      area.appendChild(selector);
      area.appendChild(out);

      goBtn.onclick = async () => {
        const tid = selector.querySelector('#lh-topic').value;
        const slug = selector.querySelector('#lh-skill').value;
        goBtn.disabled = true;
        goBtn.textContent = 'Scanning live…';
        out.innerHTML = '<div class="empty-state">Checking live URLs via HTTP/APIs…</div>';
        try {
          const res = await fetch('/api/scan-links', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ topic: tid, skill_slug: slug, limit: 8 }),
          });
          const data = await res.json();
          const rows = data.results || [];
          out.innerHTML = '';
          const list = document.createElement('div');
          list.className = 'resource-list';
          for (const item of rows) {
            const row = document.createElement('div');
            row.className = 'resource-item';
            row.innerHTML = `
              <div class="resource-link">
                <span class="resource-title">${escapeHtml(item.title)}</span>
                <div class="resource-sub">
                  <span>${escapeHtml(item.detail)}</span>
                  <span>·</span>
                  <a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);">${escapeHtml(item.url)} ↗</a>
                </div>
              </div>
              <div class="resource-meta">
                <span class="badge ${item.verified ? 'lvl-1' : 'pending-tag'}">${item.verified ? 'Healthy' : 'Needs Attention'}</span>
                ${item.verified ? '' : '<button type="button" class="mini-btn reject">Remove</button>'}
              </div>
            `;
            const rmBtn = row.querySelector('.reject');
            if (rmBtn) {
              rmBtn.onclick = async () => {
                const r = await fetch('/api/fix-link', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ topic: tid, skill_slug: slug, old_url: item.url, action: 'remove' }),
                });
                const d = await r.json();
                if (r.ok && d.catalog) { catalog = d.catalog; renderGlobalStats(); row.remove(); }
              };
            }
            list.appendChild(row);
          }
          out.appendChild(list);
        } finally {
          goBtn.disabled = false;
          goBtn.textContent = 'Scan Sample Links (8)';
        }
      };
    }

    function renderUnratedTriage() {
      document.getElementById('result-count').textContent = 'Press 1–4 or click a difficulty to classify Unrated links';
      const area = document.getElementById('content-area');
      area.innerHTML = '';
      const selector = buildSkillSelectorRow('ut', catalog.topics[0]?.id);
      const goBtn = selector.querySelector('#ut-go');
      goBtn.textContent = 'Load Unrated Items';
      const out = document.createElement('div');
      area.appendChild(selector);
      area.appendChild(out);

      const loadTriage = async () => {
        const tid = selector.querySelector('#ut-topic').value;
        const slug = selector.querySelector('#ut-skill').value;
        out.innerHTML = '<div class="empty-state">Loading unrated items…</div>';
        const res = await fetch(`/api/unrated?topic=${encodeURIComponent(tid)}&slug=${encodeURIComponent(slug)}&limit=25`);
        const data = await res.json();
        triageState = { topic: tid, slug, items: data.items || [], index: 0, totalUnrated: data.total_unrated || 0 };
        renderTriageCard(out);
      };
      goBtn.onclick = loadTriage;
      loadTriage();
    }

    function renderTriageCard(out) {
      if (triageState.index >= triageState.items.length) {
        out.innerHTML = '<div class="empty-state">No unrated items remaining in this batch. Pick another skill or reload!</div>';
        return;
      }
      const item = triageState.items[triageState.index];
      const rem = triageState.totalUnrated - triageState.index;
      out.innerHTML = `
        <div class="triage-card">
          <div class="header-row" style="margin:0;">
            <span class="badge type-tag">${escapeHtml(item.type)}</span>
            <span class="view-subtitle">${rem.toLocaleString()} unrated remaining in ${escapeHtml(triageState.slug.toUpperCase())}</span>
          </div>
          <div style="font-size:16px;font-weight:600;">${escapeHtml(item.title)}</div>
          <a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);font-size:13px;word-break:break-all;">${escapeHtml(item.url)} ↗</a>
          <div class="filter-row" style="margin-top:4px;">
            <button type="button" class="mini-btn" data-lvl="1">1 · Beginner</button>
            <button type="button" class="mini-btn" data-lvl="2">2 · Intermediate</button>
            <button type="button" class="mini-btn" data-lvl="3">3 · Advanced</button>
            <button type="button" class="mini-btn" data-lvl="4">4 · Expert</button>
            <button type="button" class="mini-btn" id="btn-triage-skip">Skip</button>
          </div>
        </div>
      `;
      out.querySelectorAll('[data-lvl]').forEach(btn => {
        btn.onclick = async () => {
          const level = Number(btn.dataset.lvl);
          btn.disabled = true;
          const r = await fetch('/api/rate-resource', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ topic: triageState.topic, skill_slug: triageState.slug, url: item.url, level }),
          });
          if (r.ok) {
            triageState.index++;
            renderTriageCard(out);
          }
        };
      });
      out.querySelector('#btn-triage-skip').onclick = () => {
        triageState.index++;
        renderTriageCard(out);
      };
    }

    async function moderateSubmission(id, action) {
      const res = await fetch('/api/moderate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id, action }),
      });
      const data = await res.json();
      if (res.ok && data.catalog) {
        catalog = data.catalog;
        populateSubmitTopics();
        renderGlobalStats();
        renderTopicsSidebar();
      }
      showCommunityView(false);
    }

    async function showGlobalResources(pushHash = true) {
      viewMode = 'global';
      activeTopic = null;
      activeSkill = null;
      activeLevel = 'all';
      activeType = 'all';
      if (pushHash) setHash('search');
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(true, false);
      document.getElementById('view-title').textContent = 'All Resources';
      document.getElementById('search-input').placeholder = `Search all ${catalog.resource_count.toLocaleString()} resources by title, author, or URL...`;
      renderGlobalFilterPills();
      await fetchGlobalResources(true);
    }

    function renderGlobalFilterPills() {
      const lvlEl = document.getElementById('level-pills');
      const opts = [['all', 'All levels'], ['1', 'Beginner'], ['2', 'Intermediate'], ['3', 'Advanced'], ['4', 'Expert'], ['none', 'Unrated']];
      lvlEl.innerHTML = '';
      for (const [val, label] of opts) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'filter-pill' + (activeLevel === val ? ' active' : '');
        btn.textContent = label;
        btn.onclick = () => { activeLevel = val; renderGlobalFilterPills(); fetchGlobalResources(true); };
        lvlEl.appendChild(btn);
      }

      const typeEl = document.getElementById('type-pills');
      const types = ['all', 'Article', 'Course', 'Docs', 'Paper', 'Repo', 'Tool', 'Video', 'X'];
      typeEl.innerHTML = '';
      for (const tp of types) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'filter-pill' + (activeType === tp ? ' active' : '');
        btn.textContent = tp === 'all' ? 'All types' : tp;
        btn.onclick = () => { activeType = tp; renderGlobalFilterPills(); fetchGlobalResources(true); };
        typeEl.appendChild(btn);
      }
    }

    async function fetchGlobalResources(reset) {
      const q = document.getElementById('search-input').value.trim();
      if (STATIC_MODE) {
        if (!staticSearchIndex) {
          document.getElementById('content-area').innerHTML = '<div class="empty-state">Loading full catalog search index…</div>';
          staticSearchIndex = await fetchJson('/api/search_index.json', 'api/search_index.json');
        }
        if (reset) {
          const ql = q.toLowerCase();
          staticSearchMatches = [];
          for (const row of staticSearchIndex) {
            const [title, url, type, level, author, skill] = row;
            if (activeLevel === 'none' && level != null) continue;
            if (activeLevel !== 'all' && activeLevel !== 'none' && String(level) !== activeLevel) continue;
            if (activeType !== 'all' && type !== activeType) continue;
            if (ql && !(title + ' ' + author + ' ' + url + ' ' + skill).toLowerCase().includes(ql)) continue;
            staticSearchMatches.push({ title, url, type, level, author, skill });
          }
          globalItems = [];
        }
        globalTotal = staticSearchMatches.length;
        globalItems = staticSearchMatches.slice(0, globalItems.length + 60);
        renderResourceRows(globalItems, globalTotal, true);
        return;
      }
      if (reset) {
        globalItems = [];
        document.getElementById('content-area').innerHTML = '<div class="empty-state">Searching catalog…</div>';
      }
      const offset = globalItems.length;
      const params = new URLSearchParams({ q, level: activeLevel, type: activeType, offset: String(offset), limit: '60' });
      const res = await fetch('/api/search?' + params.toString());
      const data = await res.json();
      globalTotal = data.total;
      globalItems = globalItems.concat(data.items);
      renderResourceRows(globalItems, globalTotal, true);
    }

    function showSavedView(pushHash = true) {
      viewMode = 'saved';
      activeTopic = null;
      activeSkill = null;
      if (pushHash) setHash('saved');
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(false, false);
      document.getElementById('view-title').textContent = 'Saved & Completed';

      const bar = document.createElement('div');
      bar.id = 'saved-actions-bar';
      bar.className = 'filter-row';
      bar.innerHTML = `
        <button type="button" class="mini-btn" id="btn-export-md">Export Markdown</button>
        <button type="button" class="mini-btn" id="btn-export-json">Export JSON</button>
        <label class="mini-btn" style="cursor:pointer;">Import JSON<input type="file" id="import-json-input" accept="application/json" style="display:none;" /></label>
      `;
      document.getElementById('content-area').parentElement.insertBefore(bar, document.getElementById('content-area'));

      document.getElementById('btn-export-md').onclick = () => {
        const items = Object.values(savedMap);
        const md = '# aiskills Saved Playlist\n\n' + items.map(i => {
          const note = notesMap[i.url] ? `\n  - Note: ${notesMap[i.url]}` : '';
          return `- [${i.title}](${i.url}) · ${i.type}${doneMap[i.url] ? ' (Completed)' : ''}${note}`;
        }).join('\n') + '\n';
        downloadBlob(md, 'aiskills-saved.md', 'text/markdown');
      };
      document.getElementById('btn-export-json').onclick = () => {
        const payload = JSON.stringify({ saved: savedMap, completed: doneMap, done_meta: doneMetaMap, notes: notesMap }, null, 2);
        downloadBlob(payload, 'aiskills-progress.json', 'application/json');
      };
      document.getElementById('import-json-input').onchange = (e) => {
        const file = e.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = () => {
          try {
            const parsed = JSON.parse(String(reader.result));
            if (parsed.saved) Object.assign(savedMap, parsed.saved);
            if (parsed.completed) Object.assign(doneMap, parsed.completed);
            if (parsed.done_meta) Object.assign(doneMetaMap, parsed.done_meta);
            if (parsed.notes) Object.assign(notesMap, parsed.notes);
            saveJsonStore(STORAGE_SAVED, savedMap);
            saveJsonStore(STORAGE_DONE, doneMap);
            saveJsonStore(STORAGE_DONE_META, doneMetaMap);
            saveJsonStore(STORAGE_NOTES, notesMap);
            renderGlobalStats();
            renderTopicsSidebar();
            showSavedView(false);
          } catch (_) {}
        };
        reader.readAsText(file);
      };

      const items = Object.values(savedMap);
      renderResourceRows(items, items.length, true);
    }

    function downloadBlob(text, filename, mime) {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([text], { type: mime }));
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    }

    async function selectTopic(topicId, targetSlug = null, pushHash = true) {
      viewMode = 'skill';
      activeTopic = topicId;
      activeLevel = 'all';
      activeType = 'all';
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(true, true);
      document.getElementById('search-input').placeholder = 'Search titles, authors, or domains...';
      document.getElementById('search-input').value = '';

      const topic = catalog.topics.find(t => t.id === topicId);
      const tabs = document.getElementById('skill-tabs');
      tabs.innerHTML = '';
      for (const skill of topic.skills) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'skill-tab';
        btn.dataset.slug = skill.slug;
        btn.textContent = `${skill.name} (${skill.count.toLocaleString()})`;
        btn.onclick = () => selectSkill(topicId, skill.slug);
        tabs.appendChild(btn);
      }
      const slugToLoad = targetSlug || (topic.skills[0] && topic.skills[0].slug);
      if (slugToLoad) await selectSkill(topicId, slugToLoad, pushHash);
    }

    async function selectSkill(topicId, slug, pushHash = true) {
      viewMode = 'skill';
      activeSkill = slug;
      activeLevel = 'all';
      activeType = 'all';
      if (pushHash) setHash(`${topicId}/${slug}`);
      document.querySelectorAll('.skill-tab').forEach(el => el.classList.toggle('active', el.dataset.slug === slug));
      document.getElementById('content-area').innerHTML = '<div class="empty-state">Loading resources…</div>';
      const data = await fetchJson(`/api/skill/${encodeURIComponent(topicId)}/${encodeURIComponent(slug)}`, `api/skill/${topicId}/${slug}.json`);
      document.getElementById('view-title').textContent = data.skill;
      allResources = data.resources || [];
      visibleLimit = 60;
      renderSkillFilters();
      applySkillFilters();
      updateSkillProgress();
    }

    function updateSkillProgress() {
      const chip = document.getElementById('skill-progress');
      if (viewMode !== 'skill' || allResources.length === 0) { chip.style.display = 'none'; return; }
      const doneCount = allResources.reduce((acc, r) => acc + (doneMap[r.url] ? 1 : 0), 0);
      chip.style.display = 'inline-flex';
      chip.textContent = `${doneCount} / ${allResources.length.toLocaleString()} completed`;
    }

    function renderSkillFilters() {
      const lvlCounts = { all: allResources.length, '1': 0, '2': 0, '3': 0, '4': 0, none: 0 };
      const typeCounts = { all: allResources.length };
      for (const item of allResources) {
        if (item.level == null) lvlCounts.none++;
        else lvlCounts[String(item.level)] = (lvlCounts[String(item.level)] || 0) + 1;
        if (item.type) typeCounts[item.type] = (typeCounts[item.type] || 0) + 1;
      }

      const lvlOpts = [
        ['all', `All (${lvlCounts.all.toLocaleString()})`],
        ['1', `Beginner (${lvlCounts['1'].toLocaleString()})`],
        ['2', `Intermediate (${lvlCounts['2'].toLocaleString()})`],
        ['3', `Advanced (${lvlCounts['3'].toLocaleString()})`],
        ['4', `Expert (${lvlCounts['4'].toLocaleString()})`],
        ['none', `Unrated (${lvlCounts.none.toLocaleString()})`],
      ];
      const lvlEl = document.getElementById('level-pills');
      lvlEl.innerHTML = '';
      for (const [val, label] of lvlOpts) {
        if (val !== 'all' && lvlCounts[val] === 0) continue;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'filter-pill' + (activeLevel === val ? ' active' : '');
        btn.textContent = label;
        btn.onclick = () => { activeLevel = val; visibleLimit = 60; renderSkillFilters(); applySkillFilters(); };
        lvlEl.appendChild(btn);
      }

      const typeEl = document.getElementById('type-pills');
      typeEl.innerHTML = '';
      const sortedTypes = Object.keys(typeCounts).filter(k => k !== 'all').sort();
      for (const tp of ['all', ...sortedTypes]) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'filter-pill' + (activeType === tp ? ' active' : '');
        btn.textContent = tp === 'all' ? 'All types' : `${tp} (${typeCounts[tp].toLocaleString()})`;
        btn.onclick = () => { activeType = tp; visibleLimit = 60; renderSkillFilters(); applySkillFilters(); };
        typeEl.appendChild(btn);
      }
    }

    function applySkillFilters() {
      const q = document.getElementById('search-input').value.trim().toLowerCase();
      filteredResources = allResources.filter(item => {
        if (activeLevel === 'none' && item.level != null) return false;
        if (activeLevel !== 'all' && activeLevel !== 'none' && String(item.level) !== activeLevel) return false;
        if (activeType !== 'all' && item.type !== activeType) return false;
        if (q) {
          const hay = ((item.title || '') + ' ' + (item.author || '') + ' ' + (item.url || '')).toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      renderResourceRows(filteredResources.slice(0, visibleLimit), filteredResources.length, false);
    }

    function renderResourceRows(slice, total, isGlobal) {
      const area = document.getElementById('content-area');
      const countEl = document.getElementById('result-count');
      const loadMoreBtn = document.getElementById('load-more');
      countEl.textContent = `${total.toLocaleString()} matching resources`;

      if (slice.length === 0) {
        area.innerHTML = '<div class="empty-state">No matching resources found.</div>';
        loadMoreBtn.style.display = 'none';
        return;
      }
      const list = document.createElement('div');
      list.className = 'resource-list';
      for (const item of slice) {
        const isDone = Boolean(doneMap[item.url]);
        const isSaved = Boolean(savedMap[item.url]);

        const row = document.createElement('div');
        row.className = 'resource-item' + (isDone ? ' is-done' : '');

        const left = document.createElement('div');
        left.className = 'resource-left';

        const doneBtn = document.createElement('button');
        doneBtn.type = 'button';
        doneBtn.className = 'icon-btn' + (isDone ? ' done-active' : '');
        doneBtn.title = isDone ? 'Mark incomplete' : 'Mark completed';
        doneBtn.textContent = isDone ? '✓' : '○';
        doneBtn.onclick = () => {
          if (doneMap[item.url]) {
            delete doneMap[item.url];
            delete doneMetaMap[item.url];
          } else {
            doneMap[item.url] = true;
            if (activeTopic && activeSkill) doneMetaMap[item.url] = { topic: activeTopic, slug: activeSkill };
            else if (item.topic) doneMetaMap[item.url] = { topic: item.topic, slug: item.slug || '' };
          }
          saveJsonStore(STORAGE_DONE, doneMap);
          saveJsonStore(STORAGE_DONE_META, doneMetaMap);
          row.classList.toggle('is-done', Boolean(doneMap[item.url]));
          doneBtn.classList.toggle('done-active', Boolean(doneMap[item.url]));
          doneBtn.textContent = doneMap[item.url] ? '✓' : '○';
          updateSkillProgress();
          renderTopicsSidebar();
        };

        const saveBtn = document.createElement('button');
        saveBtn.type = 'button';
        saveBtn.className = 'icon-btn' + (isSaved ? ' save-active' : '');
        saveBtn.title = isSaved ? 'Remove bookmark' : 'Save resource';
        saveBtn.textContent = isSaved ? '★' : '☆';
        saveBtn.onclick = () => {
          if (savedMap[item.url]) delete savedMap[item.url];
          else savedMap[item.url] = { ...item, topic: item.topic || activeTopic, slug: item.slug || activeSkill };
          saveJsonStore(STORAGE_SAVED, savedMap);
          saveBtn.classList.toggle('save-active', Boolean(savedMap[item.url]));
          saveBtn.textContent = savedMap[item.url] ? '★' : '☆';
          const sb = document.getElementById('stat-saved');
          if (sb) sb.querySelector('span:last-child').textContent = `Saved (${Object.keys(savedMap).length})`;
          if (viewMode === 'saved') showSavedView(false);
        };

        const hasNote = Boolean(notesMap[item.url]);
        const noteBtn = document.createElement('button');
        noteBtn.type = 'button';
        noteBtn.className = 'icon-btn' + (hasNote ? ' save-active' : '');
        noteBtn.title = hasNote ? 'Edit study note' : 'Add study note';
        noteBtn.textContent = '✎';

        let host = '';
        try { host = new URL(item.url).hostname.replace(/^www\./, ''); } catch (_) {}
        const authorSpan = item.author ? `<span>by ${escapeHtml(item.author)}</span><span>·</span>` : '';
        const skillContext = isGlobal && item.skill ? `<span>${escapeHtml(item.skill)}</span><span>·</span>` : '';

        const mainWrap = document.createElement('div');
        mainWrap.className = 'resource-link';
        const link = document.createElement('a');
        link.href = item.url;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.innerHTML = `<span class="resource-title">${escapeHtml(item.title)}</span>`;
        const sub = document.createElement('div');
        sub.className = 'resource-sub';
        sub.innerHTML = `${skillContext}${authorSpan}<span>${escapeHtml(host)} ↗</span>`;
        const noteDisplay = document.createElement('div');
        noteDisplay.className = 'note-box';
        noteDisplay.style.display = hasNote ? 'block' : 'none';
        noteDisplay.textContent = notesMap[item.url] || '';
        const editorHost = document.createElement('div');

        noteBtn.onclick = () => {
          if (editorHost.innerHTML) { editorHost.innerHTML = ''; return; }
          editorHost.innerHTML = `
            <div class="note-editor">
              <input type="text" placeholder="Write a personal study note..." value="${escapeHtml(notesMap[item.url] || '')}" maxlength="280" />
              <button type="button" class="mini-btn approve">Save</button>
              ${notesMap[item.url] ? '<button type="button" class="mini-btn reject">Clear</button>' : ''}
            </div>
          `;
          const inp = editorHost.querySelector('input');
          inp.focus();
          editorHost.querySelector('.approve').onclick = () => {
            const val = inp.value.trim();
            if (val) notesMap[item.url] = val;
            else delete notesMap[item.url];
            saveJsonStore(STORAGE_NOTES, notesMap);
            noteDisplay.textContent = val;
            noteDisplay.style.display = val ? 'block' : 'none';
            noteBtn.classList.toggle('save-active', Boolean(val));
            editorHost.innerHTML = '';
          };
          const clr = editorHost.querySelector('.reject');
          if (clr) clr.onclick = () => {
            delete notesMap[item.url];
            saveJsonStore(STORAGE_NOTES, notesMap);
            noteDisplay.textContent = '';
            noteDisplay.style.display = 'none';
            noteBtn.classList.remove('save-active');
            editorHost.innerHTML = '';
          };
        };

        mainWrap.appendChild(link);
        mainWrap.appendChild(sub);
        mainWrap.appendChild(noteDisplay);
        mainWrap.appendChild(editorHost);

        left.appendChild(doneBtn);
        left.appendChild(saveBtn);
        left.appendChild(noteBtn);
        left.appendChild(mainWrap);

        const meta = document.createElement('div');
        meta.className = 'resource-meta';
        const levelNum = item.level || 0;
        const levelText = item.level ? LEVEL_LABELS[item.level] : 'Unrated';
        meta.innerHTML = `
          <span class="badge type-tag">${escapeHtml(item.type)}</span>
          <span class="badge ${levelNum ? 'lvl-' + levelNum : ''}">${escapeHtml(levelText)}</span>
        `;

        row.appendChild(left);
        row.appendChild(meta);
        list.appendChild(row);
      }
      area.innerHTML = '';
      area.appendChild(list);

      if (slice.length < total) {
        loadMoreBtn.style.display = 'block';
        loadMoreBtn.textContent = `Show more (${(total - slice.length).toLocaleString()} remaining)`;
      } else {
        loadMoreBtn.style.display = 'none';
      }
    }

    /* Command Palette (Cmd+K / Ctrl+K) */
    function openPalette() {
      const modal = document.getElementById('palette-modal');
      const input = document.getElementById('palette-input');
      modal.classList.add('open');
      input.value = '';
      renderPalette('');
      setTimeout(() => input.focus(), 20);
    }
    function closePalette() {
      document.getElementById('palette-modal').classList.remove('open');
    }
    function renderPalette(q) {
      const term = q.trim().toLowerCase();
      const entries = [
        { label: 'Visual Skill Tree', meta: 'View', run: () => showSkillTree(true) },
        { label: 'Custom Learning Roadmap', meta: 'View', run: () => showRoadmapBuilder(true) },
        { label: 'Guides & Documentation', meta: 'View', run: () => showGuidesView(true) },
        { label: 'Saved & Completed', meta: 'View', run: () => showSavedView(true) },
      ];
      if (!STATIC_MODE) {
        entries.push({ label: 'Community Submissions & Moderation', meta: 'View', run: () => showCommunityView(true) });
        entries.push({ label: 'Add Verified Skill or Resource', meta: 'Action', run: () => openSubmitModal() });
      }
      for (const t of catalog.topics) {
        entries.push({ label: t.title, meta: `Topic · ${t.skills.length} skills`, run: () => selectTopic(t.id) });
        for (const s of t.skills) {
          entries.push({ label: `${s.name} (${s.slug.toUpperCase()})`, meta: t.title, run: () => selectTopic(t.id, s.slug) });
        }
      }
      const matches = entries.filter(e => !term || e.label.toLowerCase().includes(term) || e.meta.toLowerCase().includes(term)).slice(0, 25);
      const list = document.getElementById('palette-list');
      list.innerHTML = '';
      for (const m of matches) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'palette-item';
        btn.innerHTML = `<span>${escapeHtml(m.label)}</span><span class="badge">${escapeHtml(m.meta)}</span>`;
        btn.onclick = () => { closePalette(); m.run(); };
        list.appendChild(btn);
      }
    }
    document.getElementById('palette-input').addEventListener('input', (e) => renderPalette(e.target.value));
    document.getElementById('palette-modal').onclick = (e) => { if (e.target.id === 'palette-modal') closePalette(); };

    /* Submit Modal Logic */
    function populateSubmitTopics() {
      const sel = document.getElementById('sub-topic');
      sel.innerHTML = '';
      for (const t of catalog.topics) {
        const opt = document.createElement('option');
        opt.value = t.id;
        opt.textContent = t.title;
        sel.appendChild(opt);
      }
      sel.onchange = populateSubmitSkills;
      populateSubmitSkills();
    }
    function populateSubmitSkills() {
      const tid = document.getElementById('sub-topic').value;
      const topic = catalog.topics.find(t => t.id === tid);
      const sel = document.getElementById('sub-skill-slug');
      sel.innerHTML = '';
      if (topic) {
        for (const s of topic.skills) {
          const opt = document.createElement('option');
          opt.value = s.slug;
          opt.textContent = `${s.slug.toUpperCase()} · ${s.name}`;
          sel.appendChild(opt);
        }
      }
    }
    function setSubmitMode(mode) {
      submitMode = mode;
      document.querySelectorAll('.mode-tab').forEach(b => b.classList.toggle('active', b.dataset.submode === mode));
      document.getElementById('wrap-new-skill').style.display = mode === 'skill' ? '' : 'none';
      document.getElementById('wrap-existing-skill').style.display = mode === 'resource' ? '' : 'none';
    }
    function openSubmitModal() {
      if (activeTopic) {
        document.getElementById('sub-topic').value = activeTopic;
        populateSubmitSkills();
        if (activeSkill) document.getElementById('sub-skill-slug').value = activeSkill;
      }
      document.getElementById('verify-box').classList.remove('visible');
      document.getElementById('submit-modal').classList.add('open');
    }
    function collectSubmissionPayload() {
      return {
        mode: submitMode,
        topic: document.getElementById('sub-topic').value,
        skill_slug: document.getElementById('sub-skill-slug').value,
        skill_name: document.getElementById('sub-skill-name').value.trim(),
        url: document.getElementById('sub-url').value.trim(),
        title: document.getElementById('sub-title').value.trim(),
        type: document.getElementById('sub-type').value,
        level: document.getElementById('sub-level').value,
        author: document.getElementById('sub-author').value.trim(),
        contributor: document.getElementById('sub-contributor').value.trim(),
        website_hp: document.querySelector('input[name="website_hp"]').value,
      };
    }
    function renderVerificationReport(result) {
      const box = document.getElementById('verify-box');
      const statusText = document.getElementById('verify-status-text');
      const scoreBadge = document.getElementById('verify-score-badge');
      const checksEl = document.getElementById('verify-checks');
      box.classList.add('visible');

      if (!result.ok) {
        statusText.textContent = 'Validation Blocked';
        statusText.style.color = 'var(--red)';
        scoreBadge.style.color = 'var(--red)';
      } else if (result.decision === 'pending_review') {
        statusText.textContent = 'Queued for Review (Borderline Score)';
        statusText.style.color = 'var(--amber)';
        scoreBadge.style.color = 'var(--amber)';
      } else {
        statusText.textContent = 'Verified Genuine Source';
        statusText.style.color = 'var(--green)';
        scoreBadge.style.color = 'var(--green)';
      }
      scoreBadge.textContent = `Trust Score: ${result.score || 0}/100`;

      checksEl.innerHTML = '';
      for (const chk of (result.checks || [])) {
        const div = document.createElement('div');
        div.className = 'check-line';
        div.innerHTML = `
          <span class="${chk.passed ? 'check-pass' : 'check-fail'}">${chk.passed ? '✓' : '✕'}</span>
          <div><strong>${escapeHtml(chk.label)}:</strong> <span style="color:var(--muted)">${escapeHtml(chk.detail)}</span></div>
        `;
        checksEl.appendChild(div);
      }

      if (result.live) {
        if (!document.getElementById('sub-title').value.trim() && result.live.suggested_title) {
          document.getElementById('sub-title').value = result.live.suggested_title;
        }
        if (!document.getElementById('sub-author').value.trim() && result.live.suggested_author) {
          document.getElementById('sub-author').value = result.live.suggested_author;
        }
        if (result.live.suggested_type) {
          document.getElementById('sub-type').value = result.live.suggested_type;
        }
      }
    }

    document.querySelectorAll('.mode-tab').forEach(btn => { btn.onclick = () => setSubmitMode(btn.dataset.submode); });
    document.getElementById('btn-close-modal').onclick = () => document.getElementById('submit-modal').classList.remove('open');
    document.getElementById('submit-modal').onclick = (e) => { if (e.target.id === 'submit-modal') document.getElementById('submit-modal').classList.remove('open'); };

    document.getElementById('btn-verify-source').onclick = async () => {
      const btn = document.getElementById('btn-verify-source');
      btn.disabled = true;
      btn.textContent = 'Verifying live…';
      try {
        const res = await fetch('/api/validate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(collectSubmissionPayload()),
        });
        renderVerificationReport(await res.json());
      } finally {
        btn.disabled = false;
        btn.textContent = 'Verify Source Live';
      }
    };

    document.getElementById('submit-form').onsubmit = async (e) => {
      e.preventDefault();
      const btn = document.getElementById('btn-submit-form');
      btn.disabled = true;
      btn.textContent = 'Validating & Saving…';
      try {
        const res = await fetch('/api/submit', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(collectSubmissionPayload()),
        });
        const data = await res.json();
        renderVerificationReport(data);
        if (res.ok && data.ok) {
          if (data.catalog) {
            catalog = data.catalog;
            populateSubmitTopics();
            renderGlobalStats();
            renderTopicsSidebar();
          }
          document.getElementById('submit-form').reset();
          setTimeout(() => {
            document.getElementById('submit-modal').classList.remove('open');
            if (data.decision === 'pending_review') showCommunityView(true);
            else selectTopic(data.topic, data.skill_slug);
          }, 900);
        }
      } finally {
        btn.disabled = false;
        btn.textContent = 'Validate & Add';
      }
    };

    function escapeHtml(str) {
      return String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    document.getElementById('btn-all-topics').addEventListener('click', () => showAllTopics(true));
    document.getElementById('btn-surprise').addEventListener('click', () => {
      if (filteredResources.length > 0) {
        const pick = filteredResources[Math.floor(Math.random() * filteredResources.length)];
        renderResourceRows([pick], 1, false);
      }
    });
    document.getElementById('search-input').addEventListener('input', () => {
      if (viewMode === 'topics') renderTopicsDirectory();
      else if (viewMode === 'skills') renderSkillsDirectory();
      else if (viewMode === 'global') {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => fetchGlobalResources(true), 160);
      } else {
        visibleLimit = 60;
        applySkillFilters();
      }
    });
    document.getElementById('load-more').addEventListener('click', () => {
      if (viewMode === 'global') fetchGlobalResources(false);
      else { visibleLimit += 80; applySkillFilters(); }
    });
    document.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openPalette();
      } else if (e.key === 'Escape') {
        closePalette();
        document.getElementById('submit-modal').classList.remove('open');
      } else if (e.key === '/' && !['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement.tagName)) {
        e.preventDefault();
        document.getElementById('search-input').focus();
      } else if (
        viewMode === 'community' &&
        communityTab === 'triage' &&
        ['1', '2', '3', '4'].includes(e.key) &&
        !['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement.tagName)
      ) {
        const btn = document.querySelector(`.triage-card [data-lvl="${e.key}"]`);
        if (btn && !btn.disabled) btn.click();
      }
    });

    init();
  </script>
</body>
</html>
"""

DATA_LOCK = threading.Lock()
RATE_BUCKET = {}
STATE = {}


def _load_community_log():
    if COMMUNITY_LOG_PATH.exists():
        try:
            return json.loads(COMMUNITY_LOG_PATH.read_text())
        except Exception:
            pass
    return {'pending': [], 'recent': []}


def _save_community_log(log_data):
    COMMUNITY_LOG_PATH.write_text(json.dumps(log_data, indent=2, ensure_ascii=False) + '\n')


def load_catalog():
    """Load and index all topics, skills, canonical URLs, and titles in memory."""
    topics = []
    topics_by_id = {}
    skill_map = {}
    all_items = []
    existing_urls = set()
    existing_canonical = set()
    skill_titles_map = {}
    skill_count = 0
    resource_count = 0

    for topic_dir in sorted(RESOURCES_DIR.iterdir()):
        if not topic_dir.is_dir():
            continue
        readme = BROWSE_DIR / topic_dir.name / 'README.md'
        title = topic_dir.name.title()
        if readme.exists():
            first_line = readme.read_text().splitlines()[0].strip()
            if first_line.startswith('# '):
                title = first_line[2:].strip()

        skills = []
        topic_resource_count = 0
        for json_file in sorted(topic_dir.glob('*.json')):
            raw = json_file.read_bytes()
            data = json.loads(raw)
            resources = data.get('resources', [])
            skill_name = data.get('skill', json_file.stem)
            count = len(resources)

            skills.append({'slug': json_file.stem, 'name': skill_name, 'count': count})
            skill_map[(topic_dir.name, json_file.stem)] = raw
            title_keys = set()
            for item in resources:
                url = item.get('url', '')
                existing_urls.add(url)
                canon = validator.canonicalize_url(url)
                if canon:
                    existing_canonical.add(canon)
                tkey = validator.normalize_title_key(item.get('title', ''))
                if tkey:
                    title_keys.add(tkey)
                all_items.append({
                    'title': item.get('title', ''),
                    'url': url,
                    'type': item.get('type', ''),
                    'level': item.get('level'),
                    'author': item.get('author'),
                    'topic': topic_dir.name,
                    'skill': skill_name,
                    'search_blob': f"{item.get('title', '')} {item.get('author', '')} {url} {skill_name}".lower(),
                })
            skill_titles_map[(topic_dir.name, json_file.stem)] = title_keys
            skill_count += 1
            resource_count += count
            topic_resource_count += count

        topic_obj = {
            'id': topic_dir.name,
            'title': title,
            'resource_count': topic_resource_count,
            'skills': skills,
        }
        topics.append(topic_obj)
        topics_by_id[topic_dir.name] = topic_obj

    catalog_dict = {
        'brand': 'aiskills',
        'topics': topics,
        'categories': [{'name': name, 'topics': tids} for name, tids in CATEGORY_GROUPS],
        'skill_count': skill_count,
        'resource_count': resource_count,
    }
    return (
        catalog_dict,
        json.dumps(catalog_dict).encode('utf-8'),
        topics_by_id,
        skill_map,
        all_items,
        existing_urls,
        existing_canonical,
        skill_titles_map,
    )


def reload_state():
    """Refresh in-memory catalog state under lock."""
    cdict, cjson, tbyid, smap, items, urls, canons, tmap = load_catalog()
    STATE['catalog_dict'] = cdict
    STATE['catalog_json'] = cjson
    STATE['topics_by_id'] = tbyid
    STATE['skill_map'] = smap
    STATE['all_items'] = items
    STATE['existing_urls'] = urls
    STATE['existing_canonical'] = canons
    STATE['skill_titles_map'] = tmap


reload_state()


def _check_rate_limit(ip):
    now = time.time()
    recent = [ts for ts in RATE_BUCKET.get(ip, []) if now - ts < 60]
    if len(recent) >= 12:
        RATE_BUCKET[ip] = recent
        return False
    recent.append(now)
    RATE_BUCKET[ip] = recent
    return True


def _commit_submission(clean):
    """Write a validated submission to resources/ and rebuild Markdown catalog pages."""
    record = {'title': clean['title'], 'type': clean['type'], 'url': clean['url']}
    if clean['level'] is not None:
        record['level'] = clean['level']
    if clean['author']:
        record['author'] = clean['author']

    topic_id = clean['topic']
    if clean['mode'] == 'skill':
        slug = validator.next_skill_slug(topic_id)
        skill_path = RESOURCES_DIR / topic_id / f'{slug}.json'
        skill_obj = {'skill': clean['skill_name'], 'resources': [record]}
        skill_path.write_text(json.dumps(skill_obj, indent=2, ensure_ascii=False) + '\n')
    else:
        slug = clean['skill_slug']
        skill_path = RESOURCES_DIR / topic_id / f'{slug}.json'
        skill_obj = json.loads(skill_path.read_text())
        skill_obj['resources'].append(record)
        skill_path.write_text(json.dumps(skill_obj, indent=2, ensure_ascii=False) + '\n')

    catalog_builder.build()
    reload_state()
    return slug


class Handler(http.server.BaseHTTPRequestHandler):
    """HTTP request handler for the local aiskills web app."""

    def do_GET(self):
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)

        if path in ('/', '/index.html'):
            self._send_bytes(HTML_PAGE.encode('utf-8'), 'text/html; charset=utf-8')
            return
        if path == '/api/catalog':
            with DATA_LOCK:
                payload = STATE['catalog_json']
            self._send_bytes(payload, 'application/json; charset=utf-8')
            return
        if path == '/api/community':
            with DATA_LOCK:
                log_data = _load_community_log()
            self._send_json(log_data)
            return
        if path == '/api/unrated':
            qs = parse_qs(parsed.query)
            tid = qs.get('topic', [''])[0]
            slug = qs.get('slug', [''])[0]
            limit = min(50, max(1, int(qs.get('limit', ['25'])[0] or 25)))
            with DATA_LOCK:
                raw = STATE['skill_map'].get((tid, slug))
            if raw is None:
                self.send_error(404)
                return
            data = json.loads(raw)
            unrated = [r for r in data.get('resources', []) if r.get('level') is None]
            self._send_json({'total_unrated': len(unrated), 'items': unrated[:limit]})
            return
        if path == '/api/guide':
            qs = parse_qs(parsed.query)
            key = qs.get('doc', ['readme'])[0]
            if key not in ALLOWED_GUIDES:
                self.send_error(404)
                return
            label, doc_path = ALLOWED_GUIDES[key]
            self._send_json({'title': label, 'markdown': doc_path.read_text() if doc_path.exists() else ''})
            return
        if path == '/api/search':
            qs = parse_qs(parsed.query)
            q = qs.get('q', [''])[0].strip().lower()
            level = qs.get('level', ['all'])[0]
            rtype = qs.get('type', ['all'])[0]
            offset = max(0, int(qs.get('offset', ['0'])[0] or 0))
            limit = min(100, max(1, int(qs.get('limit', ['60'])[0] or 60)))

            with DATA_LOCK:
                items_ref = STATE['all_items']
            matches = []
            for item in items_ref:
                if level == 'none' and item['level'] is not None:
                    continue
                if level not in ('all', 'none') and str(item['level']) != level:
                    continue
                if rtype != 'all' and item['type'] != rtype:
                    continue
                if q and q not in item['search_blob']:
                    continue
                matches.append(item)

            page_items = [
                {k: v for k, v in item.items() if k != 'search_blob'}
                for item in matches[offset:offset + limit]
            ]
            self._send_json({'total': len(matches), 'items': page_items})
            return
        if path.startswith('/api/skill/'):
            parts = path[len('/api/skill/'):].split('/')
            with DATA_LOCK:
                raw = STATE['skill_map'].get((parts[0], parts[1])) if len(parts) == 2 else None
            if raw is not None:
                self._send_bytes(raw, 'application/json; charset=utf-8')
                return
            self.send_error(404)
            return
        if path.startswith('/assets/'):
            rel = path[len('/assets/'):]
            target = (ASSETS_DIR / rel).resolve()
            if target.is_relative_to(ASSETS_DIR) and target.is_file():
                ctype, _ = mimetypes.guess_type(str(target))
                self._send_bytes(target.read_bytes(), ctype or 'application/octet-stream')
                return
            self.send_error(404)
            return
        self.send_error(404)

    def do_POST(self):
        parsed = urlsplit(self.path)
        allowed_post = ('/api/validate', '/api/submit', '/api/moderate', '/api/rate-resource', '/api/scan-links', '/api/fix-link')
        if parsed.path not in allowed_post:
            self.send_error(404)
            return

        length = int(self.headers.get('Content-Length') or 0)
        if length <= 0 or length > 32768:
            self._send_json({'ok': False, 'score': 0, 'checks': [{'label': 'Request check', 'passed': False, 'detail': 'Invalid payload size'}]}, status=400)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode('utf-8'))
        except Exception:
            self._send_json({'ok': False, 'score': 0, 'checks': [{'label': 'JSON parse', 'passed': False, 'detail': 'Invalid JSON payload'}]}, status=400)
            return

        if parsed.path == '/api/moderate':
            sub_id = payload.get('id')
            action = payload.get('action')
            with DATA_LOCK:
                log_data = _load_community_log()
                entry = next((p for p in log_data['pending'] if p['id'] == sub_id), None)
                if not entry:
                    self._send_json({'ok': False, 'detail': 'Pending entry not found'}, status=404)
                    return
                log_data['pending'] = [p for p in log_data['pending'] if p['id'] != sub_id]
                if action == 'approve':
                    slug = _commit_submission(entry)
                    entry['skill_slug'] = slug
                    entry['status'] = 'approved'
                    log_data['recent'].insert(0, entry)
                    log_data['recent'] = log_data['recent'][:50]
                _save_community_log(log_data)
                cat = STATE['catalog_dict']
            self._send_json({'ok': True, 'catalog': cat})
            return

        if parsed.path == '/api/rate-resource':
            tid = payload.get('topic', '')
            slug = payload.get('skill_slug', '')
            url = payload.get('url', '')
            level = payload.get('level')
            if type(level) is not int or not (1 <= level <= 4):
                self._send_json({'ok': False, 'detail': 'Level must be 1..4'}, status=400)
                return
            skill_path = RESOURCES_DIR / tid / f'{slug}.json'
            if not skill_path.exists():
                self._send_json({'ok': False, 'detail': 'Skill not found'}, status=404)
                return
            with DATA_LOCK:
                data = json.loads(skill_path.read_text())
                updated = False
                for item in data.get('resources', []):
                    if item.get('url') == url:
                        item['level'] = level
                        updated = True
                        break
                if not updated:
                    self._send_json({'ok': False, 'detail': 'Resource URL not found'}, status=404)
                    return
                skill_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
                catalog_builder.build()
                reload_state()
                cat = STATE['catalog_dict']
            self._send_json({'ok': True, 'catalog': cat})
            return

        if parsed.path == '/api/scan-links':
            tid = payload.get('topic', '')
            slug = payload.get('skill_slug', '')
            limit = min(15, max(1, int(payload.get('limit') or 8)))
            try:
                results = validator.scan_skill_links(tid, slug, limit=limit)
            except FileNotFoundError:
                self._send_json({'ok': False, 'detail': 'Skill not found'}, status=404)
                return
            self._send_json({'ok': True, 'results': results})
            return

        if parsed.path == '/api/fix-link':
            tid = payload.get('topic', '')
            slug = payload.get('skill_slug', '')
            old_url = payload.get('old_url', '')
            action = payload.get('action', '')
            skill_path = RESOURCES_DIR / tid / f'{slug}.json'
            if not skill_path.exists():
                self._send_json({'ok': False, 'detail': 'Skill not found'}, status=404)
                return
            with DATA_LOCK:
                data = json.loads(skill_path.read_text())
                resources = data.get('resources', [])
                if action == 'remove':
                    new_res = [r for r in resources if r.get('url') != old_url]
                    if len(new_res) == len(resources):
                        self._send_json({'ok': False, 'detail': 'URL not found'}, status=404)
                        return
                    data['resources'] = new_res
                elif action == 'replace':
                    new_url = (payload.get('new_url') or '').strip()
                    ok_url, msg = validator.check_url_hygiene(new_url, STATE['existing_urls'], STATE['existing_canonical'])
                    if not ok_url:
                        self._send_json({'ok': False, 'detail': msg}, status=422)
                        return
                    live = validator.verify_live_source(new_url, STATE['existing_canonical'])
                    if not live['verified']:
                        self._send_json({'ok': False, 'detail': live['reason']}, status=422)
                        return
                    found = False
                    for r in resources:
                        if r.get('url') == old_url:
                            r['url'] = new_url
                            found = True
                            break
                    if not found:
                        self._send_json({'ok': False, 'detail': 'URL not found'}, status=404)
                        return
                else:
                    self._send_json({'ok': False, 'detail': 'Unknown action'}, status=400)
                    return
                skill_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
                catalog_builder.build()
                reload_state()
                cat = STATE['catalog_dict']
            self._send_json({'ok': True, 'catalog': cat})
            return

        if not _check_rate_limit(self.client_address[0]):
            self._send_json({'ok': False, 'score': 0, 'checks': [{'label': 'Rate limit', 'passed': False, 'detail': 'Too many requests; wait a minute before trying again'}]}, status=429)
            return

        with DATA_LOCK:
            urls_copy = set(STATE['existing_urls'])
            canons_copy = set(STATE['existing_canonical'])
            topics_copy = STATE['topics_by_id']
            titles_copy = STATE['skill_titles_map']

        result = validator.validate_submission(
            payload,
            urls_copy,
            topics_copy,
            existing_canonical=canons_copy,
            skill_titles_map=titles_copy,
        )
        if parsed.path == '/api/validate':
            self._send_json(result, status=200 if result['ok'] else 422)
            return
        if not result['ok']:
            self._send_json(result, status=422)
            return

        clean = result['sanitized']
        now_iso = datetime.now(timezone.utc).isoformat()
        with DATA_LOCK:
            if clean['url'] in STATE['existing_urls']:
                self._send_json({'ok': False, 'score': 0, 'checks': [{'label': 'Duplicate check', 'passed': False, 'detail': 'URL was just added'}]}, status=409)
                return

            log_data = _load_community_log()
            entry = {
                'id': f'sub-{int(time.time() * 1000)}',
                'timestamp': now_iso,
                'score': result['score'],
                **clean,
            }
            if result['decision'] == 'pending_review':
                entry['status'] = 'pending_review'
                log_data['pending'].insert(0, entry)
                _save_community_log(log_data)
                self._send_json({
                    'ok': True,
                    'decision': 'pending_review',
                    'score': result['score'],
                    'checks': result['checks'],
                    'topic': clean['topic'],
                    'skill_slug': clean['skill_slug'],
                }, status=200)
                return

            slug = _commit_submission(clean)
            entry['skill_slug'] = slug
            entry['status'] = 'approved'
            log_data['recent'].insert(0, entry)
            log_data['recent'] = log_data['recent'][:50]
            _save_community_log(log_data)
            updated_catalog = STATE['catalog_dict']

        self._send_json({
            'ok': True,
            'decision': 'approved',
            'score': result['score'],
            'checks': result['checks'],
            'topic': clean['topic'],
            'skill_slug': slug,
            'catalog': updated_catalog,
        }, status=200)

    def _send_json(self, obj, status=200):
        self._send_bytes(json.dumps(obj).encode('utf-8'), 'application/json; charset=utf-8', status=status)

    def _send_bytes(self, payload, content_type, status=200):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        return


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    with ReusableTCPServer((args.host, args.port), Handler) as httpd:
        print(f'aiskills server listening on http://{args.host}:{args.port}', flush=True)
        httpd.serve_forever()


if __name__ == '__main__':
    main()
