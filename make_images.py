"""Draw the site's icons and its share picture into static/, with headless Chrome. Run it by hand after changing the design.

static/favicon.svg is the icon itself. This makes favicon-32.png and apple-touch-icon.png from it, and og.png, the
1200x630 picture that WhatsApp, X, LinkedIn and others show beside a link to the site. build_site.py copies static/
into public/. The picture names no outlet and shows no headline or logo: only the site's name and tagline.

    python make_images.py                      # finds Chrome in the usual places, or set CHROME=/path/to/chrome
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
FONTS = ("https://fonts.googleapis.com/css2?family=Source+Sans+3:wght@400;600&"
         "family=Source+Serif+4:opsz,wght@8..60,700&display=block")

# Colours from templates/compare.html (light theme): --bg, --ink, --soft, --ctl and --hl. Fonts come from Google Fonts, as on the page.
CARD = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="{FONTS}">
<style>
html,body{{margin:0;width:1200px;height:630px;overflow:hidden}}
body{{box-sizing:border-box;background:#f4f2ec;color:#1b1c1e;font-family:"Source Sans 3",system-ui,sans-serif;
  display:flex;flex-direction:column;justify-content:space-between;padding:66px 84px 62px}}
.top{{display:flex;justify-content:space-between;align-items:center}}
.brand{{display:flex;align-items:center;gap:20px;font-family:"Source Serif 4",Georgia,serif;font-weight:700;font-size:46px;line-height:1}}
.brand img{{width:64px;height:64px}}
.brand span{{background:#ffe17a;border-radius:6px;padding:2px 9px 6px;margin-left:-8px;text-decoration:underline;text-decoration-thickness:4px;text-underline-offset:8px}}
h1{{margin:0;font-family:"Source Serif 4",Georgia,serif;font-weight:700;font-size:124px;line-height:1.08;letter-spacing:-.02em}}
h1 span{{display:block}}
mark{{display:inline-block;margin-top:14px;color:inherit;background:#ffe17a;border-radius:12px;padding:0 .08em .06em;text-decoration:underline;text-decoration-thickness:8px;text-underline-offset:.12em}}
.foot{{display:flex;justify-content:space-between;align-items:baseline;gap:40px;font-size:31px;line-height:1.3;color:#555a60}}
.foot p{{margin:0}}
.foot b{{color:#1b1c1e;font-weight:600}}
.cov{{display:flex;gap:16px}} .cov span{{display:flex;gap:5px}}
.cov i{{display:block;width:17px;height:17px;border:2.5px solid #6f747b;border-radius:3px;box-sizing:border-box}}
.cov i.on{{background:#1b1c1e;border-color:#1b1c1e}} .cov .abroad i{{border-radius:50%}}
</style></head><body>
<div class="top"><div class="brand"><img src="favicon.svg" alt="">India News <span>Lens</span></div>
<div class="cov">{{cov}}</div></div>
<h1><span>Same story.</span><mark>Different words.</mark></h1>
<div class="foot"><p>Compare how outlets headline the same news.</p><p><b>newslens.aldenv.online</b></p></div>
</body></html>"""

# Decorative coverage marks drawn like the page's strip (one per outlet, filled when it ran the story). They show no real story.
COV = "".join(f'<span class="{k}">' + "".join(f'<i class="{"on" if c == "1" else ""}"></i>' for c in marks) + "</span>"
              for k, marks in (("paper", "110111"), ("tv", "10110"), ("web", "1101"), ("abroad", "0101")))
CARD = CARD.replace("{cov}", COV)

# iOS rounds the corners itself, so the touch icon fills its square.
ICON = """<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;background:transparent;overflow:hidden}}
img{{display:block;width:{size}px;height:{size}px}}</style></head><body><img src="{src}" alt=""></body></html>"""
TOUCH = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#ffe17a"/>'
         '<g transform="translate(16 16) scale(.8) translate(-16 -16)">{glyph}</g></svg>')


def chrome():
    for c in (os.environ.get("CHROME"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome"), shutil.which("chromium")):
        if c and Path(c).exists():
            return c
    sys.exit("Chrome not found: set CHROME to its path")


def shoot(html, out, width, height, folder):
    page = folder / (out.stem + ".html")
    page.write_text(html, encoding="utf-8")
    subprocess.run([chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                    "--default-background-color=00000000", "--virtual-time-budget=8000", f"--window-size={width},{height}",
                    f"--screenshot={out}", page.as_uri()], check=True, capture_output=True)
    print(f"{out.relative_to(ROOT)}: {out.stat().st_size // 1024} KB")


def main():
    svg = (STATIC / "favicon.svg").read_text(encoding="utf-8")
    glyph = svg[svg.index("<path"):svg.index("</svg>")]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        shutil.copy(STATIC / "favicon.svg", folder / "favicon.svg")
        (folder / "touch.svg").write_text(TOUCH.format(glyph=glyph), encoding="utf-8")
        shoot(CARD, STATIC / "og.png", 1200, 630, folder)
        shoot(ICON.format(size=32, src="favicon.svg"), STATIC / "favicon-32.png", 32, 32, folder)
        shoot(ICON.format(size=180, src="touch.svg"), STATIC / "apple-touch-icon.png", 180, 180, folder)


if __name__ == "__main__":
    main()
