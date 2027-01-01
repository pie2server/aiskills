"""Automatic anti-spam, canonical deduplication, and live source validation for aiskills."""
import ipaddress
import json
import re
import socket
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
RESOURCES_DIR = ROOT / 'resources'

VALID_TYPES = {'Article', 'Course', 'Docs', 'Paper', 'Repo', 'Tool', 'Video', 'X'}

SHORTENER_DOMAINS = {
    'bit.ly', 'tinyurl.com', 't.co', 'goo.gl', 'ow.ly', 'is.gd', 'buff.ly',
    'rb.gy', 'shorturl.at', 'cutt.ly', 'tiny.cc', 'rebrand.ly', 'lnkd.in',
}

SPAM_KEYWORDS = (
    'buy now', 'free crypto', 'airdrop', 'casino', 'sportsbook',
    'online slots', 'casino slots', 'slot machine', 'poker', 'viagra', 'cialis',
    'porn', 'onlyfans leak', 'whatsapp me', 'telegram channel', 'dm for promo',
    '100% guaranteed', 'get rich quick', 'make money fast', 'domain is for sale',
    'buy this domain', 'sedo domain parking', 'godaddy.com/domainsearch',
    'click here to claim',
)


def _has_spam_text(text):
    """Check for spam keywords using word boundaries or repetitive characters."""
    lower = (text or '').lower()
    for kw in SPAM_KEYWORDS:
        if re.search(r'\b' + re.escape(kw) + r'\b', lower):
            return f'Matched spam/promotional keyword "{kw}"'
    if re.search(r'([a-z0-9])\1{6,}', lower):
        return 'Contains repetitive spam characters'
    return None

TRUSTED_DOMAINS = {
    'github.com', 'gitlab.com', 'arxiv.org', 'huggingface.co', 'docs.python.org',
    'pytorch.org', 'tensorflow.org', 'openai.com', 'anthropic.com', 'deepmind.google',
    'ai.google.dev', 'developer.nvidia.com', 'learn.microsoft.com', 'coursera.org',
    'edx.org', 'udacity.com', 'kaggle.com', 'youtube.com', 'youtu.be', 'pypi.org',
    'npmjs.com', 'aclanthology.org', 'proceedings.mlr.press', 'openreview.net',
    'stanford.edu', 'mit.edu', 'berkeley.edu', 'fast.ai', 'langchain.com',
}


class _HTMLMetaParser(HTMLParser):
    """Lightweight HTML parser extracting title, canonical URL, meta description/author, and text."""

    def __init__(self):
        super().__init__()
        self.in_title = False
        self.skip_depth = 0
        self.title_parts = []
        self.description = ''
        self.author = ''
        self.canonical_url = ''
        self.text_parts = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        attr_map = {k.lower(): (v or '') for k, v in attrs}
        if tag == 'title':
            self.in_title = True
        elif tag in ('script', 'style', 'noscript', 'svg'):
            self.skip_depth += 1
        elif tag == 'meta':
            name = (attr_map.get('name') or attr_map.get('property') or '').lower()
            content = attr_map.get('content', '').strip()
            if name in ('description', 'og:description') and content and not self.description:
                self.description = content
            elif name in ('author', 'article:author') and content and not self.author:
                self.author = content
        elif tag == 'link' and 'canonical' in attr_map.get('rel', '').lower().split():
            href = attr_map.get('href', '').strip()
            if href and not self.canonical_url:
                self.canonical_url = href

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == 'title':
            self.in_title = False
        elif tag in ('script', 'style', 'noscript', 'svg') and self.skip_depth > 0:
            self.skip_depth -= 1

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)
        elif self.skip_depth == 0:
            stripped = data.strip()
            if stripped:
                self.text_parts.append(stripped)


