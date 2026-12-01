"""Three original cover concepts for The Stoic Reset (owner 2026-12-01: "I want the
cover of the book to have inspiration from these great covers for famous books" —
the references were Flashlight and The Great Gatsby). Inspired by their spirit
(a great sun, surf seen from above, a tiny figure; watching eyes over a night of
lights), copying neither. Pure SVG: free, sharp at any size, rendered to PNG by
build.py. 1600 x 2560 (the 1:1.6 ebook cover ratio)."""
from __future__ import annotations

W, H = 1600, 2560

GRAIN = """
<filter id="grain" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="3" seed="7" result="n"/>
  <feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 0.55 0" result="a"/>
  <feComposite in="a" in2="SourceGraphic" operator="in" result="g"/>
  <feBlend in="SourceGraphic" in2="g" mode="multiply"/>
</filter>
<filter id="rough" x="-5%" y="-5%" width="110%" height="110%">
  <feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="4" seed="3" result="t"/>
  <feDisplacementMap in="SourceGraphic" in2="t" scale="38" xChannelSelector="R" yChannelSelector="G"/>
</filter>
<filter id="spray" x="-10%" y="-10%" width="120%" height="120%">
  <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="11" result="t"/>
  <feDisplacementMap in="SourceGraphic" in2="t" scale="26" xChannelSelector="R" yChannelSelector="G" result="d"/>
  <feTurbulence type="fractalNoise" baseFrequency="1.6" numOctaves="1" seed="5" result="s"/>
  <feColorMatrix in="s" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -2.2 1.35" result="m"/>
  <feComposite in="d" in2="m" operator="in"/>
</filter>
<filter id="inkedge" x="-2%" y="-2%" width="104%" height="104%">
  <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="2" result="t"/>
  <feDisplacementMap in="SourceGraphic" in2="t" scale="3.5" xChannelSelector="R" yChannelSelector="G"/>
</filter>
<filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
  <feGaussianBlur stdDeviation="18" result="b"/>
  <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>
<filter id="softglow" x="-100%" y="-100%" width="300%" height="300%">
  <feGaussianBlur stdDeviation="40"/>
</filter>
"""


def _figure(x: float, y: float, h: float, fill: str = "#0b0b0b") -> str:
    """A tiny walking man, h px tall, feet at (x, y)."""
    s = h / 100.0
    return (f'<g transform="translate({x},{y}) scale({s})" fill="{fill}">'
            '<circle cx="0" cy="-88" r="9"/>'
            '<path d="M-8,-78 L8,-78 L10,-40 L4,-38 L2,-60 L-2,-60 L-4,-38 L-10,-40 Z"/>'
            '<path d="M-4,-40 L-14,0 L-8,0 L0,-30 Z"/><path d="M4,-40 L12,-2 L18,-2 L6,-36 Z"/>'
            '<path d="M-8,-74 L-16,-50 L-12,-48 L-4,-70 Z"/><path d="M8,-74 L15,-52 L11,-50 L4,-70 Z"/>'
            '</g>')


