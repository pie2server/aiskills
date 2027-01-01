"""Local web server and refined interactive explorer for the aiskills catalog."""
import argparse
import http.server
import json
import mimetypes
import socketserver
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import catalog as catalog_builder  # noqa: E402
import find_skills  # noqa: E402
import insights  # noqa: E402
import validator  # noqa: E402

ROOT = SCRIPT_DIR.parent
RESOURCES_DIR = ROOT / 'resources'
BROWSE_DIR = ROOT / 'browse'
ASSETS_DIR = ROOT / 'assets'
COMMUNITY_LOG_PATH = SCRIPT_DIR / '.community_log.json'
KEEP_USERNAME_DAYS = 90  # promised in PRIVACY.md

ALLOWED_GUIDES = {
    'readme': ('Overview (README)', ROOT / 'README.md'),
    'contributing': ('Contribution Guide', ROOT / 'CONTRIBUTING.md'),
    'articles': ('Community Guides', ROOT / 'articles' / 'README.md'),
    'template': ('Article Template', ROOT / 'articles' / 'TEMPLATE.md'),
    'privacy': ('Privacy', ROOT / 'PRIVACY.md'),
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
    @font-face {
      font-family: Geist;
      src: url("assets/fonts/geist.woff2") format("woff2");
      font-weight: 100 900;
      font-display: swap;
    }
    :root {
      color-scheme: dark;
      --bg: #080a12;
      --surface: #0e121d;
      --surface-2: #141927;
      --surface-hover: #1a2032;
      --border: rgba(190, 205, 255, 0.1);
      --border-strong: rgba(190, 205, 255, 0.22);
      --text: #eef0f7;
      --muted: #a7afc4;
      --dim: #8a93ab;
      --accent: #ff9d5c;
      --accent-text: #ffc59b;
      --accent-soft: rgba(255, 146, 72, 0.13);
      --accent-border: rgba(255, 157, 92, 0.45);
      --cta: #ff9d5c;
      --cta-text: #1c0d03;
      --green: #4ade9f;
      --green-soft: rgba(52, 211, 153, 0.12);
      --green-border: rgba(74, 222, 159, 0.32);
      --red: #ff8a8a;
      --red-soft: rgba(248, 113, 113, 0.12);
      --red-border: rgba(255, 138, 138, 0.32);
      --amber: #fbc94a;
      --amber-soft: rgba(245, 158, 11, 0.12);
      --lvl-1: #6ee7b7;
      --lvl-2: #8cc8ff;
      --lvl-3: #fcd34d;
      --lvl-4: #f9a8d4;
      --nav-bg: rgba(8, 10, 18, 0.82);
      --sky: linear-gradient(180deg, #05060c 0%, #0a0e1d 55%, #1a1526 100%);
      --rim: 0 -1px 0 #ffe0b8, 0 -3px 12px #ff9a50, 0 -14px 56px rgba(255, 116, 44, 0.55), 0 -56px 170px rgba(255, 92, 44, 0.32);
      --star: #fff3e2;
      --shadow: 0 24px 64px rgba(0, 0, 0, 0.55);
      --nav-h: 56px;
      --radius: 14px;
      --ease: cubic-bezier(0.2, 0.7, 0.2, 1);
      --ease-in-out: cubic-bezier(0.77, 0, 0.175, 1);
    }
    [data-theme="light"] {
      color-scheme: light;
      --bg: #f7f8fc;
      --surface: #ffffff;
      --surface-2: #eff1f7;
      --surface-hover: #e7eaf3;
      --border: rgba(24, 32, 66, 0.12);
      --border-strong: rgba(24, 32, 66, 0.26);
      --text: #141827;
      --muted: #495168;
      --dim: #5f6880;
      --accent: #b9400c;
      --accent-text: #a13709;
      --accent-soft: rgba(234, 88, 12, 0.1);
      --accent-border: rgba(200, 72, 14, 0.42);
      --cta: #b9400c;
      --cta-text: #ffffff;
      --green: #067a55;
      --green-soft: rgba(16, 185, 129, 0.12);
      --green-border: rgba(6, 122, 85, 0.3);
      --red: #c42222;
      --red-soft: rgba(239, 68, 68, 0.09);
      --red-border: rgba(196, 34, 34, 0.3);
      --amber: #94600a;
      --amber-soft: rgba(245, 158, 11, 0.14);
      --lvl-1: #05704e;
      --lvl-2: #0a62a8;
      --lvl-3: #8f5b06;
      --lvl-4: #b01c68;
      --nav-bg: rgba(247, 248, 252, 0.86);
      --sky: linear-gradient(180deg, #c9dafb 0%, #e9e6f4 48%, #ffe3cb 100%);
      --rim: 0 -1px 0 #ffffff, 0 -4px 16px #ffb77d, 0 -18px 70px rgba(255, 150, 82, 0.6), 0 -60px 170px rgba(255, 184, 128, 0.5);
      --star: #ffffff;
      --shadow: 0 24px 64px rgba(24, 32, 66, 0.22);
    }

    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: Geist, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 15px;
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }
    a { color: inherit; text-decoration: none; }
    button, input, select { font-family: inherit; }
    button { touch-action: manipulation; }
    :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
    button:disabled { opacity: 0.55; cursor: progress; }
    .icon { width: 16px; height: 16px; flex-shrink: 0; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
    .icon.solid { fill: currentColor; }
    ::-webkit-scrollbar { width: 8px; height: 8px; }
    ::-webkit-scrollbar-track { background: transparent; }
    ::-webkit-scrollbar-thumb { background: var(--border-strong); border-radius: 999px; }

    .container, .hero-inner, .navbar-inner { max-width: 1320px; margin: 0 auto; padding-inline: 28px; }
    .container { padding-block: 28px 72px; }

    /* Hero: the banner's sunrise, drawn so it stays sharp at any size */
    .hero { position: relative; overflow: hidden; isolation: isolate; background: var(--sky); }
    .hero-sky { position: absolute; inset: 0; z-index: -1; pointer-events: none; }
    .hero-sky::before {
      content: "";
      position: absolute;
      inset: 0;
      opacity: 0.75;
      background-image:
        radial-gradient(1px 1px at 22px 34px, #fff, transparent),
        radial-gradient(1px 1px at 148px 92px, rgba(255, 255, 255, 0.7), transparent),
        radial-gradient(1.4px 1.4px at 236px 28px, #cfdcff, transparent),
        radial-gradient(1px 1px at 300px 142px, rgba(255, 255, 255, 0.55), transparent),
        radial-gradient(1px 1px at 84px 168px, rgba(255, 255, 255, 0.5), transparent);
      background-size: 347px 211px;
    }
    [data-theme="light"] .hero-sky::before { display: none; }
    .horizon {
      position: absolute;
      inset: 0;
      -webkit-mask-image: linear-gradient(90deg, rgba(0, 0, 0, 0.12) 12%, #000 66%);
      mask-image: linear-gradient(90deg, rgba(0, 0, 0, 0.12) 12%, #000 66%);
      animation: dawn 1.5s var(--ease) both;
    }
    .horizon::after {
      content: "";
      position: absolute;
      left: 74%;
      top: calc(100% - 92px);
      width: max(2400px, 210vw);
      aspect-ratio: 1;
      transform: translateX(-50%);
      border-radius: 50%;
      background: var(--bg);
      box-shadow: var(--rim);
    }
    .horizon::before {
      content: "";
      position: absolute;
      left: 74%;
      top: calc(100% - 92px);
      width: 340px;
      height: 340px;
      transform: translate(-50%, -50%);
      background:
        radial-gradient(closest-side, var(--star) 0 1.2%, transparent 3%),
        radial-gradient(50% 0.9% at 50% 50%, var(--star), transparent),
        radial-gradient(0.9% 50% at 50% 50%, var(--star), transparent),
        radial-gradient(closest-side, rgba(255, 176, 112, 0.6), rgba(255, 140, 76, 0.16) 45%, transparent 92%);
      animation: sunrise 1.7s var(--ease) both;
    }
    @keyframes dawn { from { opacity: 0; transform: translateY(36px); } }
    @keyframes sunrise { from { opacity: 0; translate: 0 130px; } }
    @keyframes sunset { to { transform: translate(-50%, 30%); } }
    @supports (animation-timeline: scroll()) {
      .horizon::before {
        animation: sunrise 1.7s var(--ease) both, sunset linear both;
        animation-timeline: auto, scroll(root block);
        animation-range: normal, 0 380px;
      }
    }
    .hero-inner > * { animation: rise 0.7s var(--ease) both; }
    .hero-lead { animation-delay: 70ms; }
    .hero-desc { animation-delay: 140ms; }
    .hero-name { animation-delay: 210ms; }
    @keyframes rise { from { opacity: 0; transform: translateY(14px); } }
    .hero-inner { position: relative; padding-block: 62px 104px; }
    .hero-name { position: absolute; top: 20px; right: 28px; font-size: 14px; font-weight: 600; }
    .hero h1 { margin: 0 0 14px; font-size: clamp(46px, 6.4vw, 82px); font-weight: 650; line-height: 0.98; letter-spacing: -0.05em; }
    .hero-lead { margin: 0 0 10px; max-width: 34em; font-size: clamp(17px, 1.7vw, 21px); line-height: 1.4; letter-spacing: -0.01em; }
    .hero-desc { margin: 0; max-width: 58ch; color: var(--muted); font-size: 14.5px; }

    /* Navigation */
    .navbar { position: sticky; top: 0; z-index: 20; background: var(--nav-bg); backdrop-filter: blur(16px) saturate(1.4); -webkit-backdrop-filter: blur(16px) saturate(1.4); border-bottom: 1px solid var(--border); }
    .navbar-inner { display: flex; align-items: center; gap: 16px; height: var(--nav-h); }
    .stats, .topic-list { position: relative; scrollbar-width: none; }
    .stats::-webkit-scrollbar, .topic-list::-webkit-scrollbar { display: none; }
    .stats { display: flex; flex: 1; min-width: 0; height: 100%; gap: 2px; margin-left: -11px; overflow-x: auto; }
    .tools { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }
    .stat-btn {
      display: inline-flex;
      align-items: center;
      flex-shrink: 0;
      background: none;
      border: 0;
      color: var(--muted);
      font-size: 13.5px;
      font-weight: 500;
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
      cursor: pointer;
      transition: color 0.16s, background-color 0.16s, border-color 0.16s, transform 0.16s var(--ease);
    }
    .stat-btn > span { display: inline-flex; align-items: center; gap: 6px; }
    .stats .stat-btn { padding: 0 11px; }
    .stats::after {
      content: "";
      position: absolute;
      left: 0;
      bottom: 0;
      width: 1px;
      height: 2px;
      background: var(--accent);
      transform-origin: 0 0;
      transform: translateX(var(--mark-x, 0)) scaleX(var(--mark-w, 0));
      pointer-events: none;
    }
    .stats.moves::after { transition: transform 0.24s var(--ease-in-out); }
    .stats .stat-btn:focus-visible { outline-offset: -3px; }
    .stats .stat-btn.active { color: var(--text); }
    .stat-btn:hover { color: var(--text); }
    .tools .stat-btn { height: 34px; padding: 0 11px; border: 1px solid var(--border); border-radius: 9px; }
    .tools .stat-btn:hover { background: var(--surface-2); border-color: var(--border-strong); }
    .cta-btn {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      min-height: 34px;
      padding: 6px 14px;
      border: 0;
      border-radius: 9px;
      background: var(--cta);
      color: var(--cta-text);
      font-size: 13.5px;
      font-weight: 600;
      cursor: pointer;
      transition: filter 0.16s, transform 0.16s var(--ease);
    }
    .cta-btn:hover { filter: brightness(1.1); }
    .cta-btn:active, .mini-btn:active, .icon-btn:active, .load-more:active, .tools .stat-btn:active, .skill-tab:active, .filter-pill:active { transform: scale(0.97); }
    button.dir-card:active, .tree-node:active { transform: scale(0.985); }
    @media (hover: hover) and (pointer: fine) {
      button.dir-card:hover:not(:active), .tree-node:hover:not(:active) { transform: translateY(-2px); }
    }

    /* The new theme spreads out from its button */
    ::view-transition-old(root) { animation: none; }
    ::view-transition-new(root) { animation: spread 0.5s var(--ease-in-out); mix-blend-mode: normal; }
    @keyframes spread { from { clip-path: circle(0 at var(--tap-x) var(--tap-y)); } to { clip-path: circle(150vmax at var(--tap-x) var(--tap-y)); } }

    /* Layout */
    .layout { display: grid; grid-template-columns: 232px minmax(0, 1fr); gap: 44px; align-items: start; }
    #main-panel { min-width: 0; scroll-margin-top: calc(var(--nav-h) + 20px); }
    .sidebar { position: sticky; top: calc(var(--nav-h) + 20px); max-height: calc(100vh - var(--nav-h) - 40px); overflow-y: auto; margin-left: -12px; padding: 3px; scrollbar-width: thin; }
    .sidebar-header { display: flex; align-items: center; justify-content: space-between; padding: 0 6px 8px 12px; }
    .sidebar-title { font-size: 14px; font-weight: 600; }
    .sidebar-reset { background: none; border: 0; color: var(--accent); font-size: 13px; font-weight: 500; cursor: pointer; padding: 5px 6px; border-radius: 6px; }
    .sidebar-reset:hover { background: var(--accent-soft); }
    .topic-list { display: flex; flex-direction: column; gap: 1px; }
    .topic-btn {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      width: 100%;
      min-height: 36px;
      padding: 7px 12px;
      text-align: left;
      background: none;
      border: 0;
      border-radius: 9px;
      color: var(--muted);
      font-size: 14px;
      cursor: pointer;
      transition: color 0.14s, background-color 0.14s;
    }
    .topic-btn:hover { background: var(--surface-2); color: var(--text); }
    .topic-btn.active { background: var(--accent-soft); color: var(--accent-text); font-weight: 600; }
    .topic-count { font-size: 12.5px; color: var(--dim); font-variant-numeric: tabular-nums; white-space: nowrap; }
    .topic-btn.active .topic-count { color: inherit; }

    /* View header */
    .header-row { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 16px; margin-bottom: 16px; }
    .view-title { margin: 0; font-size: clamp(24px, 2.6vw, 32px); font-weight: 620; line-height: 1.15; letter-spacing: -0.03em; text-wrap: balance; }
    .header-right { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
    .view-subtitle { font-size: 13.5px; color: var(--muted); font-variant-numeric: tabular-nums; }
    .progress-chip { display: inline-flex; align-items: center; gap: 8px; font-size: 12.5px; font-weight: 500; color: var(--green); background: var(--green-soft); padding: 4px 10px; border-radius: 999px; font-variant-numeric: tabular-nums; }

    .skill-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 18px; }
    .skill-tabs:empty, .filter-row:empty { display: none; }
    .skill-tab, .filter-pill {
      min-height: 34px;
      padding: 6px 12px;
      border: 1px solid var(--border);
      border-radius: 9px;
      background: none;
      color: var(--muted);
      font-size: 13.5px;
      font-weight: 500;
      font-variant-numeric: tabular-nums;
      cursor: pointer;
      transition: color 0.14s, background-color 0.14s, border-color 0.14s, transform 0.16s var(--ease);
    }
    .skill-tab:hover, .filter-pill:hover { color: var(--text); border-color: var(--border-strong); background: var(--surface-2); }
    .skill-tab.active { background: var(--text); border-color: var(--text); color: var(--bg); }
    .filter-pill { min-height: 30px; padding: 4px 11px; border-radius: 999px; font-size: 13px; }
    .filter-pill.active { background: var(--accent-soft); border-color: var(--accent-border); color: var(--accent-text); }
    .filter-row { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; align-items: center; }
    #content-area { margin-top: 18px; }

    /* Search and fields */
    .controls { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; align-items: center; }
    .search-wrap { position: relative; flex: 1; min-width: 200px; }
    .search-input, .field input, .field select, .note-editor input {
      width: 100%;
      min-height: 40px;
      padding: 8px 12px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      color: var(--text);
      font-size: 14px;
      outline: none;
      transition: border-color 0.16s, box-shadow 0.16s;
    }
    .search-wrap .search-input { min-height: 46px; padding: 10px 44px 10px 16px; border-radius: 12px; font-size: 15px; }
    .search-input::placeholder, .field input::placeholder, .note-editor input::placeholder { color: var(--dim); opacity: 1; }
    .search-input:focus, .field input:focus, .field select:focus, .note-editor input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
    .kbd-hint { position: absolute; right: 12px; top: 50%; transform: translateY(-50%); font-size: 12px; color: var(--dim); border: 1px solid var(--border); border-radius: 6px; padding: 1px 8px; pointer-events: none; }
    .search-input:focus + .kbd-hint { opacity: 0; }
    .mini-btn {
      min-height: 34px;
      padding: 6px 13px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 9px;
      color: var(--text);
      font-size: 13.5px;
      font-weight: 500;
      cursor: pointer;
      transition: background-color 0.14s, border-color 0.14s, transform 0.16s var(--ease);
    }
    .controls > .mini-btn { min-height: 46px; padding-inline: 18px; border-radius: 12px; }
    .mini-btn:hover { border-color: var(--border-strong); background: var(--surface-hover); }
    .mini-btn.approve { color: var(--green); border-color: var(--green-border); background: var(--green-soft); }
    .mini-btn.reject { color: var(--red); border-color: var(--red-border); background: var(--red-soft); }

    /* Link list */
    .resource-list { margin-inline: -12px; border-top: 1px solid var(--border); }
    .resource-item { display: flex; justify-content: space-between; align-items: flex-start; gap: 20px; padding: 14px 12px; border-bottom: 1px solid var(--border); transition: background-color 0.14s; }
    .resource-item:hover { background: var(--surface); }
    .resource-left { display: flex; align-items: flex-start; gap: 12px; min-width: 0; flex: 1; }
    .resource-link { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 3px; padding-top: 3px; }
    .resource-title { font-size: 15.5px; font-weight: 500; line-height: 1.4; letter-spacing: -0.006em; overflow-wrap: anywhere; transition: color 0.14s; }
    .resource-link a:hover .resource-title { color: var(--accent); }
    .resource-item.is-done .resource-title { color: var(--dim); text-decoration: line-through; text-decoration-color: var(--border-strong); }
    .resource-sub { font-size: 13px; color: var(--dim); display: flex; flex-wrap: wrap; gap: 2px 7px; align-items: center; }
    .resource-meta { display: flex; gap: 6px; flex-shrink: 0; align-items: center; }
    .icon-btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 32px;
      height: 32px;
      flex-shrink: 0;
      background: none;
      border: 0;
      border-radius: 9px;
      color: var(--dim);
      cursor: pointer;
      transition: color 0.14s, background-color 0.14s, transform 0.16s var(--ease);
    }
    .icon-btn:hover { color: var(--text); background: var(--surface-hover); }
    .icon-btn.done-active { color: var(--green); background: var(--green-soft); }
    .icon-btn.save-active { color: var(--accent); }
    .resource-meta .icon-btn:first-of-type { margin-left: 4px; }

    .badge { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 500; line-height: 1.4; padding: 2px 9px; border-radius: 999px; border: 1px solid var(--border); color: var(--muted); white-space: nowrap; vertical-align: middle; }
    .badge.lvl-1 { color: var(--lvl-1); }
    .badge.lvl-2 { color: var(--lvl-2); }
    .badge.lvl-3 { color: var(--lvl-3); }
    .badge.lvl-4 { color: var(--lvl-4); }
    .badge[class*="lvl-"] { border-color: color-mix(in srgb, currentColor 30%, transparent); background: color-mix(in srgb, currentColor 9%, transparent); }
    .badge.type-tag { border-color: transparent; padding-inline: 4px; }
    .badge.pending-tag { color: var(--amber); background: var(--amber-soft); }
    /* Four bars fill with the level, so difficulty does not depend on color alone. */
    .badge.level::before {
      content: "";
      width: 14px;
      height: 9px;
      background: linear-gradient(90deg, currentColor calc(var(--n) * 4px), color-mix(in srgb, currentColor 28%, transparent) 0);
      -webkit-mask: repeating-linear-gradient(90deg, #000 0 2px, transparent 2px 4px);
      mask: repeating-linear-gradient(90deg, #000 0 2px, transparent 2px 4px);
    }

    .like-btn { background: none; border: 0; color: var(--accent); cursor: pointer; font: inherit; padding: 2px 0; }
    .like-btn:hover { text-decoration: underline; text-underline-offset: 3px; }
    .like-list { margin: 8px 0 2px; padding-left: 18px; font-size: 13.5px; line-height: 1.75; }
    .like-list a { color: var(--text); }
    .note-box { margin-top: 6px; padding: 7px 11px; border-radius: 9px; background: var(--accent-soft); font-size: 13px; overflow-wrap: anywhere; }
    .note-editor { display: flex; gap: 6px; margin-top: 8px; align-items: center; flex-wrap: wrap; }
    .note-editor input { flex: 1; width: auto; min-width: 180px; min-height: 34px; font-size: 13.5px; }
    .like-list, .note-box, .note-editor { transition: opacity 0.18s var(--ease), transform 0.18s var(--ease); }
    @starting-style { .like-list, .note-box, .note-editor { opacity: 0; transform: translateY(-6px); } }
    .load-more { margin-top: 20px; width: 100%; min-height: 46px; border-radius: 12px; background: var(--surface-2); border: 1px solid var(--border); color: var(--text); cursor: pointer; font-size: 14px; font-weight: 600; transition: background-color 0.14s, border-color 0.14s, transform 0.16s var(--ease); }
    .load-more:hover { background: var(--surface-hover); border-color: var(--border-strong); }
    .empty-state { padding: 52px 20px; text-align: center; color: var(--muted); border: 1px dashed var(--border-strong); border-radius: var(--radius); text-wrap: balance; }

    /* Cards */
    .directory-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 250px), 1fr)); gap: 12px; }
    .dir-card {
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 8px;
      padding: 17px 18px;
      text-align: left;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      color: var(--text);
      cursor: pointer;
      transition: border-color 0.16s, background-color 0.16s, transform 0.2s var(--ease);
    }
    button.dir-card:hover { border-color: var(--accent-border); background: var(--surface-2); }
    .dir-card-kicker { font-size: 12.5px; color: var(--accent); font-weight: 500; }
    .dir-card-title { font-size: 16px; font-weight: 600; line-height: 1.3; letter-spacing: -0.012em; overflow-wrap: anywhere; }
    .dir-card-meta { font-size: 13px; color: var(--muted); font-variant-numeric: tabular-nums; }
    .plugin-head { margin: 34px 0 12px; }
    .plugin-head h3 { margin: 0 0 4px; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 18px; font-weight: 600; letter-spacing: -0.015em; overflow-wrap: anywhere; }
    .find-form { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 6px; }
    .find-form .search-input { flex: 1 1 240px; width: auto; }
    .find-form .mini-btn { min-height: 40px; }
    .show-repo { margin-top: 12px; }
    .source-link { color: var(--accent); font-size: 12.5px; overflow-wrap: anywhere; }
    .source-link:hover { text-decoration: underline; text-underline-offset: 3px; }
    .skill-note { color: var(--muted); font-size: 13.5px; line-height: 1.5; max-width: 80ch; overflow-wrap: anywhere; }
    .dup-group { cursor: default; gap: 12px; margin-top: 12px; align-items: stretch; }
    .dup-group > .mini-btn { align-self: flex-start; }
    .dup-row { display: flex; gap: 12px; justify-content: space-between; align-items: center; }
    .dup-row .mini-btn { flex-shrink: 0; }
    .triage-card, .week-card, .roadmap-controls, .tree-topic-row, .doc-prose { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); }
    .triage-card { padding: 22px; display: flex; flex-direction: column; gap: 12px; }

    /* Skill tree */
    .tree-section { margin-bottom: 36px; }
    .tree-cat-title { margin: 0 0 12px; font-size: 18px; font-weight: 600; letter-spacing: -0.015em; }
    .tree-topic-row { padding: 18px; margin-bottom: 12px; }
    .tree-topic-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 12px; font-size: 15px; font-weight: 600; }
    .tree-chain { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
    .tree-node { min-width: 165px; max-width: 240px; padding: 10px 13px; text-align: left; background: var(--surface-2); border: 1px solid transparent; border-radius: 11px; color: var(--text); cursor: pointer; transition: border-color 0.14s, background-color 0.14s, transform 0.2s var(--ease); }
    .tree-node:hover { border-color: var(--accent-border); background: var(--surface-hover); }
    .tree-node-slug { font-size: 12px; font-weight: 500; color: var(--accent); }
    .tree-node-name { font-size: 13.5px; font-weight: 600; margin: 2px 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .tree-node-meta { font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
    .tree-arrow { color: var(--dim); font-size: 14px; user-select: none; }
    .mini-progress { width: 100%; height: 4px; margin-top: 7px; border-radius: 999px; background: var(--border); overflow: hidden; }
    .mini-progress-fill { height: 100%; background: var(--green); border-radius: 999px; }

    /* Roadmap */
    .roadmap-controls { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; padding: 18px; margin-bottom: 18px; }
    .week-card { padding: 18px; margin-bottom: 12px; }
    .week-card .resource-item:last-child { border-bottom: 0; }
    .week-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; gap: 10px; flex-wrap: wrap; }
    .week-badge { font-size: 12.5px; font-weight: 600; color: var(--accent-text); background: var(--accent-soft); padding: 3px 10px; border-radius: 999px; }

    /* Guides */
    .doc-prose { padding: clamp(18px, 3vw, 34px); color: var(--muted); font-size: 15px; line-height: 1.7; overflow-wrap: anywhere; }
    .doc-prose > p, .doc-prose > ul, .doc-prose > ol { max-width: 76ch; }
    .doc-prose h1, .doc-prose h2, .doc-prose h3 { color: var(--text); margin: 26px 0 8px; line-height: 1.25; letter-spacing: -0.02em; }
    .doc-prose h1:first-child, .doc-prose h2:first-child { margin-top: 0; }
    .doc-prose img { max-width: 100%; height: auto; }
    .doc-prose code { background: var(--surface-2); padding: 2px 6px; border-radius: 5px; color: var(--accent-text); font-size: 13px; }
    .doc-prose pre { background: var(--bg); border: 1px solid var(--border); padding: 14px; border-radius: 10px; overflow-x: auto; color: var(--text); }
    .doc-prose pre code { background: none; padding: 0; color: inherit; }
    .doc-prose a { color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }
    .doc-prose ul, .doc-prose ol { padding-left: 20px; }
    .doc-prose table { display: block; width: 100%; overflow-x: auto; border-collapse: collapse; margin: 14px 0; font-size: 13.5px; overflow-wrap: normal; }
    .doc-prose th, .doc-prose td { border: 1px solid var(--border); padding: 8px 11px; text-align: left; }
    .doc-prose th { background: var(--surface-2); color: var(--text); font-weight: 600; }

    /* Dialogs */
    .modal-backdrop { position: fixed; inset: 0; z-index: 100; display: none; align-items: center; justify-content: center; padding: 18px; background: rgba(4, 6, 12, 0.66); backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px); }
    .modal-backdrop.open { display: flex; }
    .modal-backdrop:not(.open) { pointer-events: none; }
    #submit-modal { opacity: 0; transition: opacity 0.18s var(--ease), display 0.18s allow-discrete; }
    #submit-modal.open { opacity: 1; }
    #submit-modal .modal { transform: translateY(10px) scale(0.98); transition: transform 0.22s var(--ease); }
    #submit-modal.open .modal { transform: none; }
    @starting-style {
      #submit-modal.open { opacity: 0; }
      #submit-modal.open .modal { transform: translateY(10px) scale(0.98); }
    }
    .modal { width: 100%; max-width: 620px; max-height: 92vh; overflow-y: auto; padding: 24px; background: var(--surface); border: 1px solid var(--border-strong); border-radius: 18px; box-shadow: var(--shadow); }
    .palette-modal { max-width: 580px; padding: 12px; align-self: flex-start; margin-top: 8vh; }
    .palette-modal .search-input { min-height: 46px; font-size: 15px; }
    .palette-list { margin-top: 8px; max-height: 380px; overflow-y: auto; display: flex; flex-direction: column; gap: 2px; }
    .palette-item { display: flex; justify-content: space-between; align-items: center; gap: 10px; width: 100%; min-height: 40px; padding: 8px 12px; text-align: left; background: none; border: 0; border-radius: 9px; color: var(--text); font-size: 14px; cursor: pointer; }
    .palette-item:hover, .palette-item.selected { background: var(--accent-soft); color: var(--accent-text); }
    .modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
    .modal-head h3 { margin: 0; font-size: 20px; font-weight: 600; letter-spacing: -0.02em; }
    .mode-switch { display: grid; grid-template-columns: 1fr 1fr; gap: 4px; padding: 4px; margin-bottom: 18px; background: var(--surface-2); border-radius: 12px; }
    .mode-tab { min-height: 36px; padding: 6px 8px; background: none; border: 0; border-radius: 9px; color: var(--muted); font-size: 13.5px; font-weight: 600; cursor: pointer; }
    .mode-tab.active { background: var(--surface); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.25); }
    #contributor-note { margin: -4px 0 0; }
    .site-footer { max-width: 1320px; margin: 0 auto; padding: 20px 28px 32px; border-top: 1px solid var(--border); color: var(--muted); font-size: 13.5px; }
    .site-footer a { display: inline-block; padding: 6px 0; }
    .site-footer a:hover { color: var(--text); text-decoration: underline; text-underline-offset: 3px; }
    .form-grid { display: flex; flex-direction: column; gap: 14px; }
    .form-row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
    .field label { display: block; font-size: 13px; font-weight: 500; color: var(--muted); margin-bottom: 6px; }
    .hp-field { position: absolute; left: -9999px; opacity: 0; height: 0; width: 0; }
    .verify-box { display: none; padding: 14px 16px; font-size: 13.5px; background: var(--bg); border: 1px solid var(--border); border-radius: 12px; }
    .verify-box.visible { display: block; }
    .verify-score { display: flex; justify-content: space-between; align-items: center; font-weight: 600; margin-bottom: 8px; padding-bottom: 8px; border-bottom: 1px solid var(--border); }
    .check-line { display: flex; gap: 8px; align-items: flex-start; margin: 6px 0; font-size: 13px; }
    .check-pass { color: var(--green); font-weight: 700; }
    .check-fail { color: var(--red); font-weight: 700; }
    .modal-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 8px; flex-wrap: wrap; }

    @media (max-width: 1180px) {
      .stats { -webkit-mask-image: linear-gradient(90deg, #000 calc(100% - 36px), transparent); mask-image: linear-gradient(90deg, #000 calc(100% - 36px), transparent); padding-right: 30px; }
    }
    @media (max-width: 920px) {
      .layout { grid-template-columns: minmax(0, 1fr); gap: 24px; }
      .sidebar { position: static; max-height: none; margin: 0 -20px; padding: 0; overflow: visible; }
      .sidebar-header { padding-inline: 20px; }
      .topic-list { flex-direction: row; gap: 6px; overflow-x: auto; padding: 3px 20px; }
      .topic-btn { width: auto; flex-shrink: 0; min-height: 40px; border: 1px solid var(--border); white-space: nowrap; }
      .topic-btn.active { border-color: var(--accent-border); }
    }
    @media (max-width: 720px) {
      .container, .hero-inner, .navbar-inner { padding-inline: 20px; }
      .container { padding-top: 20px; }
      .hero-inner { padding-block: 64px 96px; }
      .hero-name { right: 20px; }
      .horizon { -webkit-mask-image: none; mask-image: none; }
      .horizon::before, .horizon::after { top: calc(100% - 60px); }
      .horizon::before { width: 150px; height: 150px; }
      /* The menu stays in view; the tools below it scroll away. */
      .navbar, .navbar-inner { display: contents; }
      .stats { position: sticky; top: 0; z-index: 20; height: 50px; margin: 0; padding-inline: 9px 30px; background: var(--bg); border-bottom: 1px solid var(--border); -webkit-mask-image: none; mask-image: none; }
      .tools { padding: 14px 20px 0; }
      .tools .stat-btn, .tools .cta-btn { min-height: 40px; }
      .tools .cta-btn { margin-left: auto; }
      .resource-item { flex-direction: column; gap: 6px; }
      .resource-left { width: 100%; }
      .resource-meta { width: 100%; padding-left: 44px; }
      .resource-meta .icon-btn:first-of-type { margin-left: auto; }
      .icon-btn { width: 40px; height: 40px; }
      .resource-left > .icon-btn { margin: -4px -4px 0; }
      .skill-tab, .filter-pill, .mini-btn { min-height: 38px; }
      .form-row-2 { grid-template-columns: 1fr; }
    }
    @media (prefers-reduced-motion: reduce) {
      html { scroll-behavior: auto; }
      /* No movement; short color and opacity changes stay. */
      *, *::before, *::after { animation: none !important; transition-property: color, background-color, border-color, opacity !important; }
      button:hover, button:active { transform: none !important; }
    }
  </style>
</head>
<body>
  <header class="hero">
    <div class="hero-sky" aria-hidden="true"><div class="horizon"></div></div>
    <div class="hero-inner">
      <span class="hero-name">Made By Gunadatt Settipalli</span>
      <h1>aiskills</h1>
      <p class="hero-lead">Explore nearly 50,000 AI resources across 76 skills. Start with the basics or pick a project.</p>
      <p class="hero-desc">A free learning roadmap for AI. Browse tutorials, courses, research papers, and GitHub projects by skill and difficulty.</p>
    </div>
  </header>
  <div class="navbar">
    <div class="navbar-inner">
      <nav class="stats" id="global-stats" aria-label="Main"></nav>
      <div class="tools" id="global-tools"></div>
    </div>
  </div>

  <div class="container">
    <main class="layout">
      <aside class="sidebar">
        <div class="sidebar-header">
          <span class="sidebar-title">Topics</span>
          <button type="button" class="sidebar-reset" id="btn-all-topics">All topics</button>
        </div>
        <div class="topic-list" id="topic-list"></div>
      </aside>

      <section id="main-panel">
        <div class="header-row">
          <h2 class="view-title" id="view-title">Loading…</h2>
          <div class="header-right" id="header-right">
            <span class="progress-chip" id="skill-progress" style="display:none;"></span>
            <span class="view-subtitle" id="result-count"></span>
          </div>
        </div>

        <div class="skill-tabs" id="skill-tabs"></div>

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
  <footer class="site-footer"><a href="#privacy">Privacy</a></footer>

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
        <button type="button" class="icon-btn" id="btn-close-modal" aria-label="Close"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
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
            <input id="sub-contributor" type="text" placeholder="@octocat" maxlength="40" aria-describedby="contributor-note" />
          </div>
        </div>
        <p class="skill-note" id="contributor-note">If you add your GitHub handle, we check it with GitHub and show it publicly next to your link. Leave it blank to stay anonymous. <a class="source-link" href="#privacy" id="submit-privacy">Privacy</a></p>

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

  <script src="assets/search.js"></script>
  <script>
    const LEVEL_LABELS = { 1: 'Beginner', 2: 'Intermediate', 3: 'Advanced', 4: 'Expert' };
    const STORAGE_SAVED = 'aiskills_saved_v1';
    const STORAGE_DONE = 'aiskills_done_v1';
    const STORAGE_DONE_META = 'aiskills_done_meta_v1';
    const STORAGE_NOTES = 'aiskills_notes_v1';
    const STORAGE_NOT_DUPLICATE = 'aiskills_not_duplicate_v1';
    const STORAGE_THEME = 'aiskills_theme_v1';
    const STATIC_MODE = Boolean(window.__STATIC_MODE__);

    let catalog = null;
    let viewMode = 'skill'; // 'topics' | 'skills' | 'tree' | 'roadmap' | 'guides' | 'community' | 'claude' | 'next' | 'global' | 'saved' | 'skill'
    let activeTopic = null;
    let activeSkill = null;
    let activeLevel = 'all';
    let activeType = 'all';
    let allResources = [];
    let filteredResources = [];
    let catalogSearch = null; // promise of { items, engine } for the whole catalog
    let globalMatches = null;
    let skillEngine = null;
    let claudeSkills = {}; // loaded lists: mine, github
    let claudeSource = 'mine'; // or github, or one app's GitHub skills: claude, codex, antigravity
    let claudePlugin = 'all';
    let visibleLimit = 60;
    let searchTimer = null;
    let submitMode = 'skill';
    let communityTab = 'feed';
    let triageState = { topic: '', slug: '', items: [], index: 0, totalUnrated: 0 };

    let savedMap = loadJsonStore(STORAGE_SAVED);
    let doneMap = loadJsonStore(STORAGE_DONE);
    let doneMetaMap = loadJsonStore(STORAGE_DONE_META);
    let notesMap = loadJsonStore(STORAGE_NOTES);

    const ICONS = {
      circle: '<circle cx="12" cy="12" r="8.5"/>',
      check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
      star: '<path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z"/>',
      pencil: '<path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19z"/>',
      sun: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6L7 7M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/>',
      moon: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
    };
    function icon(name, solid) {
      return `<svg class="icon${solid ? ' solid' : ''}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;
    }
    function themeLabel(theme) {
      return theme === 'light' ? `${icon('moon')} Dark` : `${icon('sun')} Light`;
    }

    function applyTheme(theme, save = false) {
      document.documentElement.setAttribute('data-theme', theme);
      if (save) try { localStorage.setItem(STORAGE_THEME, theme); } catch (_) {}
      const btn = document.getElementById('stat-theme');
      if (btn) btn.querySelector('span').innerHTML = themeLabel(theme);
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
      if (h === 'privacy') return showGuidesView(false, 'privacy');
      if (h === 'community') return showCommunityView(false);
      if (h === 'next') return showLearnNext(false);
      if (h === 'claude-skills') return showClaudeSkills(false);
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
        <button type="button" class="stat-btn" id="stat-topics"><span>${catalog.topics.length} topics</span></button>
        <button type="button" class="stat-btn" id="stat-skills"><span>${catalog.skill_count} skills</span></button>
        <button type="button" class="stat-btn" id="stat-resources"><span>${catalog.resource_count.toLocaleString()} resources</span></button>
        <button type="button" class="stat-btn" id="stat-tree"><span>Skill Tree</span></button>
        <button type="button" class="stat-btn" id="stat-roadmap"><span>Roadmap</span></button>
        <button type="button" class="stat-btn" id="stat-next"><span>Learn Next</span></button>
        <button type="button" class="stat-btn" id="stat-guides"><span>Guides</span></button>
        <button type="button" class="stat-btn" id="stat-claude"><span>AI Skills</span></button>
        ${STATIC_MODE ? '' : '<button type="button" class="stat-btn" id="stat-community"><span>Community</span></button>'}
        <button type="button" class="stat-btn" id="stat-saved"><span>Saved (${savedCount})</span></button>
      `;
      document.getElementById('global-tools').innerHTML = `
        <button type="button" class="stat-btn" id="stat-palette" title="Command Palette (⌘K / Ctrl+K)"><span>⌘K</span></button>
        <button type="button" class="stat-btn" id="stat-theme" title="Toggle Light / Dark theme"><span>${themeLabel(curTheme)}</span></button>
        ${STATIC_MODE ? '' : '<button type="button" class="cta-btn" id="btn-open-submit">+ Add Skill</button>'}
      `;
      document.getElementById('stat-topics').onclick = () => showAllTopics(true);
      document.getElementById('stat-skills').onclick = () => showAllSkills(true);
      document.getElementById('stat-resources').onclick = () => showGlobalResources(true);
      document.getElementById('stat-tree').onclick = () => showSkillTree(true);
      document.getElementById('stat-roadmap').onclick = () => showRoadmapBuilder(true);
      document.getElementById('stat-guides').onclick = () => showGuidesView(true);
      document.getElementById('stat-next').onclick = () => showLearnNext(true);
      document.getElementById('stat-claude').onclick = () => showClaudeSkills(true);
      if (!STATIC_MODE) {
        document.getElementById('stat-community').onclick = () => showCommunityView(true);
        document.getElementById('btn-open-submit').onclick = openSubmitModal;
      }
      document.getElementById('stat-saved').onclick = () => showSavedView(true);
      document.getElementById('stat-palette').onclick = openPalette;
      document.getElementById('stat-theme').onclick = (e) => {
        const root = document.documentElement;
        const next = (root.getAttribute('data-theme') || 'dark') === 'dark' ? 'light' : 'dark';
        if (!document.startViewTransition || calmMotion.matches) { applyTheme(next, true); return; }
        const box = e.currentTarget.getBoundingClientRect();
        root.style.setProperty('--tap-x', `${box.left + box.width / 2}px`);
        root.style.setProperty('--tap-y', `${box.top + box.height / 2}px`);
        document.startViewTransition(() => applyTheme(next, true));
      };
      updateStatButtons();
    }

    const calmMotion = matchMedia('(prefers-reduced-motion: reduce)');
    const EASE = 'cubic-bezier(0.2, 0.7, 0.2, 1)';

    function pop(el) {
      if (!calmMotion.matches) el.animate([{ transform: 'scale(0.6)' }, { transform: 'scale(1.18)', offset: 0.55 }, { transform: 'none' }], { duration: 280, easing: EASE });
    }

    // When another page opens, its first rows arrive one after another. Searching and filtering stay instant.
    let shownView = '';
    new MutationObserver(() => {
      const area = document.getElementById('content-area');
      const first = area.firstElementChild;
      if (!first || (first.classList.contains('empty-state') && first.textContent.endsWith('…'))) return; // still loading
      const view = [viewMode, activeTopic, activeSkill, communityTab, claudeSource, claudePlugin].join('/');
      if (view === shownView) return;
      shownView = view;
      const calm = calmMotion.matches;
      [...area.querySelectorAll('.resource-item, .dir-card, .tree-topic-row, .week-card, .doc-prose, .empty-state')].slice(0, 12).forEach((el, i) => {
        el.animate([calm ? { opacity: 0 } : { opacity: 0, transform: 'translateY(10px)' }, {}], { duration: 260, delay: calm ? 0 : i * 30, easing: EASE, fill: 'backwards' });
      });
    }).observe(document.getElementById('content-area'), { childList: true });

    // The underline slides to the open page.
    function moveMark() {
      const nav = document.getElementById('global-stats');
      const el = nav.querySelector('.active');
      nav.style.setProperty('--mark-x', `${el ? el.offsetLeft + 11 : 0}px`);
      nav.style.setProperty('--mark-w', el ? el.offsetWidth - 22 : 0);
      requestAnimationFrame(() => nav.classList.toggle('moves', Boolean(el)));
    }
    document.fonts.ready.then(moveMark);

    // On narrow screens the menu and topics scroll sideways, so bring the open one into view.
    function centerActive(strip) {
      const el = strip.querySelector('.active');
      if (el) strip.scrollLeft = el.offsetLeft - (strip.clientWidth - el.offsetWidth) / 2;
    }

    // The menu stays on screen while scrolling, so a new view must start from its top.
    document.addEventListener('click', (e) => {
      const panel = document.getElementById('main-panel');
      if (e.target.closest('.stats .stat-btn, .topic-btn') && panel.getBoundingClientRect().top < 0) panel.scrollIntoView({ behavior: 'instant' });
    });

    function updateStatButtons() {
      const map = {
        topics: document.getElementById('stat-topics'),
        skills: document.getElementById('stat-skills'),
        global: document.getElementById('stat-resources'),
        tree: document.getElementById('stat-tree'),
        roadmap: document.getElementById('stat-roadmap'),
        guides: document.getElementById('stat-guides'),
        community: document.getElementById('stat-community'),
        claude: document.getElementById('stat-claude'),
        next: document.getElementById('stat-next'),
        saved: document.getElementById('stat-saved'),
      };
      Object.entries(map).forEach(([mode, el]) => {
        if (el) el.classList.toggle('active', viewMode === mode);
      });
      centerActive(document.getElementById('global-stats'));
      moveMark();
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
      centerActive(list);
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
      setHash(docKey === 'privacy' ? 'privacy' : 'guides');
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
        ['privacy', 'Privacy'],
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
      if (docKey === 'privacy') showPrivacyControls(area);
      area.innerHTML = '<div class="empty-state">Loading guide…</div>';
      const data = await fetchJson(`/api/guide?doc=${encodeURIComponent(docKey)}`, `api/guide_${docKey}.json`);
      area.innerHTML = `<div class="doc-prose">${renderMarkdown(data.markdown || '')}</div>`;
      area.querySelectorAll('[data-guide-doc]').forEach(el => {
        el.onclick = (e) => { e.preventDefault(); showGuidesView(false, el.dataset.guideDoc); };
      });
    }

    /* Download or delete everything this page keeps in the browser */
    function showPrivacyControls(area) {
      const bar = document.createElement('div');
      bar.id = 'saved-actions-bar';
      bar.className = 'filter-row';
      bar.innerHTML = `
        <button type="button" class="mini-btn" id="btn-my-data">Download my data</button>
        <button type="button" class="mini-btn reject" id="btn-forget-me">Delete my data</button>
        <span class="skill-note" id="privacy-status" role="status"></span>
      `;
      area.parentElement.insertBefore(bar, area);
      const status = document.getElementById('privacy-status');
      document.getElementById('btn-my-data').onclick = () => {
        let theme = null;
        try { theme = localStorage.getItem(STORAGE_THEME); } catch (_) {}
        // Same names as Saved → Export JSON, so Import JSON can read this file too.
        const mine = { saved: savedMap, completed: doneMap, done_meta: doneMetaMap, notes: notesMap, not_duplicates: loadJsonStore(STORAGE_NOT_DUPLICATE), theme };
        downloadBlob(JSON.stringify(mine, null, 2), 'aiskills-my-data.json', 'application/json');
        status.textContent = 'Your data was downloaded.';
      };
      const forget = document.getElementById('btn-forget-me');
      forget.onclick = () => {
        if (!forget.dataset.sure) {
          forget.dataset.sure = '1';
          forget.textContent = 'Yes, delete it all';
          status.textContent = 'This deletes your saved links, progress, notes and settings in this browser. It cannot be undone.';
          return;
        }
        try {
          Object.keys(localStorage).filter(k => k.startsWith('aiskills_')).forEach(k => localStorage.removeItem(k));
        } catch (_) {
          status.textContent = 'The browser did not allow this. Clear this site’s data in your browser settings.';
          return;
        }
        savedMap = {}; doneMap = {}; doneMetaMap = {}; notesMap = {};
        applyTheme('dark');
        renderGlobalStats();
        renderTopicsSidebar();
        delete forget.dataset.sure;
        forget.textContent = 'Delete my data';
        status.textContent = 'Deleted. This browser no longer holds any aiskills data.';
      };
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
        ['duplicates', 'Possible Duplicates'],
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
      if (communityTab === 'duplicates') return renderDuplicates();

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
                if (r.ok && d.catalog) { catalog = d.catalog; catalogSearch = null; renderGlobalStats(); row.remove(); }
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

    async function renderDuplicates() {
      const area = document.getElementById('content-area');
      const countEl = document.getElementById('result-count');
      countEl.textContent = '';
      area.innerHTML = '<div class="empty-state">Looking for links with the same title…</div>';
      const keep = loadJsonStore(STORAGE_NOT_DUPLICATE);
      const keyOf = (group) => group.map(i => i.url).sort().join(' ');
      let groups = (await fetchJson('/api/duplicates')).filter(g => !keep[keyOf(g)]);
      if (viewMode !== 'community' || communityTab !== 'duplicates') return;
      const showCount = () => { countEl.textContent = `${groups.length} group${groups.length === 1 ? '' : 's'} to review`; };
      const finish = (group, box) => {
        groups = groups.filter(g => g !== group);
        box.remove();
        showCount();
        if (!groups.length) area.innerHTML = '<div class="empty-state">No possible duplicates left to review.</div>';
      };
      area.innerHTML = groups.length ? '<p class="skill-note">These links share a title. Open them to compare, then remove the extra one or keep them all.</p>' : '<div class="empty-state">No possible duplicates found.</div>';
      showCount();
      for (const group of groups) {
        const box = document.createElement('div');
        box.className = 'dir-card dup-group';
        box.innerHTML = `<div class="dir-card-title">${escapeHtml(group[0].title)}</div>`;
        for (const item of [...group]) {
          const row = document.createElement('div');
          row.className = 'dup-row';
          row.innerHTML = `
            <div><a class="source-link" href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.url)} ↗</a>
            <div class="skill-note">${escapeHtml([item.type, item.author, item.skill].filter(Boolean).join(' · '))}</div></div>
            <button type="button" class="mini-btn reject">Remove</button>`;
          const btn = row.querySelector('button');
          btn.onclick = async () => {
            btn.disabled = true;
            const [topic, skill_slug] = item.skill.split('/');
            try {
              const res = await fetch('/api/fix-link', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ topic, skill_slug, old_url: item.url, action: 'remove' }),
              });
              const data = await res.json();
              if (!res.ok) throw new Error(data.detail);
              catalog = data.catalog;
              catalogSearch = null;
              renderGlobalStats();
              renderTopicsSidebar();
              row.remove();
              group.splice(group.indexOf(item), 1);
              if (group.length < 2) finish(group, box);
            } catch (_) {
              btn.disabled = false;
              btn.textContent = 'Could not remove, try again';
            }
          };
          box.appendChild(row);
        }
        const keepBtn = document.createElement('button');
        keepBtn.type = 'button';
        keepBtn.className = 'mini-btn';
        keepBtn.textContent = 'Keep all';
        keepBtn.onclick = () => { keep[keyOf(group)] = true; saveJsonStore(STORAGE_NOT_DUPLICATE, keep); finish(group, box); };
        box.appendChild(keepBtn);
        area.appendChild(box);
      }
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
            catalogSearch = null;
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
        catalogSearch = null;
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

    function loadCatalogSearch() {
      if (!catalogSearch) {
        const loading = fetchJson('/api/search_index.json', 'api/search_index.json').then(rows => {
          const names = new Map(catalog.topics.flatMap(t => t.skills.map(k => [`${t.id}/${k.slug}`, k.name])));
          const items = rows.map(([title, url, type, level, author, key, guess]) => {
            const [topic, slug] = key.split('/');
            return { title, url, type, level, guess, author, topic, slug, skill: names.get(key) };
          });
          return { items, engine: AiSearch.create(items) };
        });
        loading.catch(() => { if (catalogSearch === loading) catalogSearch = null; }); // lets the next try load again
        catalogSearch = loading;
      }
      return catalogSearch;
    }

    function searchNote(result) {
      if (result.corrected) return `showing results for “${result.corrected}”`;
      return result.partial ? 'no link has every word, so these are the closest' : '';
    }

    async function fetchGlobalResources(reset) {
      if (reset) {
        globalMatches = null;
        document.getElementById('content-area').innerHTML = '<div class="empty-state">Searching catalog…</div>';
        document.getElementById('load-more').style.display = 'none';
        let data;
        try {
          data = await loadCatalogSearch();
        } catch (_) {
          if (viewMode === 'global') document.getElementById('content-area').innerHTML = '<div class="empty-state">The catalog could not be loaded. Check your connection and search again.</div>';
          return;
        }
        if (viewMode !== 'global') return;
        // Read the box after loading, so the newest text and filters are used.
        const result = data.engine.find(document.getElementById('search-input').value);
        globalMatches = { note: searchNote(result), shown: 0, items: result.ids.map(i => data.items[i]).filter(matchesFilters) };
      }
      if (!globalMatches) return;
      globalMatches.shown += 60;
      renderResourceRows(globalMatches.items.slice(0, globalMatches.shown), globalMatches.items.length, true, globalMatches.note);
    }

    function matchesFilters(item) {
      if (activeLevel === 'none' && item.level != null) return false;
      if (activeLevel !== 'all' && activeLevel !== 'none' && String(item.level) !== activeLevel) return false;
      return activeType === 'all' || item.type === activeType;
    }

    async function toggleSimilar(item, host) {
      if (host.innerHTML) { host.innerHTML = ''; return; }
      host.innerHTML = '<div class="skill-note">Finding similar links…</div>';
      try {
        const { items, engine } = await loadCatalogSearch();
        const like = engine.similar(items.findIndex(i => i.url === item.url)).map(i => items[i]);
        host.innerHTML = like.length
          ? `<ul class="like-list">${like.map(i => `<li><a href="${escapeHtml(i.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(i.title)}</a> <span class="skill-note">${escapeHtml(i.type)}</span></li>`).join('')}</ul>`
          : '<div class="skill-note">No similar links found.</div>';
      } catch (_) {
        host.innerHTML = '';
        host.textContent = 'Similar links could not be loaded.';
      }
    }

    /* Suggestions from links marked completed; worked out in the browser, nothing is sent anywhere */
    async function showLearnNext(pushHash = true) {
      viewMode = 'next';
      activeTopic = null;
      activeSkill = null;
      if (pushHash) setHash('next');
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(false, false);
      const area = document.getElementById('content-area');
      const countEl = document.getElementById('result-count');
      document.getElementById('view-title').textContent = 'Learn Next';
      countEl.textContent = '';
      area.innerHTML = '<div class="empty-state">Finding your next steps…</div>';
      let data;
      try {
        data = await loadCatalogSearch();
      } catch (_) {
        if (viewMode === 'next') area.innerHTML = '<div class="empty-state">The catalog could not be loaded. Check your connection and try again.</div>';
        return;
      }
      if (viewMode !== 'next') return;
      const idByUrl = new Map(data.items.map((item, id) => [item.url, id]));
      const idsOf = (map) => Object.keys(map).filter(url => map[url] && idByUrl.has(url)).map(url => idByUrl.get(url));
      const done = idsOf(doneMap);
      if (!done.length) {
        area.innerHTML = '<div class="empty-state">Mark a few links as completed with the ○ button, and suggestions for what to learn next will appear here.</div>';
        return;
      }
      const picks = data.engine.recommend(done, idsOf(savedMap)).map(id => data.items[id]);
      renderResourceRows(picks, picks.length, true);
      countEl.textContent = `${picks.length} suggestions from ${done.length} completed link${done.length === 1 ? '' : 's'}`;
    }

    /* Claude skills and plugins */
    async function showClaudeSkills(pushHash = true, source = claudeSource) {
      viewMode = 'claude';
      activeTopic = null;
      activeSkill = null;
      claudeSource = source;
      claudePlugin = 'all';
      if (pushHash) setHash('claude-skills');
      updateStatButtons();
      renderTopicsSidebar();
      resetChrome(true, false);
      document.getElementById('view-title').textContent = 'AI Skills & Plugins';
      document.getElementById('result-count').textContent = '';
      document.getElementById('search-input').placeholder = 'Search skills by name or what they do...';
      document.getElementById('search-input').value = '';
      document.getElementById('content-area').innerHTML = '<div class="empty-state">Loading skills…</div>';
      try {
        for (const [name, file] of [['mine', 'claude-skills'], ['github', 'github-skills']]) {
          if (claudeSkills[name]) continue;
          const data = await fetchJson(`assets/${file}.json`);
          const items = data.plugins.flatMap(p => p.skills.map(k => ({ title: k.name, skill: k.summary, plugin: p.name, source: k.source, author: repoName(k.source) })));
          claudeSkills[name] = { updated: data.updated, plugins: data.plugins, items, engine: AiSearch.create(items) };
        }
      } catch (_) {
        if (viewMode === 'claude') document.getElementById('content-area').innerHTML = '<div class="empty-state">The skills list could not be loaded.</div>';
        return;
      }
      if (viewMode === 'claude') renderClaudeSkills();
    }

    function repoName(source) {
      return source ? source.split('/').slice(3, 5).join('/') : '';
    }

    function sourceLink(source) {
      return source
        ? `<a class="source-link" href="${escapeHtml(source)}" target="_blank" rel="noopener noreferrer">GitHub: ${escapeHtml(repoName(source))} ↗</a>`
        : '<span class="skill-note">Comes with Claude, no public source</span>';
    }

    function renderClaudeSkills() {
      if (!claudeSkills.github) return;
      const github = claudeSource !== 'mine';
      const { plugins: allPlugins, items, engine, updated } = claudeSkills[github ? 'github' : 'mine'];
      const pluginsFor = (app) => claudeSkills.github.plugins.filter(p => p.skills.length && (app === 'github' || (p.apps || []).includes(app)));
      const plugins = github ? pluginsFor(claudeSource) : allPlugins;
      const countSkills = (list) => list.reduce((sum, p) => sum + p.skills.length, 0);
      const pills = document.getElementById('level-pills');
      pills.innerHTML = '';
      for (const [name, label] of [['mine', 'My Claude skills'], ['github', 'All from GitHub'], ['claude', 'Claude'], ['codex', 'ChatGPT Codex'], ['antigravity', 'Antigravity']]) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'filter-pill' + (claudeSource === name ? ' active' : '');
        btn.textContent = `${label} (${countSkills(name === 'mine' ? claudeSkills.mine.plugins : pluginsFor(name)).toLocaleString()})`;
        btn.onclick = () => { claudeSource = name; claudePlugin = 'all'; renderClaudeSkills(); };
        pills.appendChild(btn);
      }
      const tabs = document.getElementById('skill-tabs');
      tabs.innerHTML = '';
      // Dozens of repositories would fill the screen, so only the open one gets a tab.
      const shownTabs = github ? plugins.filter(p => p.name === claudePlugin) : plugins;
      for (const [name, count] of [['all', countSkills(plugins)], ...shownTabs.map(p => [p.name, p.skills.length])]) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'skill-tab' + (claudePlugin === name ? ' active' : '');
        btn.textContent = `${name === 'all' ? 'All' : name} (${count})`;
        btn.onclick = () => { claudePlugin = name; renderClaudeSkills(); };
        tabs.appendChild(btn);
      }
      const shown = new Set(plugins.map(p => p.name));
      const result = engine.find(document.getElementById('search-input').value);
      const found = result.ids.map(i => items[i]).filter(i => claudePlugin === 'all' ? shown.has(i.plugin) : i.plugin === claudePlugin);
      const note = searchNote(result);
      document.getElementById('result-count').textContent = `${found.length.toLocaleString()} skill${found.length === 1 ? '' : 's'}${note ? ' · ' + note : ''}`;
      const mine = new Set(claudeSkills.mine.items.map(i => `${i.author}/${i.title}`.toLowerCase()));
      const groups = new Map();
      for (const i of found) groups.set(i.plugin, [...(groups.get(i.plugin) || []), i]);
      // A search puts the repository with the best match first.
      const order = document.getElementById('search-input').value.trim() ? [...groups.keys()].map(n => plugins.find(p => p.name === n)) : plugins;
      const intro = !github ? '' : `
        <p class="skill-note">Collected from popular public GitHub repositories${updated ? ` on ${escapeHtml(updated)}` : ''}. App filters follow the tags each owner chose. Nobody here has checked the skills for safety, so read a skill before you install it.</p>
        ${STATIC_MODE ? '' : `<form class="find-form" id="find-form">
          <input class="search-input" id="find-repo" aria-label="GitHub repository to add" placeholder="Add a repository: owner/repo or GitHub link" />
          <button type="submit" class="mini-btn">Add repository</button>
          <button type="button" class="mini-btn" id="find-all">Update all</button>
        </form><div class="skill-note" id="find-status" role="status"></div>`}`;
      document.getElementById('content-area').innerHTML = intro + (order.map(p => {
        const all = groups.get(p.name) || [];
        if (!all.length) return '';
        const own = github && claudePlugin === 'all' ? all.slice(0, 6) : all;
        return `
          <div class="plugin-head"><h3>${escapeHtml(p.name)}${p.enabled === false ? ' <span class="badge">Off</span>' : ''}${p.official ? ' <span class="badge lvl-1">Official</span>' : ''}${p.stars ? ` <span class="badge">★ ${p.stars.toLocaleString()}</span>` : ''}</h3><div class="skill-note">${escapeHtml(p.summary)}</div>${p.source ? sourceLink(p.source) : ''}</div>
          <div class="directory-grid">${own.map(i => `<div class="dir-card" style="cursor:default;justify-content:flex-start;"><div class="dir-card-title">${escapeHtml(i.title)}${github && mine.has(`${i.author}/${i.title}`.toLowerCase()) ? ' <span class="badge lvl-1">You have this</span>' : ''}</div><div class="skill-note">${escapeHtml(i.skill)}</div>${sourceLink(i.source)}</div>`).join('')}</div>
          ${own.length < all.length ? `<button type="button" class="mini-btn show-repo" data-repo="${escapeHtml(p.name)}">Show all ${all.length}</button>` : ''}
          ${github && claudePlugin === p.name && p.total > p.skills.length ? `<p class="skill-note">This repository has ${p.total.toLocaleString()} skill folders. ${p.skills.length} are listed here.</p>` : ''}`;
      }).join('') || '<div class="empty-state">No skills match your search.</div>');
      document.querySelectorAll('.show-repo').forEach(btn => {
        btn.onclick = () => { claudePlugin = btn.dataset.repo; renderClaudeSkills(); document.getElementById('main-panel').scrollIntoView(); };
      });
      const form = document.getElementById('find-form');
      if (form) {
        form.onsubmit = (e) => { e.preventDefault(); const repo = document.getElementById('find-repo').value.trim(); if (repo) findSkills(repo); };
        document.getElementById('find-all').onclick = () => findSkills('');
      }
    }

    async function findSkills(repo) {
      const status = document.getElementById('find-status');
      const buttons = document.querySelectorAll('#find-form button');
      buttons.forEach(b => { b.disabled = true; });
      status.textContent = repo ? 'Reading that repository…' : 'Reading up to 50 repositories. This can take a minute…';
      let message;
      try {
        const res = await fetch('/api/find-skills', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ repo }),
        });
        const data = await res.json();
        if (res.ok) {
          delete claudeSkills.github;
          if (viewMode === 'claude') {
            await showClaudeSkills(false, 'github');
            const wanted = repo.replace(/^https?:\/\/(www\.)?github\.com\//i, '').split('/').slice(0, 2).join('/').replace(/\.git$/, '').toLowerCase();
            const added = data.plugins.find(p => p.name.toLowerCase() === wanted);
            if (added) { claudePlugin = added.name; renderClaudeSkills(); }
          }
          message = repo ? 'Repository added.' : 'Update finished. Any repository GitHub did not let us read keeps its earlier details.';
        } else {
          message = data.detail || (data.checks && data.checks[0].detail) || 'That did not work. Try again.';
        }
      } catch (_) {
        message = 'The search did not finish. Try again.';
      }
      const now = document.getElementById('find-status');
      if (now) now.textContent = message;
      document.querySelectorAll('#find-form button').forEach(b => { b.disabled = false; });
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
      skillEngine = AiSearch.create(allResources);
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
      const result = skillEngine.find(document.getElementById('search-input').value);
      filteredResources = result.ids.map(i => allResources[i]).filter(matchesFilters);
      renderResourceRows(filteredResources.slice(0, visibleLimit), filteredResources.length, false, searchNote(result));
    }

    function renderResourceRows(slice, total, isGlobal, note = '') {
      const area = document.getElementById('content-area');
      const countEl = document.getElementById('result-count');
      const loadMoreBtn = document.getElementById('load-more');
      countEl.textContent = `${total.toLocaleString()} matching resources${note ? ' · ' + note : ''}`;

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
        doneBtn.innerHTML = icon(isDone ? 'check' : 'circle');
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
          doneBtn.innerHTML = icon(doneMap[item.url] ? 'check' : 'circle');
          if (doneMap[item.url]) pop(doneBtn.firstElementChild);
          doneBtn.title = doneMap[item.url] ? 'Mark incomplete' : 'Mark completed';
          updateSkillProgress();
          renderTopicsSidebar();
        };

        const saveBtn = document.createElement('button');
        saveBtn.type = 'button';
        saveBtn.className = 'icon-btn' + (isSaved ? ' save-active' : '');
        saveBtn.title = isSaved ? 'Remove bookmark' : 'Save resource';
        saveBtn.innerHTML = icon('star', isSaved);
        saveBtn.onclick = () => {
          if (savedMap[item.url]) delete savedMap[item.url];
          else savedMap[item.url] = { ...item, topic: item.topic || activeTopic, slug: item.slug || activeSkill };
          saveJsonStore(STORAGE_SAVED, savedMap);
          saveBtn.classList.toggle('save-active', Boolean(savedMap[item.url]));
          saveBtn.innerHTML = icon('star', Boolean(savedMap[item.url]));
          if (savedMap[item.url]) pop(saveBtn.firstElementChild);
          saveBtn.title = savedMap[item.url] ? 'Remove bookmark' : 'Save resource';
          const sb = document.getElementById('stat-saved');
          if (sb) sb.querySelector('span:last-child').textContent = `Saved (${Object.keys(savedMap).length})`;
          if (viewMode === 'saved') showSavedView(false);
        };

        const hasNote = Boolean(notesMap[item.url]);
        const noteBtn = document.createElement('button');
        noteBtn.type = 'button';
        noteBtn.className = 'icon-btn' + (hasNote ? ' save-active' : '');
        noteBtn.title = hasNote ? 'Edit study note' : 'Add study note';
        noteBtn.innerHTML = icon('pencil');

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
        const likeHost = document.createElement('div');
        const likeBtn = document.createElement('button');
        likeBtn.type = 'button';
        likeBtn.className = 'like-btn';
        likeBtn.textContent = 'More like this';
        likeBtn.onclick = () => toggleSimilar(item, likeHost);
        sub.appendChild(likeBtn);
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
        mainWrap.appendChild(likeHost);

        left.appendChild(doneBtn);
        left.appendChild(mainWrap);

        const meta = document.createElement('div');
        meta.className = 'resource-meta';
        const levelNum = item.level || 0;
        const levelText = item.level ? LEVEL_LABELS[item.level] : item.guess ? `Likely ${LEVEL_LABELS[item.guess]}` : 'Unrated';
        const levelHint = !item.level && item.guess ? 'Guessed from the title and source. Nobody has rated this link yet.' : '';
        meta.innerHTML = `
          <span class="badge type-tag">${escapeHtml(item.type)}</span>
          <span class="badge level ${levelNum ? 'lvl-' + levelNum : ''}" style="--n:${levelNum || item.guess || 0};${levelHint ? 'border-style:dashed;' : ''}"${levelHint ? ` title="${levelHint}"` : ''}>${escapeHtml(levelText)}</span>
        `;

        meta.append(saveBtn, noteBtn);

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
        { label: 'Learn Next', meta: 'View', run: () => showLearnNext(true) },
        { label: 'AI Skills & Plugins', meta: 'View', run: () => showClaudeSkills(true) },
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
    document.getElementById('submit-privacy').addEventListener('click', () => document.getElementById('submit-modal').classList.remove('open'));
    document.querySelector('.site-footer a').addEventListener('click', () => document.getElementById('main-panel').scrollIntoView({ behavior: 'instant' }));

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
            catalogSearch = null;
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
      else if (viewMode === 'claude') renderClaudeSkills();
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
FIND_LOCK = threading.Lock()
RATE_BUCKET = {}
# Host names edits are accepted on; main() adds the --host value.
EDIT_HOSTS = {'127.0.0.1', 'localhost', '::1'}
STATE = {}