def canonicalize_url(url):
    """Normalize equivalent URL forms (YouTube short links, GitHub .git, arXiv pdf/abs, trailing slashes)."""
    if not isinstance(url, str):
        return ''
    p = urlsplit(url.strip())
    host = (p.hostname or '').lower().removeprefix('www.').removeprefix('m.')
    path = p.path or ''

    if host == 'youtu.be':
        vid = path.strip('/').split('/')[0]
        if vid:
            return f'youtube.com/watch?v={vid}'
    if host == 'youtube.com' and path == '/watch':
        vid = parse_qs(p.query).get('v', [''])[0]
        if vid:
            return f'youtube.com/watch?v={vid}'
    if host == 'youtube.com' and path.startswith('/shorts/'):
        vid = path[len('/shorts/'):].strip('/').split('/')[0]
        if vid:
            return f'youtube.com/watch?v={vid}'

    if host == 'github.com':
        segs = [s for s in path.split('/') if s]
        if len(segs) >= 2:
            owner, repo = segs[0].lower(), segs[1].lower().removesuffix('.git')
            rest = '/'.join(segs[2:])
            return f'github.com/{owner}/{repo}' + (f'/{rest}' if rest else '')

    if host == 'arxiv.org':
        m = re.search(r'/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}|[a-z-]+/[0-9]{7})(?:v\d+)?(?:\.pdf)?', path)
        if m:
            return f'arxiv.org/abs/{m.group(1)}'

    clean_path = path.rstrip('/') or ''
    query = f'?{p.query}' if p.query else ''
    return f'{host}{clean_path}{query}'


def normalize_title_key(title):
    """Normalize title text for near-duplicate detection within a skill."""
    return re.sub(r'[^a-z0-9]+', '', (title or '').lower())


def _is_public_hostname(hostname):
    """Reject localhost, private, loopback, link-local, or reserved IPs (SSRF guard)."""
    if not hostname:
        return False
    lower = hostname.lower()
    if lower in ('localhost', 'localhost.localdomain') or lower.endswith('.local'):
        return False
    try:
        infos = socket.getaddrinfo(hostname, None)
    except OSError:
        return False
    for info in infos:
        ip_str = info[4][0].split('%')[0]
        try:
            ip = ipaddress.ip_address(ip_str)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                return False
        except ValueError:
            return False
    return True


def _http_get_json(url, timeout=6):
    req = Request(url, headers={
        'User-Agent': 'aiskills-validator/1.0 (+https://github.com)',
        'Accept': 'application/json',
    })
    with urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read(256 * 1024).decode('utf-8', errors='replace'))


def _http_get_text(url, max_bytes=131072, timeout=6):
    req = Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (compatible; aiskills-validator/1.0)',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    })
    with urlopen(req, timeout=timeout) as resp:
        final_url = resp.geturl()
        ctype = resp.headers.get('Content-Type', '')
        body = resp.read(max_bytes).decode('utf-8', errors='replace')
        return resp.status, final_url, ctype, body


def check_url_hygiene(url, existing_urls=None, existing_canonical=None):
    """Validate URL format, tracking parameters, shorteners, and exact/canonical duplicates."""
    if not isinstance(url, str) or not url.strip():
        return False, 'URL is required'
    url = url.strip()
    if len(url) > 500:
        return False, 'URL exceeds 500 characters'
    p = urlsplit(url)
    if p.scheme != 'https' or not p.hostname or p.username is not None:
        return False, 'URL must use public HTTPS without embedded credentials'
    if re.search(r'[?&](expires|snoball_referral|utm_\w+|trk|wt\.mc_id|ref|aff|fbclid|gclid)=', url, re.I):
        return False, 'Remove tracking or referral query parameters from URL'
    if re.search(r'[\s<>\\]|(?:signature|accesskey|authuser|token=|password=|x-amz-|api_key=|localhost|127\.0\.0\.1)', url, re.I):
        return False, 'URL contains forbidden tokens or local/private patterns'
    host = p.hostname.lower().removeprefix('www.')
    if host in SHORTENER_DOMAINS:
        return False, f'URL shortener "{host}" is not allowed; link to the canonical source'
    if existing_urls is not None and url in existing_urls:
        return False, 'This URL is already in the catalog (exact duplicate)'
    canon = canonicalize_url(url)
    if existing_canonical is not None and canon and canon in existing_canonical:
        return False, f'Equivalent canonical URL ({canon}) already exists in the catalog'
    return True, host


def validate_skill_name(name):
    """Check that a new skill name looks genuine and non-spam."""
    if not isinstance(name, str):
        return False, 'Skill name is required'
    clean = ' '.join(name.split())
    if len(clean) < 4 or len(clean) > 80:
        return False, 'Skill name must be between 4 and 80 characters'
    if re.search(r'https?://|www\.', clean, re.I):
        return False, 'Skill name cannot contain URLs'
    if not re.search(r'[A-Za-z]{2,}', clean):
        return False, 'Skill name must contain descriptive words'
    letters = [c for c in clean if c.isalpha()]
    if letters and sum(1 for c in letters if c.isupper()) / len(letters) > 0.75 and len(letters) > 8:
        return False, 'Avoid all-caps shouting in skill names'
    spam_hit = _has_spam_text(clean)
    if spam_hit:
        return False, spam_hit
    return True, clean


