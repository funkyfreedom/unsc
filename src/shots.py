"""Take the small screenshots shown on the research guide. Run after a build, with dist/ served locally:
    python3 -m http.server 8765 --directory dist &
    python3 src/shots.py
Needs Playwright and Chrome. The images are committed in src/shots/, so a normal build does not need this."""
import io, os, sys
from playwright.sync_api import sync_playwright
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'shots')
BASE = os.environ.get('SCR_PREVIEW', 'http://localhost:8765')
W, H = 880, 550
SHOTS = [  # name, path, selector to frame, pixels above it to include
    ('unanimity', '/themes/unity-and-division/', '#chart-unanimity-rose-to-over-90-after-the-cold-war', 0),
    ('votes', '/votes/', '#chart-on-contested-votes-the-us-and-russia-now-agr', 0),
    ('veto', '/themes/the-veto/', '#chart-the-veto-moved-from-moscow-to-washington-the', 0),
    ('regions', '/themes/where-the-council-looks/', '#chart-africa-went-from-absent-to-half-of-the-counc', 0),
    ('language', '/language/?q=women', '#lchart svg', 10),
    ('res2774', '/resolutions/2774/', 'h1', 20),
]
os.makedirs(OUT, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'))
    pg = b.new_page(viewport={'width': W, 'height': 900}, device_scale_factor=1)
    pg.route('**/*', lambda r: r.continue_() if 'localhost' in r.request.url else r.abort())
    for name, path, sel, pad in SHOTS:
        pg.goto(BASE + path, wait_until='load')
        pg.wait_for_selector(sel, timeout=20000)
        pg.wait_for_timeout(600)
        box = pg.locator(sel).first.bounding_box()
        png = pg.screenshot(full_page=True, clip={'x': 0, 'y': max(box['y'] - pad, 0), 'width': W, 'height': H})
        Image.open(io.BytesIO(png)).convert('RGB').resize((W // 2, H // 2), Image.LANCZOS).save(os.path.join(OUT, name + '.png'), optimize=True)
        print('shot', name)
    b.close()
