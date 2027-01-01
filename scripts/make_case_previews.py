"""Draws the link-preview pictures of the daily case, one per interface language: public/static/img/case-<lang>.jpg.

Run it again after changing the words, the suspects or Finn (needs Chrome and internet, for the fonts):
    python scripts/make_case_previews.py
"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from jinja2 import Environment, FileSystemLoader
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from case_ai import SUSPECTS  # noqa: E402
from translations import RTL_LANGUAGES, UI_LANGUAGES, translate  # noqa: E402

CHROME = os.environ.get('CHROME', r'C:\Program Files\Google\Chrome\Application\chrome.exe')
# Only in the picture, so not in locales/
ASK = {'en': 'Can you catch them?',
       'es': '¿Puedes atraparlo?',
       'fr': 'Peux-tu le démasquer ?',
       'de': 'Kannst du ihn erwischen?',
       'it': 'Riesci a scoprirlo?',
       'pt': 'Consegues apanhá-lo?',
       'ar': 'هل يمكنك كشفه؟'}
PAGE = '''<!DOCTYPE html><html lang="{{ lang }}" dir="{{ dir }}"><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Cairo:wght@700;900&family=Poppins:wght@600;800&display=block">
<link rel="stylesheet" href="file:///{{ root }}/public/static/css/app.css">
<style>
* { animation: none !important; box-sizing: border-box; }
body { margin: 0; width: 1200px; height: 630px; overflow: hidden; position: relative; color: #fff; text-align: center;
    font-family: Poppins, Cairo, sans-serif;
    background: radial-gradient(700px 520px at 8% 0, #5b21b6, transparent), radial-gradient(700px 520px at 95% 100%, #9d174d, transparent), #0f0b1a; }
body::before, body::after { display: none; }
h1 { margin: 52px 60px 0; font-size: {{ size }}px; font-weight: 800; line-height: 1.15; color: #fff; }
h2 { margin: 6px 60px 0; font-size: 44px; font-weight: 800; color: #f9a8d4; }
.row { display: flex; justify-content: center; gap: 44px; margin-top: 44px; }
.who { width: 220px; }
.face { position: relative; width: 190px; height: 190px; margin: 0 auto 16px; border-radius: 50%; display: grid; place-items: center;
    font-size: 104px; line-height: 1; background: #2b2147; border: 6px solid #a78bfa; }
.who:nth-child(2) .face { background: #1b2c52; border-color: #60a5fa; }
.who:nth-child(3) .face { background: #4a1c3c; border-color: #f472b6; }
.face b { position: absolute; top: -14px; inset-inline-end: -14px; width: 62px; height: 62px; border-radius: 50%; background: #fbbf24;
    color: #1f1636; font-size: 40px; line-height: 62px; }
.who p { margin: 0; font-size: 25px; font-weight: 600; white-space: nowrap; }
.fox { position: absolute; bottom: -60px; inset-inline-start: 24px; width: 200px; }
.site { position: absolute; bottom: 24px; {{ 'left' if dir == 'rtl' else 'right' }}: 40px; font-size: 25px; font-weight: 600; color: #e9d5ff; }
</style>
<h1>{{ head }}</h1><h2>{{ ask }}</h2>
<div class="row">{% for s in suspects %}<div class="who"><div class="face">{{ s.icon }}<b>?</b></div><p dir="ltr">{{ s.name }}</p></div>{% endfor %}</div>
<div class="fox">{% with finn_mood='think', finn_face=false %}{% include "_finn.html" %}{% endwith %}</div>
<div class="site" dir="ltr">wikifakefacts.com</div></html>'''


def draw(lang, folder):
    head = translate('Three suspects. One liar.', lang)
    page = Environment(loader=FileSystemLoader(os.path.join(ROOT, 'templates'))).from_string(PAGE).render(
        lang=lang, dir='rtl' if lang in RTL_LANGUAGES else 'ltr', root=ROOT.replace('\\', '/'), suspects=SUSPECTS,
        head=head, ask=ASK[lang], size=76 if len(head) < 29 else 64)
    html, png = os.path.join(folder, f'{lang}.html'), os.path.join(folder, f'{lang}.png')
    with open(html, 'w', encoding='utf-8') as f:
        f.write(page)
    subprocess.run([CHROME, '--headless', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
                    '--window-size=1200,630', '--virtual-time-budget=8000', f'--user-data-dir={os.path.join(folder, lang)}',
                    f'--screenshot={png}', 'file:///' + html.replace('\\', '/')], check=True, capture_output=True, timeout=60)
    target = os.path.join(ROOT, 'public', 'static', 'img', f'case-{lang}.jpg')
    with Image.open(png) as image:
        image.convert('RGB').crop((0, 0, 1200, 630)).save(target, quality=86, optimize=True)
    print(lang, os.path.getsize(target) // 1024, 'KB')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda code: draw(code, folder), UI_LANGUAGES))