def validate_title(title):
    """Validate resource title against spam and formatting rules."""
    if not isinstance(title, str):
        return False, 'Resource title is required'
    clean = ' '.join(title.split())
    if len(clean) < 4 or len(clean) > 180:
        return False, 'Resource title must be between 4 and 180 characters'
    if re.search(r'https?://', clean, re.I):
        return False, 'Resource title should not be a raw URL'
    spam_hit = _has_spam_text(clean)
    if spam_hit:
        return False, spam_hit
    return True, clean


def verify_github_handle(handle):
    """Verify an optional contributor GitHub handle via the GitHub Users API."""
    clean = (handle or '').strip().lstrip('@')
    if not clean:
        return True, None
    if not re.match(r'^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$', clean):
        return False, 'Invalid GitHub username format'
    try:
        _, data = _http_get_json(f'https://api.github.com/users/{quote(clean)}')
        if data.get('type') != 'User':
            return False, f'GitHub handle @{clean} is not a user account'
        return True, data.get('login', clean)
    except HTTPError as e:
        if e.code == 404:
            return False, f'GitHub user @{clean} was not found'
        return True, clean  # Allow if rate-limited rather than blocking legitimate contributors
    except Exception:
        return False, f'Could not verify GitHub handle @{clean}'


def _verify_github(url, p):
    """Verify a GitHub repository via the GitHub REST API."""
    parts = [seg for seg in p.path.split('/') if seg]
    if len(parts) < 2:
        return {
            'verified': False,
            'source': 'GitHub',
            'score': 10,
            'reason': 'Link must point to a specific GitHub repository (github.com/owner/repo)',
        }
    owner, repo = parts[0], parts[1].removesuffix('.git')
    api_url = f'https://api.github.com/repos/{quote(owner)}/{quote(repo)}'
    try:
        _, data = _http_get_json(api_url)
    except HTTPError as e:
        if e.code == 404:
            return {'verified': False, 'source': 'GitHub', 'score': 0, 'reason': f'GitHub repository {owner}/{repo} does not exist (404)'}
        if e.code == 403:
            return {'verified': False, 'source': 'GitHub', 'score': 35, 'reason': 'GitHub API rate limit reached; try again shortly'}
        return {'verified': False, 'source': 'GitHub', 'score': 10, 'reason': f'GitHub API returned HTTP {e.code}'}
    except (URLError, TimeoutError, OSError) as e:
        return {'verified': False, 'source': 'GitHub', 'score': 0, 'reason': f'Unable to reach GitHub API ({e})'}

    if data.get('private'):
        return {'verified': False, 'source': 'GitHub', 'score': 0, 'reason': 'Repository is private'}
    if data.get('disabled'):
        return {'verified': False, 'source': 'GitHub', 'score': 0, 'reason': 'Repository is disabled by GitHub'}
    if data.get('archived'):
        return {'verified': False, 'source': 'GitHub', 'score': 25, 'reason': 'Repository is archived; submit an active project instead'}
    if (data.get('size') or 0) == 0:
        return {'verified': False, 'source': 'GitHub', 'score': 5, 'reason': 'Repository is empty (0 KB)'}

    stars = int(data.get('stargazers_count') or 0)
    forks = int(data.get('forks_count') or 0)
    desc = (data.get('description') or '').strip()
    spam_hit = _has_spam_text(f"{data.get('full_name', '')} {desc}")
    if spam_hit:
        return {'verified': False, 'source': 'GitHub', 'score': 0, 'reason': f'GitHub metadata flagged: {spam_hit}'}

    if stars < 3 and forks < 1:
        return {
            'verified': False,
            'source': 'GitHub',
            'score': 25,
            'reason': f'Repository {owner}/{repo} has only {stars} stars and {forks} forks (minimum 3 stars or 1 fork required to filter empty/spam repos)',
        }

    score = min(100, 62 + (18 if stars >= 50 else 12 if stars >= 10 else 5) + (10 if desc else 0) + (10 if data.get('license') else 0))
    license_name = (data.get('license') or {}).get('spdx_id') or 'No license'
    return {
        'verified': True,
        'source': 'GitHub API',
        'score': score,
        'reason': f'Verified {data.get("full_name")} ({stars:,} stars · {forks:,} forks · {license_name})',
        'suggested_title': f'{data.get("full_name")}: {desc}' if desc else data.get('full_name'),
        'suggested_author': (data.get('owner') or {}).get('login', owner),
        'suggested_type': 'Repo',
    }


