"""Wrap site/links.html (written for the claude.ai artifact, which adds its own
<!doctype>/<head>/<body>) into a complete standalone page for GitHub Pages.

    python3 site/build_page.py site/links.html _site/index.html
"""
from __future__ import annotations

import sys
from pathlib import Path

HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta property="og:title" content="Forged in Stoicism">
<meta property="og:description" content="One Stoic line a day. The Stoic Reset journal, YouTube, TikTok and Instagram.">
<meta name="theme-color" content="#f3e9d6">
<style>html{-webkit-text-size-adjust:100%}body{margin:0}img{max-width:100%}
:root{padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}</style>
"""


def build(src: Path, out: Path) -> None:
    text = src.read_text(encoding="utf-8")
    cut = text.index("<main>")
    page = HEAD + text[:cut] + "</head>\n<body>\n" + text[cut:] + "\n</body>\n</html>\n"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    (out.parent / ".nojekyll").write_text("", encoding="utf-8")
    print(f"built {out} ({len(page)} bytes)")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