def _load_community_log():
    if COMMUNITY_LOG_PATH.exists():
        try:
            log_data = json.loads(COMMUNITY_LOG_PATH.read_text())
        except Exception:
            return {'pending': [], 'recent': []}
        cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_USERNAME_DAYS)).isoformat()
        if _forget_usernames(log_data, lambda e: e.get('timestamp', '') < cutoff):
            _save_community_log(log_data)
        return log_data
    return {'pending': [], 'recent': []}


def _forget_usernames(log_data, matches):
    """Blank the username on matching submissions and return how many changed."""
    found = [e for e in log_data['pending'] + log_data['recent'] if e.get('contributor') and matches(e)]
    for entry in found:
        entry['contributor'] = ''
    return len(found)


def forget(username):
    """Answer a request to remove someone's GitHub username from the submission log."""
    name = username.strip().lstrip('@').lower()
    with DATA_LOCK:
        log_data = _load_community_log()
        count = _forget_usernames(log_data, lambda e: e['contributor'].lower() == name)
        if count:
            _save_community_log(log_data)
    return count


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
                    'skill': f'{topic_dir.name}/{json_file.stem}',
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


def search_index_json(items):
    """Compact rows for assets/search.js: [title, url, type, level, author, topic/skill, guessed level]."""
    rows = [[i['title'], i['url'], i['type'], i['level'], i['author'] or '', i['skill'], i['guess']] for i in items]
    return json.dumps(rows, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def reload_state():
    """Refresh in-memory catalog state under lock."""
    cdict, cjson, tbyid, smap, items, urls, canons, tmap = load_catalog()
    guesses = insights.guess_levels(items)
    for item in items:
        item['guess'] = guesses.get(item['url'])
    for key, raw in smap.items():
        data = json.loads(raw)
        for entry in data['resources']:
            if entry['url'] in guesses:
                entry['guess'] = guesses[entry['url']]  # sent to the page only, never saved in resources/
        smap[key] = json.dumps(data, ensure_ascii=False).encode('utf-8')
    STATE['catalog_dict'] = cdict
    STATE['catalog_json'] = cjson
    STATE['topics_by_id'] = tbyid
    STATE['skill_map'] = smap
    STATE['all_items'] = items
    STATE['existing_urls'] = urls
    STATE['existing_canonical'] = canons
    STATE['skill_titles_map'] = tmap


reload_state()


def _clamp_int(value, default, low, high):
    """Read a number from a request; anything unreadable counts as the default."""
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        number = default
    return min(high, max(low, number))


def _check_rate_limit(ip):
    now = time.time()
    recent = [ts for ts in RATE_BUCKET.get(ip, []) if now - ts < 60]
    if len(recent) >= 12:
        RATE_BUCKET[ip] = recent
        return False
    recent.append(now)
    RATE_BUCKET[ip] = recent
    timer = threading.Timer(61, _drop_ip, [ip])
    timer.daemon = True
    timer.start()
    return True


def _drop_ip(ip):
    """Do not keep a visitor's IP address once it is no longer needed."""
    if time.time() - RATE_BUCKET.get(ip, [0])[-1] >= 60:
        RATE_BUCKET.pop(ip, None)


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
            limit = _clamp_int(qs.get('limit', [''])[0], 25, 1, 50)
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
        if path == '/api/search_index.json':
            with DATA_LOCK:
                items_ref = STATE['all_items']
            self._send_bytes(search_index_json(items_ref), 'application/json; charset=utf-8')
            return
        if path == '/api/duplicates':
            with DATA_LOCK:
                items_ref = STATE['all_items']
            self._send_json(insights.find_duplicates(items_ref))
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

    def _is_own_page(self):
        """True only for JSON sent by this app's own page, so other websites cannot edit the catalog."""
        host = self.headers.get('Host', '')
        origin = self.headers.get('Origin')
        try:
            hostname = urlsplit(f'//{host}').hostname
        except ValueError:
            return False
        return (
            hostname in EDIT_HOSTS  # stops a hostile domain that points at this computer
            and (origin is None or origin == f'http://{host}')
            and self.headers.get_content_type() == 'application/json'
        )

    def do_POST(self):
        parsed = urlsplit(self.path)
        allowed_post = ('/api/validate', '/api/submit', '/api/moderate', '/api/rate-resource', '/api/scan-links', '/api/fix-link', '/api/find-skills')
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

        if not self._is_own_page():
            self._send_json({'ok': False, 'score': 0, 'detail': 'Edits are only accepted from the aiskills page', 'checks': [{'label': 'Request check', 'passed': False, 'detail': 'Edits are only accepted from the aiskills page'}]}, status=403)
            return
        if not isinstance(payload, dict):
            self._send_json({'ok': False, 'score': 0, 'checks': [{'label': 'JSON parse', 'passed': False, 'detail': 'Expected a JSON object'}]}, status=400)
            return

        if parsed.path == '/api/find-skills':
            if not FIND_LOCK.acquire(blocking=False):
                self._send_json({'ok': False, 'detail': 'A search is already running. Try again in a minute.'}, status=409)
                return
            try:
                self._send_json({'ok': True, **find_skills.update(payload.get('repo') or None)})
            except find_skills.FindError as e:
                self._send_json({'ok': False, 'detail': str(e)}, status=502)
            finally:
                FIND_LOCK.release()
            return

        if parsed.path in ('/api/rate-resource', '/api/scan-links', '/api/fix-link'):
            # Only known skills, so a crafted name cannot reach files outside resources/.
            if (str(payload.get('topic')), str(payload.get('skill_slug'))) not in STATE['skill_map']:
                self._send_json({'ok': False, 'detail': 'Skill not found'}, status=404)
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
            limit = _clamp_int(payload.get('limit'), 8, 1, 15)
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
    parser.add_argument('--forget', metavar='USERNAME', help='remove a GitHub username from the submission log, then exit')
    args = parser.parse_args()
    if args.forget:
        print(f'Removed from {forget(args.forget)} submission(s)')
        return
    EDIT_HOSTS.add(args.host.lower())
    _load_community_log()  # drops usernames that are past their time limit
    with ReusableTCPServer((args.host, args.port), Handler) as httpd:
        print(f'aiskills server listening on http://{args.host}:{args.port}', flush=True)
        httpd.serve_forever()


if __name__ == '__main__':
    main()