def _verify_arxiv(url, p):
    """Verify an arXiv paper via the arXiv Atom API."""
    m = re.search(r'/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}(?:v\d+)?|[a-z-]+/[0-9]{7})', p.path)
    if not m:
        return {'verified': False, 'source': 'arXiv', 'score': 20, 'reason': 'Could not extract a valid arXiv paper ID from URL'}
    paper_id = m.group(1)
    api_url = f'https://export.arxiv.org/api/query?id_list={quote(paper_id)}'
    try:
        _, _, _, xml_text = _http_get_text(api_url)
        root = ET.fromstring(xml_text)
        ns = {'atom': 'http://www.w3.org/2005/Atom'}
        entry = root.find('atom:entry', ns)
        title_el = entry.find('atom:title', ns) if entry is not None else None
        if title_el is None or not (title_el.text or '').strip():
            return {'verified': False, 'source': 'arXiv', 'score': 0, 'reason': f'arXiv ID {paper_id} not found'}
        paper_title = ' '.join(title_el.text.split())
        authors = [a.find('atom:name', ns).text.strip() for a in entry.findall('atom:author', ns) if a.find('atom:name', ns) is not None]
        first_author = authors[0] if authors else ''
        return {
            'verified': True,
            'source': 'arXiv API',
            'score': 96,
            'reason': f'Verified arXiv:{paper_id} — "{paper_title[:80]}"',
            'suggested_title': paper_title,
            'suggested_author': first_author,
            'suggested_type': 'Paper',
        }
    except Exception as e:
        return {'verified': False, 'source': 'arXiv', 'score': 0, 'reason': f'Unable to verify arXiv paper ({e})'}


def _verify_youtube(url):
    """Verify a YouTube video via oEmbed."""
    oembed = f'https://www.youtube.com/oembed?url={quote(url, safe="")}&format=json'
    try:
        _, data = _http_get_json(oembed)
        vtitle = (data.get('title') or '').strip()
        author = (data.get('author_name') or '').strip()
        spam_hit = _has_spam_text(vtitle)
        if spam_hit:
            return {'verified': False, 'source': 'YouTube', 'score': 0, 'reason': f'Video title flagged: {spam_hit}'}
        return {
            'verified': True,
            'source': 'YouTube oEmbed',
            'score': 88,
            'reason': f'Verified public video "{vtitle[:70]}" by {author}',
            'suggested_title': vtitle,
            'suggested_author': author,
            'suggested_type': 'Video',
        }
    except HTTPError as e:
        return {'verified': False, 'source': 'YouTube', 'score': 0, 'reason': f'YouTube video unavailable or private (HTTP {e.code})'}
    except Exception as e:
        return {'verified': False, 'source': 'YouTube', 'score': 0, 'reason': f'Unable to verify YouTube video ({e})'}


def _verify_pypi_or_npm(host, p):
    """Verify a PyPI or npm package."""
    parts = [seg for seg in p.path.split('/') if seg]
    try:
        if host == 'pypi.org' and len(parts) >= 2 and parts[0] == 'project':
            pkg = parts[1]
            _, data = _http_get_json(f'https://pypi.org/pypi/{quote(pkg)}/json')
            info = data.get('info', {})
            summary = (info.get('summary') or '').strip()
            author = (info.get('author') or '').strip()
            return {
                'verified': True,
                'source': 'PyPI Registry',
                'score': 90,
                'reason': f'Verified PyPI package {pkg} ({info.get("version", "")})',
                'suggested_title': f'{pkg} · PyPI' + (f' — {summary}' if summary else ''),
                'suggested_author': author,
                'suggested_type': 'Tool',
            }
        if host == 'npmjs.com' and len(parts) >= 2 and parts[0] == 'package':
            pkg = '/'.join(parts[1:3]) if parts[1].startswith('@') and len(parts) >= 3 else parts[1]
            _, data = _http_get_json(f'https://registry.npmjs.org/{quote(pkg, safe="@/")}')
            desc = (data.get('description') or '').strip()
            return {
                'verified': True,
                'source': 'npm Registry',
                'score': 90,
                'reason': f'Verified npm package {pkg}',
                'suggested_title': f'{pkg} · npm' + (f' — {desc}' if desc else ''),
                'suggested_type': 'Tool',
            }
    except HTTPError as e:
        return {'verified': False, 'source': host, 'score': 0, 'reason': f'Package not found on {host} (HTTP {e.code})'}
    except Exception as e:
        return {'verified': False, 'source': host, 'score': 0, 'reason': f'Unable to verify package ({e})'}
    return None


