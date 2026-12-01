"""Cover concepts for The Stoic Reset, in the book's own look (owner 2026-12-01:
"keep the same style as the text but the front needs to be less copying of the
books and more of its own style with stoicism sort of feel").

The interior's language carried to the front: cream paper with grain and a soft
edge, Cinzel capitals, EB Garamond italic, oxblood red, fine gold line work. Each
concept is built on an object from the story itself:

  card    Tomas's index card: "Thirty days. One page a day. Then decide who you are."
  watch   Tomas's pocket watch, stopped at ten to six (time, memento mori)
  thirty  a sundial ring of thirty marks around a laurel wreath and a red dawn

Pure SVG, 1600 x 2560 (the 1:1.6 ebook cover), rendered to PNG by build.py."""
from __future__ import annotations

import math

W, H = 1600, 2560
INK, SOFT, RED, GOLD, PAPER, EDGE = "#2a241c", "#6b5e4b", "#8e2a1e", "#a9873f", "#f3e9d6", "#d8c3a0"

DEFS = f"""
<filter id="grain" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency="0.75" numOctaves="3" seed="7" result="n"/>
  <feColorMatrix in="n" type="matrix" values="0 0 0 0 0.33  0 0 0 0 0.26  0 0 0 0 0.18  0 0 0 0.16 0"/>
</filter>
<filter id="fibres" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency="0.012 0.35" numOctaves="2" seed="4" result="n"/>
  <feColorMatrix in="n" type="matrix" values="0 0 0 0 0.4  0 0 0 0 0.32  0 0 0 0 0.22  0 0 0 0.07 0"/>
</filter>
<filter id="ink" x="-2%" y="-2%" width="104%" height="104%">
  <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="2" result="t"/>
  <feDisplacementMap in="SourceGraphic" in2="t" scale="2.2" xChannelSelector="R" yChannelSelector="G"/>
</filter>
<filter id="shadow" x="-20%" y="-20%" width="140%" height="150%">
  <feDropShadow dx="0" dy="26" stdDeviation="26" flood-color="#3a2a14" flood-opacity="0.28"/>
</filter>
<radialGradient id="vignette" cx="0.5" cy="0.45" r="0.75">
  <stop offset="0.55" stop-color="{EDGE}" stop-opacity="0"/><stop offset="1" stop-color="{EDGE}" stop-opacity="0.95"/>
</radialGradient>
<radialGradient id="dawn" cx="0.5" cy="0.6" r="0.6"><stop offset="0" stop-color="#b0402c"/><stop offset="1" stop-color="{RED}"/></radialGradient>
"""


def _paper() -> str:
    """The rich sheet: cream, grain, faint fibres, a darker edge, a double gold rule."""
    return (f'<rect width="{W}" height="{H}" fill="{PAPER}"/>'
            f'<rect width="{W}" height="{H}" filter="url(#fibres)"/>'
            f'<rect width="{W}" height="{H}" filter="url(#grain)"/>'
            f'<rect width="{W}" height="{H}" fill="url(#vignette)"/>'
            f'<rect x="70" y="70" width="{W-140}" height="{H-140}" fill="none" stroke="{GOLD}" stroke-width="3" opacity="0.8"/>'
            f'<rect x="88" y="88" width="{W-176}" height="{H-176}" fill="none" stroke="{GOLD}" stroke-width="1.2" opacity="0.7"/>')


def _titles(top: int = 330) -> str:
    return (f'<text x="{W/2}" y="{top}" text-anchor="middle" font-family="Cinzel" font-size="132" letter-spacing="38" fill="{INK}" filter="url(#ink)">THE STOIC</text>'
            f'<text x="{W/2}" y="{top+235}" text-anchor="middle" font-family="Cinzel" font-size="236" letter-spacing="44" fill="{RED}" filter="url(#ink)">RESET</text>'
            f'<text x="{W/2}" y="{top+345}" text-anchor="middle" font-family="EBG" font-style="italic" font-size="70" fill="{SOFT}">a novel in thirty days</text>'
            f'<text x="{W/2}" y="{H-210}" text-anchor="middle" font-family="Cinzel" font-size="64" letter-spacing="22" fill="{INK}" filter="url(#ink)">FORGED IN STOICISM</text>'
            f'<text x="{W/2}" y="{H-300}" text-anchor="middle" font-family="EBG" font-size="44" fill="{GOLD}">&#10022;</text>')