def _eye(cx: float, cy: float, w: float, ink: str, iris: str, glint: str, alpha: float = 1.0) -> str:
    """A calm eye painted rather than outlined: a shadowed sclera, the lid crease
    above, a fibred iris with a small warm sun reflected in it, a soft lower lid."""
    hw, hh = w / 2, w * 0.2
    uid = f"e{int(cx)}{int(cy)}"
    lid = (f"M{cx-hw},{cy} C{cx-hw*0.5},{cy-hh*1.5} {cx+hw*0.5},{cy-hh*1.5} {cx+hw},{cy}"
           f" C{cx+hw*0.45},{cy+hh*1.05} {cx-hw*0.45},{cy+hh*1.05} {cx-hw},{cy} Z")
    r = hh * 1.05
    fibres = "".join(
        f'<line x1="{cx}" y1="{cy-hh*0.05}" x2="{cx + r*0.95*__import__("math").cos(a/24*6.283):.1f}" '
        f'y2="{cy-hh*0.05 + r*0.95*__import__("math").sin(a/24*6.283):.1f}" stroke="#ffffff" stroke-width="1.6" opacity="0.18"/>'
        for a in range(24))
    return f"""
<g opacity="{alpha}">
  <defs>
    <radialGradient id="scl{uid}" cx="0.5" cy="0.55" r="0.62"><stop offset="0" stop-color="#ece6dc"/><stop offset="0.7" stop-color="#c9c4c4"/><stop offset="1" stop-color="#6f7894"/></radialGradient>
    <clipPath id="clip{uid}"><path d="{lid}"/></clipPath>
    <filter id="blur{uid}" x="-30%" y="-80%" width="160%" height="260%"><feGaussianBlur stdDeviation="9"/></filter>
  </defs>
  <path d="M{cx-hw*1.08},{cy-hh*0.55} C{cx-hw*0.45},{cy-hh*2.35} {cx+hw*0.5},{cy-hh*2.3} {cx+hw*1.08},{cy-hh*0.5}"
        stroke="#02051a" stroke-width="{hh*0.9:.0f}" fill="none" opacity="0.38" filter="url(#blur{uid})"/>
  <path d="M{cx-hw*0.98},{cy-hh*1.75} C{cx-hw*0.35},{cy-hh*2.6} {cx+hw*0.45},{cy-hh*2.5} {cx+hw*1.0},{cy-hh*1.65}"
        stroke="{ink}" stroke-width="4" fill="none" stroke-linecap="round" opacity="0.55"/>
  <path d="{lid}" fill="url(#scl{uid})"/>
  <g clip-path="url(#clip{uid})">
    <circle cx="{cx}" cy="{cy-hh*0.05}" r="{r}" fill="{iris}"/>
    {fibres}
    <circle cx="{cx}" cy="{cy-hh*0.05}" r="{r}" fill="none" stroke="#0a1230" stroke-width="5" opacity="0.55"/>
    <circle cx="{cx}" cy="{cy-hh*0.05}" r="{r*0.4}" fill="#070b1e"/>
    <circle cx="{cx+r*0.28}" cy="{cy-hh*0.32}" r="{r*0.13}" fill="{glint}" filter="url(#glow)" opacity="0.95"/>
    <circle cx="{cx-r*0.3}" cy="{cy-hh*0.38}" r="{r*0.07}" fill="#ffffff" opacity="0.85"/>
    <path d="M{cx-hw},{cy-hh*1.6} L{cx+hw},{cy-hh*1.6} L{cx+hw},{cy-hh*0.25} C{cx+hw*0.4},{cy-hh*0.75} {cx-hw*0.4},{cy-hh*0.75} {cx-hw},{cy-hh*0.25} Z"
          fill="#050a26" opacity="0.32" filter="url(#blur{uid})"/>
  </g>
  <path d="M{cx-hw},{cy} C{cx-hw*0.5},{cy-hh*1.5} {cx+hw*0.5},{cy-hh*1.5} {cx+hw},{cy}" stroke="{ink}" stroke-width="5" fill="none" stroke-linecap="round"/>
  <path d="M{cx-hw*0.85},{cy+hh*0.32} C{cx-hw*0.4},{cy+hh*0.98} {cx+hw*0.4},{cy+hh*0.98} {cx+hw*0.85},{cy+hh*0.32}" stroke="{ink}" stroke-width="2.2" fill="none" opacity="0.45"/>
</g>"""


def _title_block(color: str, y: int, rough: bool = True, the_script: bool = False) -> str:
    f = ' filter="url(#inkedge)"' if rough else ""
    the = (f'<text x="{W/2}" y="{y}" text-anchor="middle" font-family="EBG" font-style="italic" '
           f'font-size="150" fill="{color}"{f}>The</text>') if the_script else ""
    y1 = y + (185 if the_script else 0)
    return (the +
            f'<text x="{W/2}" y="{y1}" text-anchor="middle" font-family="Cinzel" font-size="196" '
            f'letter-spacing="34" fill="{color}"{f}>STOIC</text>'
            f'<text x="{W/2}" y="{y1+225}" text-anchor="middle" font-family="Cinzel" font-size="196" '
            f'letter-spacing="34" fill="{color}"{f}>RESET</text>')