def _verify_web_page(url, host, existing_canonical=None):
    """Verify general HTTPS webpages, docs, Hugging Face, courses, or articles."""
    try:
        status, final_url, ctype, body = _http_get_text(url)
    except HTTPError as e:
        return {'verified': False, 'source': host, 'score': 0, 'reason': f'Source URL returned HTTP {e.code}'}
    except Exception as e:
        return {'verified': False, 'source': host, 'score': 0, 'reason': f'Could not reach source URL ({e})'}

    final_host = (urlsplit(final_url).hostname or host).lower().removeprefix('www.')
    if final_host in SHORTENER_DOMAINS:
        return {'verified': False, 'source': host, 'score': 0, 'reason': 'Redirects to a URL shortener'}
    if not _is_public_hostname(final_host):
        return {'verified': False, 'source': host, 'score': 0, 'reason': 'Redirects to a non-public address'}

    if existing_canonical is not None:
        final_canon = canonicalize_url(final_url)
        if final_canon and final_canon in existing_canonical:
            return {'verified': False, 'source': final_host, 'score': 0, 'reason': f'Final destination ({final_canon}) already exists in catalog'}

    if 'pdf' in ctype.lower():
        return {
            'verified': True,
            'source': f'Live HTTPS ({final_host})',
            'score': 82 if final_host in TRUSTED_DOMAINS else 72,
            'reason': f'Verified reachable PDF document on {final_host} (HTTP {status})',
        }

    parser = _HTMLMetaParser()
    parser.feed(body)
    page_title = ' '.join(''.join(parser.title_parts).split())
    visible_text = ' '.join(parser.text_parts)

    if parser.canonical_url and existing_canonical is not None:
        meta_canon = canonicalize_url(parser.canonical_url)
        if meta_canon and meta_canon in existing_canonical:
            return {'verified': False, 'source': final_host, 'score': 0, 'reason': f'HTML canonical URL ({meta_canon}) already exists in catalog'}

    spam_hit = _has_spam_text(f'{page_title} {parser.description} {visible_text[:3000]}')
    if spam_hit:
        return {'verified': False, 'source': final_host, 'score': 0, 'reason': f'Page content flagged as spam: {spam_hit}'}

    if len(visible_text) < 120 and final_host not in TRUSTED_DOMAINS:
        return {
            'verified': False,
            'source': final_host,
            'score': 25,
            'reason': 'Page returned almost no readable content (possible placeholder, paywall block, or parked page)',
        }

    score = 64
    if final_host in TRUSTED_DOMAINS or any(final_host.endswith('.' + d) for d in TRUSTED_DOMAINS):
        score += 24
    if page_title:
        score += 6
    if parser.description:
        score += 6

    return {
        'verified': True,
        'source': f'Live HTTPS ({final_host})',
        'score': min(100, score),
        'reason': f'Verified live page on {final_host} (HTTP {status}, {len(visible_text):,} chars parsed)',
        'suggested_title': page_title[:160] if page_title else None,
        'suggested_author': parser.author[:80] if parser.author else None,
    }


def verify_live_source(url, existing_canonical=None):
    """Run source-specific live validation (GitHub, arXiv, YouTube, PyPI/npm, or live HTTPS)."""
    p = urlsplit(url)
    host = (p.hostname or '').lower().removeprefix('www.')
    if not _is_public_hostname(host):
        return {'verified': False, 'source': host or 'DNS', 'score': 0, 'reason': 'Hostname could not be resolved to a public IP'}

    if host == 'github.com':
        return _verify_github(url, p)
    if host == 'arxiv.org':
        return _verify_arxiv(url, p)
    if host in ('youtube.com', 'm.youtube.com', 'youtu.be'):
        return _verify_youtube(url)
    if host in ('pypi.org', 'npmjs.com'):
        pkg_res = _verify_pypi_or_npm(host, p)
        if pkg_res is not None:
            return pkg_res
    return _verify_web_page(url, host, existing_canonical=existing_canonical)