def cover_card() -> str:
    """Tomas's index card, slightly askew on the page, a pencil line in its margin."""
    cx, cy, cw, ch = W / 2, 1450, 1060, 700
    x0, y0 = cx - cw / 2, cy - ch / 2
    rules = "".join(f'<line x1="{x0+40}" y1="{y0+170+i*74}" x2="{x0+cw-40}" y2="{y0+170+i*74}" stroke="#8fa3b8" stroke-width="2" opacity="0.45"/>' for i in range(7))
    lines = ["THIRTY DAYS.", "ONE PAGE A DAY.", "THEN DECIDE", "WHO YOU ARE."]
    text = "".join(f'<text x="{cx}" y="{y0+228+i*112}" text-anchor="middle" font-family="Cinzel" font-size="74" letter-spacing="10" fill="{INK}" filter="url(#ink)">{t}</text>' for i, t in enumerate(lines))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>{DEFS}</defs>
{_paper()}
{_titles()}
<g transform="rotate(-3.2 {cx} {cy})" filter="url(#shadow)">
  <rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" fill="#fbf6ea"/>
  <rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" filter="url(#grain)"/>
  <line x1="{x0+40}" y1="{y0+108}" x2="{x0+cw-40}" y2="{y0+108}" stroke="#c0574a" stroke-width="3" opacity="0.7"/>
  {rules}
  {text}
  <path d="M{x0+cw-70},{y0+140} C{x0+cw-64},{y0+300} {x0+cw-76},{y0+440} {x0+cw-68},{y0+600}" stroke="#77716a" stroke-width="5" fill="none" opacity="0.55" stroke-linecap="round" filter="url(#ink)"/>
</g>
</svg>"""


def cover_watch() -> str:
    """The pocket watch that stopped at ten to six, engraved in fine line."""
    cx, cy, R = W / 2, 1480, 470
    ticks = "".join(
        f'<line x1="{cx + (R-58)*math.sin(i*math.pi/30):.1f}" y1="{cy - (R-58)*math.cos(i*math.pi/30):.1f}" '
        f'x2="{cx + (R-(80 if i % 5 == 0 else 70))*math.sin(i*math.pi/30):.1f}" y2="{cy - (R-(80 if i % 5 == 0 else 70))*math.cos(i*math.pi/30):.1f}" '
        f'stroke="{INK}" stroke-width="{5 if i % 5 == 0 else 2.2}"/>' for i in range(60))
    numerals = ["XII", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI"]
    nums = "".join(
        f'<text x="{cx + (R-150)*math.sin(i*math.pi/6):.1f}" y="{cy - (R-150)*math.cos(i*math.pi/6) + 22:.1f}" text-anchor="middle" '
        f'font-family="Cinzel" font-size="64" fill="{INK}">{n}</text>' for i, n in enumerate(numerals))

    def hand(angle_deg: float, length: float, width: float, color: str) -> str:
        a = math.radians(angle_deg)
        tx, ty = cx + length * math.sin(a), cy - length * math.cos(a)
        bx, by = cx - 40 * math.sin(a), cy + 40 * math.cos(a)
        px, py = width * math.cos(a), width * math.sin(a)
        return (f'<path d="M{bx-px:.1f},{by-py:.1f} L{tx:.1f},{ty:.1f} L{bx+px:.1f},{by+py:.1f} Z" fill="{color}"/>')
    # ten to six: the hour hand just short of VI, the minute hand on X
    hour = hand(175, R * 0.5, 13, INK)
    minute = hand(300, R * 0.74, 9, INK)
    second = f'<line x1="{cx}" y1="{cy+60}" x2="{cx}" y2="{cy-R*0.8}" stroke="{RED}" stroke-width="4"/>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>{DEFS}
  <radialGradient id="dial" cx="0.45" cy="0.4" r="0.7"><stop offset="0" stop-color="#fbf5e8"/><stop offset="1" stop-color="#eadcc0"/></radialGradient>
</defs>
{_paper()}
{_titles()}
<g filter="url(#shadow)">
  <path d="M{cx-58},{cy-R-10} C{cx-70},{cy-R-150} {cx+70},{cy-R-150} {cx+58},{cy-R-10}" stroke="{GOLD}" stroke-width="16" fill="none"/>
  <rect x="{cx-44}" y="{cy-R-58}" width="88" height="64" rx="12" fill="{GOLD}"/>
  <circle cx="{cx}" cy="{cy}" r="{R+30}" fill="{GOLD}"/>
  <circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#dial)"/>
</g>
<circle cx="{cx}" cy="{cy}" r="{R+18}" fill="none" stroke="#7a5f2a" stroke-width="3" opacity="0.7"/>
<circle cx="{cx}" cy="{cy}" r="{R-36}" fill="none" stroke="{INK}" stroke-width="2" opacity="0.55"/>
{ticks}{nums}
<g filter="url(#ink)">{hour}{minute}</g>
{second}
<circle cx="{cx}" cy="{cy}" r="16" fill="{INK}"/><circle cx="{cx}" cy="{cy}" r="6" fill="{RED}"/>
</svg>"""


def cover_thirty() -> str:
    """Thirty marks round a sundial ring; inside, a laurel wreath holds a red dawn."""
    cx, cy, R = W / 2, 1460, 500
    marks = []
    for i in range(30):
        a = i * 2 * math.pi / 30
        r1, r2 = R, R + (70 if i == 0 else 42)
        marks.append(f'<line x1="{cx + r1*math.sin(a):.1f}" y1="{cy - r1*math.cos(a):.1f}" x2="{cx + r2*math.sin(a):.1f}" '
                     f'y2="{cy - r2*math.cos(a):.1f}" stroke="{RED if i == 0 else INK}" stroke-width="{7 if i == 0 else 4}" stroke-linecap="round"/>')
    leaves = []
    leaf = "M0,0 C15,-18 16,-52 0,-78 C-16,-52 -15,-18 0,0 Z"
    lcx, lcy, rr = cx, cy + 40, 330
    stems = []
    for side in (-1, 1):
        # theta from the bottom of the circle up to near its top, clockwise on the left, anticlockwise on the right
        t0, t1 = (195, 335) if side < 0 else (165, 25)
        steps = 11
        pts = []
        for k in range(steps + 1):
            th = math.radians(t0 + (t1 - t0) * k / steps)
            pts.append((lcx + rr * math.sin(th), lcy - rr * math.cos(th), th))
        stems.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts))
        for k, (x, y, th) in enumerate(pts[1:], 1):
            grow = math.degrees(th) + (0 if side < 0 else 180)      # the direction the branch grows
            size = 0.62 + 0.38 * (1 - k / steps)                     # leaves get smaller toward the tip
            for off in (-38, 38):
                leaves.append(f'<path d="{leaf}" fill="{GOLD}" opacity="{0.78 + 0.2*(k % 2)}" '
                              f'transform="translate({x:.1f},{y:.1f}) rotate({grow + 90 + off:.1f}) scale({size:.2f})"/>')
        x, y, th = pts[-1]
        leaves.append(f'<path d="{leaf}" fill="{GOLD}" transform="translate({x:.1f},{y:.1f}) rotate({math.degrees(th) + (0 if side < 0 else 180) + 90:.1f}) scale(0.6)"/>')
    stem = "".join(f'<path d="{d}" stroke="{GOLD}" stroke-width="5" fill="none" stroke-linecap="round"/>' for d in stems)
    sun = (f'<clipPath id="hz"><rect x="0" y="0" width="{W}" height="{cy+70}"/></clipPath>'
           f'<circle cx="{cx}" cy="{cy+70}" r="165" fill="url(#dawn)" clip-path="url(#hz)"/>'
           f'<line x1="{cx-260}" y1="{cy+70}" x2="{cx+260}" y2="{cy+70}" stroke="{INK}" stroke-width="4"/>'
           f'<line x1="{cx-190}" y1="{cy+100}" x2="{cx+190}" y2="{cy+100}" stroke="{INK}" stroke-width="2" opacity="0.6"/>'
           f'<line x1="{cx-120}" y1="{cy+126}" x2="{cx+120}" y2="{cy+126}" stroke="{INK}" stroke-width="1.5" opacity="0.4"/>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>{DEFS}</defs>
{_paper()}
{_titles()}
<circle cx="{cx}" cy="{cy}" r="{R-24}" fill="none" stroke="{INK}" stroke-width="2.5" opacity="0.55"/>
<g filter="url(#ink)">{''.join(marks)}</g>
<text x="{cx}" y="{cy-R-100}" text-anchor="middle" font-family="Cinzel" font-size="46" letter-spacing="12" fill="{RED}">I</text>
<text x="{cx}" y="{cy+R+150}" text-anchor="middle" font-family="Cinzel" font-size="46" letter-spacing="12" fill="{SOFT}">XXX</text>
{stem}<g filter="url(#ink)">{''.join(leaves)}</g>
{sun}
</svg>"""


COVERS = {"card": cover_card, "watch": cover_watch, "thirty": cover_thirty}
