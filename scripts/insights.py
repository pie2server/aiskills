"""Guess missing difficulty levels (Naive Bayes) and list links that look like duplicates."""
import math
import re
from collections import Counter, defaultdict
from urllib.parse import urlsplit

SURE = 0.9  # only guess when the model is at least this sure; such guesses were right about 85% of the time
SMOOTHING = 0.3


def _clues(item):
    host = (urlsplit(item['url']).hostname or '').removeprefix('www.')
    author = (item['author'] or '').lower()
    return set(re.findall(r'\w+', item['title'].lower())) | {
        f'type:{item["type"]}', f'host:{host}', f'skill:{item["skill"]}', f'author:{author}',
    }


def guess_levels(items, sure=SURE):
    """Learn from rated links and return {url: level} for the unrated ones the model is sure about."""
    counts = Counter()
    clues = defaultdict(Counter)
    for item in items:
        if item['level']:
            counts[item['level']] += 1
            clues[item['level']].update(_clues(item))
    vocabulary = len(set().union(*clues.values())) if clues else 0
    levels = list(counts)
    base = [math.log(counts[lv]) for lv in levels]
    unseen = [math.log(SMOOTHING / (sum(clues[lv].values()) + SMOOTHING * vocabulary)) for lv in levels]
    bonus = [{c: math.log(n / SMOOTHING + 1) for c, n in clues[lv].items()} for lv in levels]

    guesses = {}
    for item in items:
        if item['level'] or not levels:
            continue
        found = _clues(item)
        scores = [b + len(found) * u + sum(extra.get(c, 0) for c in found) for b, u, extra in zip(base, unseen, bonus)]
        best = max(scores)
        if 1 / sum(math.exp(s - best) for s in scores) >= sure:
            guesses[item['url']] = levels[scores.index(best)]
    return guesses


def find_duplicates(items):
    """Group links that share the same title. Short titles such as "Introduction" are skipped as too common."""
    groups = defaultdict(list)
    for item in items:
        words = re.findall(r'\w+', item['title'].lower())
        if len(words) >= 5:
            groups[' '.join(words)].append(item)
    return [group for group in groups.values() if len(group) > 1]