def validate_submission(payload, existing_urls, existing_topics, existing_canonical=None, skill_titles_map=None):
    """
    Validate a new skill or resource submission end-to-end.
    Returns dict with `ok`, `decision` ('approved' | 'pending_review' | 'rejected'),
    `score`, `checks`, and `sanitized` fields.
    """
    mode = payload.get('mode', 'resource')
    topic_id = (payload.get('topic') or '').strip().lower()
    skill_slug = (payload.get('skill_slug') or '').strip().lower()
    skill_name = (payload.get('skill_name') or '').strip()
    title = (payload.get('title') or '').strip()
    url = (payload.get('url') or '').strip()
    rtype = (payload.get('type') or '').strip()
    author = (payload.get('author') or '').strip()
    contributor = (payload.get('contributor') or '').strip()
    level = payload.get('level')
    honeypot = (payload.get('website_hp') or '').strip()

    checks = []

    if honeypot:
        checks.append({'label': 'Bot & honeypot check', 'passed': False, 'detail': 'Automated bot submission detected'})
        return {'ok': False, 'decision': 'rejected', 'score': 0, 'checks': checks}

    if topic_id not in existing_topics:
        checks.append({'label': 'Topic check', 'passed': False, 'detail': f'Unknown topic "{topic_id}"'})
        return {'ok': False, 'decision': 'rejected', 'score': 0, 'checks': checks}

    topic_info = existing_topics[topic_id]
    if mode == 'skill':
        ok_name, name_msg = validate_skill_name(skill_name)
        if not ok_name:
            checks.append({'label': 'Skill name & spam check', 'passed': False, 'detail': name_msg})
            return {'ok': False, 'decision': 'rejected', 'score': 0, 'checks': checks}
        if any(s['name'].lower() == name_msg.lower() for s in topic_info['skills']):
            checks.append({'label': 'Skill uniqueness check', 'passed': False, 'detail': f'Skill "{name_msg}" already exists in this topic'})
            return {'ok': False, 'decision': 'rejected', 'score': 0, 'checks': checks}
        skill_name = name_msg
        checks.append({'label': 'Skill name & uniqueness', 'passed': True, 'detail': f'"{skill_name}" is valid and unique in {topic_info["title"]}'})
    else:
        if not any(s['slug'] == skill_slug for s in topic_info['skills']):
            checks.append({'label': 'Target skill check', 'passed': False, 'detail': f'Skill "{skill_slug}" not found in topic "{topic_id}"'})
            return {'ok': False, 'decision': 'rejected', 'score': 0, 'checks': checks}
        checks.append({'label': 'Target skill check', 'passed': True, 'detail': f'Verified target skill {skill_slug.upper()}'})

    ok_url, url_msg = check_url_hygiene(url, existing_urls, existing_canonical=existing_canonical)
    if not ok_url:
        checks.append({'label': 'URL hygiene & canonical duplicate check', 'passed': False, 'detail': url_msg})
        return {'ok': False, 'decision': 'rejected', 'score': 0, 'checks': checks}
    checks.append({'label': 'URL hygiene & canonical duplicate check', 'passed': True, 'detail': f'Unique HTTPS URL on {url_msg} across {len(existing_urls):,} resources'})

    if rtype not in VALID_TYPES:
        checks.append({'label': 'Resource type check', 'passed': False, 'detail': f'Type must be one of {", ".join(sorted(VALID_TYPES))}'})
        return {'ok': False, 'decision': 'rejected', 'score': 0, 'checks': checks}
    if level is not None and level != '':
        try:
            level = int(level)
        except (TypeError, ValueError):
            level = -1
        if not (1 <= level <= 4):
            checks.append({'label': 'Difficulty level check', 'passed': False, 'detail': 'Level must be 1..4 or Unrated'})
            return {'ok': False, 'decision': 'rejected', 'score': 0, 'checks': checks}
    else:
        level = None

    ok_contrib, contrib_login = verify_github_handle(contributor)
    if not ok_contrib:
        checks.append({'label': 'Contributor GitHub handle', 'passed': False, 'detail': contrib_login})
        return {'ok': False, 'decision': 'rejected', 'score': 0, 'checks': checks}
    if contrib_login:
        checks.append({'label': 'Contributor GitHub handle', 'passed': True, 'detail': f'Verified GitHub user @{contrib_login}'})

    live = verify_live_source(url, existing_canonical=existing_canonical)
    checks.append({
        'label': f'Live source verification ({live["source"]})',
        'passed': live['verified'],
        'detail': live['reason'],
    })
    if not live['verified']:
        return {'ok': False, 'decision': 'rejected', 'score': live['score'], 'checks': checks, 'live': live}

    effective_title = title or live.get('suggested_title') or ''
    ok_title, title_msg = validate_title(effective_title)
    if not ok_title:
        checks.append({'label': 'Title anti-spam check', 'passed': False, 'detail': title_msg})
        return {'ok': False, 'decision': 'rejected', 'score': live['score'], 'checks': checks, 'live': live}

    if mode == 'resource' and skill_titles_map is not None:
        tkey = normalize_title_key(title_msg)
        if tkey and tkey in skill_titles_map.get((topic_id, skill_slug), set()):
            checks.append({'label': 'Title duplicate check', 'passed': False, 'detail': 'A resource with the same title already exists in this skill'})
            return {'ok': False, 'decision': 'rejected', 'score': live['score'], 'checks': checks, 'live': live}

    checks.append({'label': 'Title anti-spam check', 'passed': True, 'detail': f'Clean unique title ({len(title_msg)} chars)'})

    if author:
        spam_author = _has_spam_text(author)
        if spam_author:
            checks.append({'label': 'Author check', 'passed': False, 'detail': spam_author})
            return {'ok': False, 'decision': 'rejected', 'score': live['score'], 'checks': checks, 'live': live}

    decision = 'approved' if live['score'] >= 75 else 'pending_review'
    return {
        'ok': True,
        'decision': decision,
        'score': live['score'],
        'checks': checks,
        'live': live,
        'sanitized': {
            'mode': mode,
            'topic': topic_id,
            'skill_slug': skill_slug,
            'skill_name': skill_name,
            'title': title_msg,
            'url': url,
            'type': rtype,
            'level': level,
            'author': author or live.get('suggested_author') or '',
            'contributor': contrib_login or '',
        },
    }


