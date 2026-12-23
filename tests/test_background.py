"""The site-wide background (app.css): text placed straight on it stays readable, and it stays off the embed widget."""
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, 'public/static/css/app.css'), encoding='utf-8') as f:
    CSS = f.read()


def theme(name):
    block = re.search(r'\[data-bs-theme="%s"\] \{(.*?)\n\}' % name, CSS, re.S)[1]
    return dict(re.findall(r'(--wf-[\w-]+):\s*([^;]+);', block))


def rgba(value):
    if value.startswith('#'):
        return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5)) + (1.0,)
    return tuple(float(n) for n in re.findall(r'[\d.]+', value))


def over(top, below):
    return tuple(t * top[3] + b * (1 - top[3]) for t, b in zip(top[:3], below)) + (1.0,)


def contrast(a, b):
    def luminance(color):
        parts = [c / 255 / 12.92 if c / 255 <= .04045 else ((c / 255 + .055) / 1.055) ** 2.4 for c in color[:3]]
        return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + .05) / (low + .05)


@pytest.mark.parametrize('name', ['light', 'dark'])
@pytest.mark.parametrize('text', ['--wf-text', '--wf-muted', '--wf-brand'])
@pytest.mark.parametrize('glow', ['--wf-glow-1', '--wf-glow-2', '--wf-glow-3'])
def test_text_is_readable_where_the_glow_is_strongest(name, text, glow):
    colors = theme(name)
    background = over(rgba(colors[glow]), rgba(colors['--wf-bg']))
    assert contrast(rgba(colors[text]), background) >= 4.5  # WCAG AA


def test_the_pattern_exists_and_the_widget_stays_plain():
    path = re.search(r"mask: url\('\.\./(img/[^']+)'\)", CSS)[1]
    file = os.path.join(ROOT, 'public/static', path)
    assert os.path.getsize(file) < 4096  # Loaded by every page
    assert len(re.findall(r'(?m)^body[^{,]*::(?:before|after)', CSS)) == \
        len(re.findall(r'(?m)^body:not\(\.embed-body\)::(?:before|after)', CSS)) > 0