def cover_a() -> str:
    """The Shore: surf seen from above, a great red sun, a man walking at its edge."""
    bands = []
    xs = [(140, "#0d0d0d", 300), (420, "#3c5a70", 120), (560, "#0b0b0b", 220), (760, "#d6cfc2", 26)]
    for i, (x, col, wid) in enumerate(xs):
        d = (f"M{x},-60 C{x+90},420 {x-110},820 {x+40},1250 C{x+160},1640 {x-70},1980 {x+30},2620 "
             f"L{x+wid},2620 C{x+wid-50},1990 {x+wid+150},1660 {x+wid+20},1260 "
             f"C{x+wid-120},830 {x+wid+70},440 {x+wid-10},-60 Z")
        bands.append(f'<path d="{d}" fill="{col}" filter="url(#{"spray" if i == 3 else "rough"})"/>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>{GRAIN}
  <linearGradient id="ochre" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a27a43"/><stop offset="1" stop-color="#7b5a2f"/></linearGradient>
  <radialGradient id="sun" cx="0.45" cy="0.45" r="0.6"><stop offset="0" stop-color="#ff5a2a"/><stop offset="0.7" stop-color="#e8401d"/><stop offset="1" stop-color="#c12c12"/></radialGradient>
</defs>
<rect width="{W}" height="{H}" fill="url(#ochre)" filter="url(#grain)"/>
<circle cx="1060" cy="1360" r="560" fill="url(#sun)" filter="url(#spray)"/>
<circle cx="1060" cy="1360" r="530" fill="url(#sun)" filter="url(#grain)"/>
{''.join(bands)}
{_figure(905, 1700, 74)}
<rect width="{W}" height="{H}" fill="#000" opacity="0.06" filter="url(#grain)"/>
<text x="{W/2}" y="300" text-anchor="middle" font-family="Cinzel" font-size="150" letter-spacing="40" fill="#efe7d8" filter="url(#inkedge)">THE STOIC</text>
<text x="{W/2}" y="470" text-anchor="middle" font-family="Cinzel" font-size="150" letter-spacing="40" fill="#efe7d8" filter="url(#inkedge)">RESET</text>
<text x="1495" y="1180" font-family="EBG" font-style="italic" font-size="64" fill="#efe7d8" transform="rotate(90 1495 1180)">a novel in thirty days</text>
<text x="{W/2}" y="2350" text-anchor="middle" font-family="Cinzel" font-size="104" letter-spacing="26" fill="#efe7d8" filter="url(#inkedge)">FORGED IN</text>
<text x="{W/2}" y="2480" text-anchor="middle" font-family="Cinzel" font-size="104" letter-spacing="26" fill="#efe7d8" filter="url(#inkedge)">STOICISM</text>
</svg>"""


def cover_b() -> str:
    """The Watcher: calm eyes over a night of lamps; a man on the road toward them."""
    swirls = "".join(
        f'<path d="M{-100 + i*60},{300 + i*140} C{400 + i*40},{120 + i*90} {900 - i*30},{520 + i*60} {1700},{260 + i*170}" '
        f'stroke="#c9d3ff" stroke-width="2" fill="none" opacity="{0.14 - i*0.012}"/>' for i in range(9))
    lights = []
    import random
    rnd = random.Random(4)
    for i in range(120):
        x = rnd.uniform(80, 1520)
        y = rnd.uniform(1930, 2330) - (abs(x - 800) / 800) * 120
        r = rnd.choice([4, 5, 6, 8, 10, 14])
        col = rnd.choice(["#ffd75e", "#ffb347", "#ff7a3d", "#ffe9a3", "#9fe7ff", "#ff5d5d"])
        lights.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="{col}" opacity="0.9" filter="url(#glow)"/>')
    cols = "".join(
        f'<rect x="{200 + i*150}" y="{1960 - (i % 3) * 30}" width="38" height="{260 + (i % 3) * 30}" fill="#060a22" opacity="0.92"/>'
        for i in range(9))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>{GRAIN}
  <linearGradient id="night" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2238a0"/><stop offset="0.55" stop-color="#1a2a7c"/><stop offset="1" stop-color="#0b1240"/></linearGradient>
  <radialGradient id="iris" cx="0.4" cy="0.35" r="0.7"><stop offset="0" stop-color="#cfe3f1"/><stop offset="0.6" stop-color="#7ea4c4"/><stop offset="1" stop-color="#3d5f86"/></radialGradient>
</defs>
<rect width="{W}" height="{H}" fill="url(#night)" filter="url(#grain)"/>
{swirls}
{_eye(545, 1060, 400, "#060b26", "url(#iris)", "#ff9a3c")}
{_eye(1055, 1060, 400, "#060b26", "url(#iris)", "#ff9a3c")}
<rect x="552" y="1170" width="7" height="330" rx="3" fill="#7ff0d0" opacity="0.85" filter="url(#glow)"/>
<path d="M0,2140 C400,2060 1200,2060 1600,2140 L1600,2560 L0,2560 Z" fill="#070c2c"/>
<path d="M120,1990 L1480,1990 L1500,2040 L100,2040 Z" fill="#060a22"/>
{cols}
<path d="M760,2560 L790,2160 L810,2160 L840,2560 Z" fill="#1f2a66" opacity="0.8"/>
{''.join(lights)}
{_figure(800, 2420, 70, "#04061a")}
<text x="{W/2}" y="300" text-anchor="middle" font-family="EBG" font-style="italic" font-size="150" fill="#f6d64a" filter="url(#inkedge)">The</text>
<text x="{W/2}" y="500" text-anchor="middle" font-family="Cinzel" font-size="190" letter-spacing="22" fill="#f6d64a" filter="url(#inkedge)">STOIC RESET</text>
<text x="{W/2}" y="590" text-anchor="middle" font-family="EBG" font-style="italic" font-size="62" fill="#e9e3ff" opacity="0.92">a novel in thirty days</text>
<text x="{W/2}" y="2510" text-anchor="middle" font-family="Cinzel" font-size="84" letter-spacing="18" fill="#f6d64a" filter="url(#inkedge)">FORGED IN STOICISM</text>
</svg>"""


def cover_c() -> str:
    """The Red Sun at Night: the watcher's eyes faint in a night sky, a red sun
    rising from a dark sea, a man on the shore."""
    sea = "".join(
        f'<path d="M-60,{1630 + i*58} C300,{1600 + i*58} 600,{1660 + i*58} 900,{1625 + i*58} C1200,{1590 + i*58} 1400,{1650 + i*58} 1660,{1620 + i*58}" '
        f'stroke="{"#c9c2b4" if i % 4 == 3 else "#24345a"}" stroke-width="{6 if i % 4 == 3 else 22}" fill="none" '
        f'opacity="{0.55 if i % 4 == 3 else 0.85}" filter="url(#rough)"/>' for i in range(16))
    import random
    rnd = random.Random(9)
    stars = "".join(f'<circle cx="{rnd.uniform(0,1600):.0f}" cy="{rnd.uniform(560,1400):.0f}" r="{rnd.choice([1.5,2,2.5,3])}" fill="#fff6dc" opacity="{rnd.uniform(0.35,0.9):.2f}"/>' for _ in range(160))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>{GRAIN}
  <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0c1446"/><stop offset="0.5" stop-color="#1c2a78"/><stop offset="0.62" stop-color="#3a2f6a"/><stop offset="0.66" stop-color="#7a3a3a"/></linearGradient>
  <radialGradient id="sun2" cx="0.5" cy="0.4" r="0.6"><stop offset="0" stop-color="#ff6a2c"/><stop offset="0.75" stop-color="#e3401c"/><stop offset="1" stop-color="#b92a12"/></radialGradient>
  <radialGradient id="iris2" cx="0.4" cy="0.35" r="0.7"><stop offset="0" stop-color="#d9e6f4"/><stop offset="1" stop-color="#5a7aa3"/></radialGradient>
  <clipPath id="above"><rect x="0" y="0" width="{W}" height="1640"/></clipPath>
</defs>
<rect width="{W}" height="{H}" fill="url(#sky)" filter="url(#grain)"/>
{stars}
{_eye(560, 900, 330, "#d7dcff", "url(#iris2)", "#ff8a3c", 0.32)}
{_eye(1040, 900, 330, "#d7dcff", "url(#iris2)", "#ff8a3c", 0.32)}
<circle cx="{W/2}" cy="1640" r="560" fill="#ff5a2a" opacity="0.35" filter="url(#softglow)" clip-path="url(#above)"/>
<g clip-path="url(#above)"><circle cx="{W/2}" cy="1640" r="470" fill="url(#sun2)" filter="url(#spray)"/></g>
<rect x="0" y="1600" width="{W}" height="{H-1600}" fill="#0e1636"/>
{sea}
<path d="M0,2280 C300,2240 700,2300 1000,2260 C1250,2230 1450,2270 1600,2250 L1600,2560 L0,2560 Z" fill="#05070f" filter="url(#rough)"/>
{_figure(800, 1606, 70, "#05070f")}
<text x="{W/2}" y="330" text-anchor="middle" font-family="Cinzel" font-size="176" letter-spacing="30" fill="#f2c95c" filter="url(#inkedge)">THE STOIC</text>
<text x="{W/2}" y="520" text-anchor="middle" font-family="Cinzel" font-size="176" letter-spacing="30" fill="#f2c95c" filter="url(#inkedge)">RESET</text>
<text x="{W/2}" y="612" text-anchor="middle" font-family="EBG" font-style="italic" font-size="60" fill="#efe7d8" opacity="0.9">a novel in thirty days</text>
<text x="{W/2}" y="2470" text-anchor="middle" font-family="Cinzel" font-size="80" letter-spacing="18" fill="#efe7d8" filter="url(#inkedge)">FORGED IN STOICISM</text>
</svg>"""


COVERS = {"a_shore": cover_a, "b_watcher": cover_b, "c_red_sun": cover_c}