def next_skill_slug(topic_id):
    """Compute the next sequential skill slug (e.g., ag-501) for a topic."""
    topic_dir = RESOURCES_DIR / topic_id
    files = sorted(topic_dir.glob('*.json'))
    if not files:
        return f'{topic_id[:2]}-101'
    prefixes = []
    nums = []
    for f in files:
        m = re.match(r'^([a-z]+)-(\d+)$', f.stem)
        if m:
            prefixes.append(m.group(1))
            nums.append(int(m.group(2)))
    prefix = prefixes[0] if prefixes else topic_id[:2]
    next_num = ((max(nums) // 100) + 1) * 100 + 1 if nums else 101
    return f'{prefix}-{next_num}'


def scan_skill_links(topic_id, slug, limit=10):
    """Sample links in a skill JSON and report HTTP reachability status."""
    path = RESOURCES_DIR / topic_id / f'{slug}.json'
    if not path.exists():
        raise FileNotFoundError(f'Missing skill file {path}')
    data = json.loads(path.read_text())
    results = []
    for item in data.get('resources', [])[:limit]:
        res = verify_live_source(item['url'])
        results.append({'title': item['title'], 'url': item['url'], 'verified': res['verified'], 'detail': res['reason']})
    return results


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Validate URLs or scan skill links for health.')
    parser.add_argument('url', nargs='?', help='Single URL to verify live')
    parser.add_argument('--scan', help='Scan sample links in <topic>/<slug>, e.g., agents/ag-101')
    parser.add_argument('--limit', type=int, default=10)
    args = parser.parse_args()
    if args.scan and '/' in args.scan:
        t, s = args.scan.split('/', 1)
        print(json.dumps(scan_skill_links(t, s, limit=args.limit), indent=2))
    elif args.url:
        print(json.dumps(verify_live_source(args.url), indent=2))
