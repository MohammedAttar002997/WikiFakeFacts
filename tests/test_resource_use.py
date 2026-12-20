"""Every page view and poll is a paid function call on Vercel, so these fail when a change could multiply them:
links that give crawlers endless URLs, and open tabs that never stop asking."""
import json
import re
import shutil
import subprocess
from collections import defaultdict
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlparse

import pytest

ROOT = Path(__file__).resolve().parent.parent
MAX_VARIANTS = 12  # Different ?query strings one path may be linked with, across the whole site
# One page stands for all of these: thousands of topics, each a page of its own on purpose
MANY = re.compile(r'^/(topic|topics|packs|players)/[^/]+')


def test_a_crawler_that_ignores_robots_txt_runs_out_of_links(app):
    """Follows every link like a badly behaved bot. /language/…?next=<page> once gave it 7 new URLs per page."""
    client = app.test_client()
    queue, seen, visited_kinds = ['/'], {'/'}, defaultdict(int)
    while queue:
        url = queue.pop(0)
        kind = MANY.match(url)
        if kind:
            visited_kinds[kind[1]] += 1
            if visited_kinds[kind[1]] > 3:
                continue
        response = client.get(url, headers={'Referer': 'http://localhost/'})
        links = re.findall(r'<a\s[^>]*href="([^"]+)"', response.get_data(as_text=True))
        for link in links + ([response.location] if response.location else []):
            target = urlparse(urljoin('http://localhost' + url, unescape(link)))
            path = target.path + (f'?{target.query}' if target.query else '')
            if target.netloc == 'localhost' and target.scheme == 'http' and path not in seen:
                seen.add(path)
                queue.append(path)
        assert len(seen) < 12_000
    variants = defaultdict(set)
    for url in seen:
        variants[url.partition('?')[0]].add(url)
    assert len(variants['/leaderboard']) > 1  # It really followed links
    crowded = {path: sorted(urls)[:5] for path, urls in variants.items() if len(urls) > MAX_VARIANTS}
    assert crowded == {}


def test_language_links_are_the_same_on_every_page(app):
    def links(path):
        return re.findall(r'href="(/language/[^"]*)"', app.test_client().get(path).get_data(as_text=True))
    assert links('/') == links('/leaderboard?period=week') == links('/topics')


@pytest.mark.parametrize('referrer, target', [
    ('http://localhost/leaderboard?period=week', '/leaderboard?period=week'),
    ('http://localhost/topics', '/topics'),
    ('https://evil.example/topics', '/'),
    ('http://localhost//evil.example', '/'),
    (None, '/'),  # A browser that sends no Referer
])
def test_language_switch_returns_to_the_page_it_was_clicked_on(app, referrer, target):
    headers = {'Referer': referrer} if referrer else {}
    assert app.test_client().get('/language/de', headers=headers).headers['Location'] == target


@pytest.mark.parametrize('template', sorted(p.name for p in (ROOT / 'templates').glob('*.html')))
def test_pages_only_poll_through_the_shared_poller(template):
    """poll.js slows down and stops; a page's own fetch loop on a state URL wouldn't."""
    assert 'fetch(root.dataset.stateUrl' not in (ROOT / 'templates' / template).read_text(encoding='utf-8')


# Runs poll.js with a fake clock and server; prints how many requests each forgotten-tab scenario makes
HARNESS = r"""
const fs = require('fs'), vm = require('vm');
async function run({ answer, hidden = false, minutes, onState, showAt }) {
    let now = 0, timers = [], id = 0, calls = 0, listeners = [];
    const document = { hidden, addEventListener: (_, f) => listeners.push(f) };
    const window = {};
    vm.runInNewContext(fs.readFileSync(process.argv[2], 'utf8'), { window, document, Math, Error,
        setTimeout: (f, ms) => { timers.push({ id: ++id, at: now + ms, f }); return id; },
        clearTimeout: n => { timers = timers.filter(t => t.id !== n); },
        fetch: async () => { calls++; const r = answer(calls); if (r === 'offline') throw new Error('offline');
                             return { ok: r < 400, status: r, json: async () => ({}) }; } });
    if (showAt) timers.push({ id: ++id, at: showAt, f: () => { document.hidden = false; listeners.forEach(f => f()); } });
    const flush = async () => { for (let i = 0; i < 20; i++) await null; };
    window.wfPoll({ url: '/state', every: 1500, onState: onState || (() => {}), onError: () => {} });
    await flush();
    while (timers.length) {
        timers.sort((a, b) => a.at - b.at);
        if (timers[0].at > minutes * 60000) break;
        const t = timers.shift(); now = t.at; t.f(); await flush();
    }
    return calls;
}
(async () => console.log(JSON.stringify({
    playing: await run({ answer: () => 200, minutes: 1 }),
    hidden: await run({ answer: () => 200, hidden: true, minutes: 60 }),
    back: await run({ answer: () => 200, hidden: true, showAt: 5000, minutes: 5001 / 60000 }),
    gone: await run({ answer: n => n < 3 ? 200 : 404, minutes: 600 }),
    broken: await run({ answer: () => 500, minutes: 60 }),
    paused: await run({ answer: () => 402, minutes: 60 }),
    hiccup: await run({ answer: n => n === 2 ? 'offline' : 200, minutes: 1 }),
    finished: await run({ answer: () => 200, onState: () => false, minutes: 600 }),
    slower: await run({ answer: () => 200, onState: () => 5000, minutes: 1 }),
})))();
"""


@pytest.mark.skipif(not shutil.which('node'), reason='needs Node.js')
def test_forgotten_tabs_stop_asking(tmp_path):
    script = tmp_path / 'harness.js'
    script.write_text(HARNESS, encoding='utf-8')
    done = subprocess.run(['node', str(script), str(ROOT / 'public/static/js/poll.js')], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    calls = json.loads(done.stdout)
    assert 38 <= calls['playing'] <= 42     # Full speed while someone's playing
    assert calls['hidden'] <= 242           # Every 15 s in a hidden tab, not 2,400 an hour
    assert calls['back'] == 2               # … and at once when it's looked at again
    assert calls['gone'] == 3               # The room was deleted: stop for good
    assert calls['broken'] <= 130 and calls['paused'] <= 130
    assert calls['hiccup'] >= 37            # One lost request doesn't slow the game down
    assert calls['finished'] == 1
    assert calls['slower'] == 13
