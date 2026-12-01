"""Build The Stoic Reset (new edition): the cover concepts as PNG, the phone app as
ONE offline HTML file (fonts, book and cover inside), and preview screenshots.

    python3 product/stoic-reset/build.py [--cover c_red_sun] [--no-render]

Outputs (product/stoic-reset/dist/): covers/*.png, stoic-reset.html,
previews/*.png. Rendering uses Node Playwright (render.js) and Chromium."""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import covers  # noqa: E402

DIST = HERE / "dist"
FONTS = {
    "CINZEL": ROOT / "assets" / "fonts" / "ttf" / "Cinzel-SemiBold.ttf",
    "EBG": HERE / "fonts" / "EBGaramond[wght].ttf",
    "EBGI": HERE / "fonts" / "EBGaramond-Italic[wght].ttf",
}


def b64(p: Path) -> str:
    return base64.b64encode(p.read_bytes()).decode("ascii")


def font_css(fonts: dict[str, str]) -> str:
    return (f'@font-face{{font-family:"Cinzel";src:url(data:font/ttf;base64,{fonts["CINZEL"]}) format("truetype")}}'
            f'@font-face{{font-family:"EBG";src:url(data:font/ttf;base64,{fonts["EBG"]}) format("truetype");font-style:normal}}'
            f'@font-face{{font-family:"EBG";src:url(data:font/ttf;base64,{fonts["EBGI"]}) format("truetype");font-style:italic}}')


def build(cover_id: str, render: bool) -> None:
    fonts = {k: b64(p) for k, p in FONTS.items()}
    (DIST / "covers").mkdir(parents=True, exist_ok=True)
    (DIST / "previews").mkdir(parents=True, exist_ok=True)
    jobs = []
    for cid, fn in covers.COVERS.items():
        svg = fn()
        (DIST / "covers" / f"{cid}.svg").write_text(svg, encoding="utf-8")
        page = DIST / "covers" / f"{cid}.html"
        page.write_text(f"<!doctype html><html><head><meta charset='utf-8'><style>{font_css(fonts)}"
                        f"html,body{{margin:0;background:#000}}svg{{display:block}}</style></head>"
                        f"<body>{svg}</body></html>", encoding="utf-8")
        jobs.append({"html": str(page), "out": str(DIST / "covers" / f"{cid}.png"),
                     "width": covers.W, "height": covers.H, "scale": 1, "wait": 1500})
    book = json.loads((HERE / "book" / "days.json").read_text(encoding="utf-8"))
    tpl = (HERE / "app" / "template.html").read_text(encoding="utf-8")
    cover_svg = covers.COVERS[cover_id]().replace("`", "")
    # The SVG ids must not clash with the page; a cover's filters use plain ids.
    app = (tpl.replace("__CINZEL__", fonts["CINZEL"]).replace("__EBGI__", fonts["EBGI"])
              .replace("__EBG__", fonts["EBG"]).replace("__BOOK__", json.dumps(book, ensure_ascii=False))
              .replace("__COVER__", cover_svg))
    out = DIST / "stoic-reset.html"
    out.write_text(app, encoding="utf-8")
    print(f"app: {out} ({out.stat().st_size // 1024} KB)")
    for name, hash_, scroll in (("1_cover", "cover", None), ("2_contents", "contents", None),
                                ("3_day1_open", "day/1", None), ("4_day1_letter", "day/1", ".letter"),
                                ("5_day1_page", "day/1", "#page")):
        jobs.append({"html": str(out), "hash": hash_, "out": str(DIST / "previews" / f"{name}.png"),
                     "width": 390, "height": 844, "scale": 2, "scroll": scroll, "wait": 900})
    jobs.append({"html": str(out), "hash": "day/1", "theme": "night", "out": str(DIST / "previews" / "6_day1_night.png"),
                 "width": 390, "height": 844, "scale": 2, "scroll": ".letter", "wait": 900})
    if render:
        (DIST / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
        subprocess.run(["node", str(HERE / "render.js"), str(DIST / "jobs.json")], check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cover", default="c_red_sun", choices=sorted(covers.COVERS))
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()
    build(a.cover, not a.no_render)
