#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Genera los iconos SVG de RedAire (64×64) con un estilo común.

Lenguaje visual:
* conducto de chapa: gradiente gris azulado con borde oscuro;
* aire de impulsión: azul cian; acción (lápiz, cursor): naranja; cálculo correcto: verde;
* insignia redonda abajo a la derecha para la acción (+, actualizar, €, ?...).

Uso: python3 tools/make_icons.py  (escribe icons/*.svg)
"""
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons")

INK = "#263340"          # contorno
STEEL1, STEEL2 = "#dfe7ee", "#8ea2b4"
AIR = "#1f97e8"
AIR2 = "#7cc9ff"
ORANGE, ORANGE2 = "#ff9a2e", "#d96a00"
GREEN, GREEN2 = "#3ccf7a", "#1f9a55"
RED = "#e8483b"
PAPER = "#ffffff"
PAPER2 = "#e9eef3"

DEFS = f"""<defs>
<linearGradient id="st" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{STEEL1}"/><stop offset="1" stop-color="{STEEL2}"/></linearGradient>
<linearGradient id="stv" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{STEEL1}"/><stop offset="1" stop-color="{STEEL2}"/></linearGradient>
<linearGradient id="air" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{AIR2}"/><stop offset="1" stop-color="{AIR}"/></linearGradient>
<linearGradient id="or" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffc06b"/><stop offset="1" stop-color="{ORANGE2}"/></linearGradient>
<linearGradient id="gr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7ff0aa"/><stop offset="1" stop-color="{GREEN2}"/></linearGradient>
<linearGradient id="pa" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{PAPER}"/><stop offset="1" stop-color="{PAPER2}"/></linearGradient>
<linearGradient id="bl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5fb8ff"/><stop offset="1" stop-color="#1667b8"/></linearGradient>
<linearGradient id="rd" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff7d70"/><stop offset="1" stop-color="#b8281d"/></linearGradient>
<linearGradient id="pu" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#b79cff"/><stop offset="1" stop-color="#5b3cc4"/></linearGradient>
</defs>"""


def svg(body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
            f'{DEFS}{body}</svg>')


# --- piezas ------------------------------------------------------------------------------
def duct_h(x, y, w, h=14):
    """Conducto horizontal con brillo y juntas."""
    j = "".join(f'<path d="M{x + k} {y}v{h}" stroke="{INK}" stroke-opacity=".35" stroke-width="1"/>'
                for k in range(12, w - 4, 12))
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="2" fill="url(#st)" stroke="{INK}" stroke-width="2"/>'
            f'<path d="M{x + 3} {y + 3.5}h{w - 6}" stroke="#fff" stroke-opacity=".8" stroke-width="2" stroke-linecap="round"/>{j}')


def duct_v(x, y, h, w=14):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="2" fill="url(#stv)" stroke="{INK}" stroke-width="2"/>'
            f'<path d="M{x + 3.5} {y + 3}v{h - 6}" stroke="#fff" stroke-opacity=".8" stroke-width="2" stroke-linecap="round"/>')


def arrow(x1, y1, x2, y2, color=AIR, w=3.5):
    import math
    a = math.atan2(y2 - y1, x2 - x1)
    hx, hy = x2 - 7 * math.cos(a), y2 - 7 * math.sin(a)
    px, py = -math.sin(a) * 5, math.cos(a) * 5
    return (f'<path d="M{x1} {y1}L{hx:.1f} {hy:.1f}" stroke="{color}" stroke-width="{w}" stroke-linecap="round"/>'
            f'<path d="M{x2} {y2}L{hx + px:.1f} {hy + py:.1f}L{hx - px:.1f} {hy - py:.1f}Z" fill="{color}"/>')


def badge(kind, cx=50, cy=50, r=11):
    """Insignia redonda: plus, refresh, check, euro, q, down, link, star."""
    fill = {"plus": "url(#gr)", "refresh": "url(#bl)", "check": "url(#gr)", "euro": "url(#or)",
            "q": "url(#bl)", "down": "url(#gr)", "link": "url(#or)", "star": "url(#or)",
            "resize": "url(#pu)", "dxf": "url(#rd)", "pdf": "url(#rd)", "info": "url(#bl)"}[kind]
    b = f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="#fff" stroke-width="2.5"/>'
    w = 'stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none"'
    if kind == "plus":
        b += f'<path d="M{cx - 5} {cy}h10M{cx} {cy - 5}v10" {w}/>'
    elif kind == "refresh":
        b += (f'<path d="M{cx + 5.5} {cy + 1}A5.8 5.8 0 1 1 {cx + 3} {cy - 4.6}" {w}/>'
              f'<path d="M{cx + 4.2} {cy - 9}l-.6 4.8 4.8.4" {w}/>')
    elif kind == "check":
        b += f'<path d="M{cx - 5} {cy}l3.5 3.5 6.5-7" {w}/>'
    elif kind == "euro":
        b += (f'<path d="M{cx + 4.5} {cy - 4.5}a5.5 5.5 0 1 0 0 9" {w}/>'
              f'<path d="M{cx - 6.5} {cy - 1.5}h7M{cx - 6.5} {cy + 2}h6" stroke="#fff" stroke-width="2" stroke-linecap="round"/>')
    elif kind == "q":
        b += (f'<path d="M{cx - 3.5} {cy - 3}a3.5 3.5 0 1 1 4.5 3.3c-1 .4-1 1.2-1 2.2" {w}/>'
              f'<circle cx="{cx}" cy="{cy + 6}" r="1.6" fill="#fff"/>')
    elif kind == "down":
        b += f'<path d="M{cx} {cy - 6}v10M{cx - 4.5} {cy}l4.5 4.5 4.5-4.5" {w}/>'
    elif kind == "link":
        b += (f'<path d="M{cx - 1} {cy + 3}l-2 2a3 3 0 0 1-4-4l2-2M{cx + 1} {cy - 3}l2-2a3 3 0 0 1 4 4l-2 2M{cx - 2.5} {cy + 2.5}l5-5" {w}/>')
    elif kind == "star":
        b += (f'<path d="M{cx} {cy - 6}l1.8 3.8 4.2.5-3.1 2.9.8 4.1-3.7-2-3.7 2 .8-4.1-3.1-2.9 4.2-.5z" '
              f'fill="#fff"/>')
    elif kind == "resize":
        b += (f'<path d="M{cx - 6} {cy}h12M{cx - 6} {cy}l3-3M{cx - 6} {cy}l3 3M{cx + 6} {cy}l-3-3M{cx + 6} {cy}l-3 3" '
              f'stroke="#fff" stroke-width="2.5" stroke-linecap="round" fill="none"/>')
    elif kind == "info":
        b += (f'<circle cx="{cx}" cy="{cy - 5}" r="1.8" fill="#fff"/>'
              f'<path d="M{cx} {cy - 1}v7" stroke="#fff" stroke-width="3" stroke-linecap="round"/>')
    elif kind == "pdf":
        b += (f'<text x="{cx}" y="{cy + 3}" font-family="DejaVu Sans,Arial" font-weight="bold" font-size="8.5" '
              f'text-anchor="middle" fill="#fff">PDF</text>')
    elif kind == "dxf":
        b += (f'<text x="{cx}" y="{cy + 3}" font-family="DejaVu Sans,Arial" font-weight="bold" font-size="8.5" '
              f'text-anchor="middle" fill="#fff">DXF</text>')
    return b


def grille(x, y, w, h, slats=4):
    s = "".join(f'<path d="M{x + 3} {y + 3 + (h - 6) * (k + .5) / slats:.1f}h{w - 6}" stroke="{INK}" stroke-width="1.8" '
                f'stroke-linecap="round"/>' for k in range(slats))
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="2.5" fill="url(#pa)" stroke="{INK}" stroke-width="2"/>{s}')


def paper(x=12, y=6, w=36, h=48, fold=10):
    return (f'<path d="M{x} {y}h{w - fold}l{fold} {fold}v{h - fold}h-{w}z" fill="url(#pa)" stroke="{INK}" '
            f'stroke-width="2" stroke-linejoin="round"/>'
            f'<path d="M{x + w - fold} {y}v{fold}h{fold}" fill="#cfd8e0" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>')


def fan(cx, cy, r):
    blades = ""
    for k in range(5):
        blades += (f'<path d="M{cx} {cy}q{r * .15:.1f} -{r * .9:.1f} {r * .75:.1f} -{r * .55:.1f}q-{r * .25:.1f} {r * .35:.1f} '
                   f'-{r * .75:.1f} {r * .55:.1f}z" fill="url(#bl)" stroke="{INK}" stroke-width="1.2" '
                   f'transform="rotate({k * 72} {cx} {cy})"/>')
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#eaf4fb" stroke="{INK}" stroke-width="2"/>{blades}'
            f'<circle cx="{cx}" cy="{cy}" r="{r * .18:.1f}" fill="{INK}"/>')


def pencil(x, y, s=1.0):
    return (f'<g transform="translate({x} {y}) scale({s}) rotate(45)">'
            f'<rect x="-4.5" y="-22" width="9" height="18" rx="1.5" fill="url(#or)" stroke="{INK}" stroke-width="1.8"/>'
            f'<rect x="-4.5" y="-25" width="9" height="4" rx="1" fill="#ff6b8a" stroke="{INK}" stroke-width="1.8"/>'
            f'<path d="M-4.5 -4l4.5 9 4.5-9z" fill="#ffe2b8" stroke="{INK}" stroke-width="1.8" stroke-linejoin="round"/>'
            f'<path d="M-1.6 2l1.6 3 1.6-3z" fill="{INK}"/></g>')


def gauge(cx, cy, r, needle=-35):
    import math
    a = math.radians(needle - 90)
    nx, ny = cx + math.cos(a) * r * .72, cy + math.sin(a) * r * .72
    ticks = ""
    for k in range(-60, 61, 30):
        t = math.radians(k - 90)
        ticks += (f'<path d="M{cx + math.cos(t) * r * .78:.1f} {cy + math.sin(t) * r * .78:.1f}'
                  f'L{cx + math.cos(t) * r * .92:.1f} {cy + math.sin(t) * r * .92:.1f}" stroke="{INK}" stroke-width="1.6"/>')
    arc_g = (f'<path d="M{cx + math.cos(math.radians(-150)) * r * .85:.1f} {cy + math.sin(math.radians(-150)) * r * .85:.1f}'
             f'A{r * .85:.1f} {r * .85:.1f} 0 0 1 {cx + math.cos(math.radians(-90)) * r * .85:.1f} {cy - r * .85:.1f}" '
             f'stroke="{GREEN}" stroke-width="3" fill="none"/>')
    arc_r = (f'<path d="M{cx + math.cos(math.radians(-50)) * r * .85:.1f} {cy + math.sin(math.radians(-50)) * r * .85:.1f}'
             f'A{r * .85:.1f} {r * .85:.1f} 0 0 1 {cx + math.cos(math.radians(-30)) * r * .85:.1f} {cy + math.sin(math.radians(-30)) * r * .85:.1f}" '
             f'stroke="{RED}" stroke-width="3" fill="none"/>')
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#pa)" stroke="{INK}" stroke-width="2.2"/>{arc_g}{arc_r}{ticks}'
            f'<path d="M{cx} {cy}L{nx:.1f} {ny:.1f}" stroke="{RED}" stroke-width="2.6" stroke-linecap="round"/>'
            f'<circle cx="{cx}" cy="{cy}" r="3" fill="{INK}"/>')


def iso_cube(cx, cy, s, top="#9fd3ff", left="#5aa9e6", right="#2f7fc4"):
    h = s * .58
    return (f'<path d="M{cx} {cy - s}l{s} {h}l-{s} {h}l-{s} -{h}z" fill="{top}" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
            f'<path d="M{cx - s} {cy - s + h}l{s} {h}v{s}l-{s} -{h}z" fill="{left}" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
            f'<path d="M{cx + s} {cy - s + h}l-{s} {h}v{s}l{s} -{h}z" fill="{right}" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>')


# --- iconos ------------------------------------------------------------------------------
ICONS = {}

# Bancos hermanos
ICONS["RedAgua"] = svg(
    "".join(f'<rect x="4" y="{y}" width="56" height="10" rx="5" fill="{c}" stroke="{INK}" stroke-width="2"/>'
            for y, c in ((14, "#e8483b"), (40, "#1f97e8")))
    + arrow(14, 19, 50, 19, "#fff", 2.6) + arrow(50, 45, 14, 45, "#fff", 2.6)
    + f'<path d="M32 26c-3 4-5 6.5-5 9a5 5 0 0 0 10 0c0-2.5-2-5-5-9z" fill="url(#bl)" stroke="{INK}" stroke-width="1.6"/>')
ICONS["RedGas"] = svg(
    f'<rect x="4" y="38" width="56" height="12" rx="6" fill="#ffd400" stroke="{INK}" stroke-width="2"/>'
    + f'<rect x="26" y="30" width="12" height="10" fill="#ffd400" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M32 4c6 8 12 12 12 19a12 12 0 0 1-24 0c0-5 3-8 5-11 1 4 3 6 5 6-1-5 0-9 2-14z" fill="url(#or)" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + '<path d="M32 16c3 4 5 6 5 9a5 5 0 0 1-10 0c0-2 2-4 5-9z" fill="#ffe58a"/>')

# Edificio
ICONS["RedAire_Floors"] = svg(
    "".join(f'<path d="M6 {y}l26-10 26 10-26 10z" fill="{c}" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
            for y, c in ((46, "#c9d6e2"), (33, "#dfe8f0"), (20, "#ffffff")))
    + f'<path d="M18 16l6-2.3M26 22l9-3.5M34 17l7-2.6" stroke="{AIR}" stroke-width="2.2" stroke-linecap="round"/>'
    + badge("dxf"))

ICONS["RedAire_AlignFloors"] = svg(
    "".join(f'<path d="M6 {y}l26-10 26 10-26 10z" fill="{c}" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
            for y, c in ((48, "#c9d6e2"), (18, "#ffffff")))
    + "".join(f'<path d="M{x} {y}v30" stroke="{AIR}" stroke-width="2.6" stroke-dasharray="4 3" stroke-linecap="round"/>'
              f'<rect x="{x - 3}" y="{y - 3}" width="6" height="6" fill="{AIR}"/>'
              f'<rect x="{x - 3}" y="{y + 27}" width="6" height="6" fill="{AIR}"/>'
              for x, y in ((20, 18), (32, 13), (44, 18))))

ICONS["RedAire_Organizer"] = svg(
    f'<rect x="6" y="6" width="16" height="12" rx="2" fill="#dfe8f0" stroke="{INK}" stroke-width="2"/>'
    + "".join(f'<rect x="{x}" y="{y}" width="24" height="10" rx="2" fill="#ffffff" stroke="{INK}" stroke-width="2"/>'
              for x, y in ((30, 22), (30, 38)))
    + f'<path d="M14 18v27h16M14 27h16" fill="none" stroke="{INK}" stroke-width="2"/>'
    + f'<circle cx="50" cy="12" r="6" fill="none" stroke="{AIR}" stroke-width="2.4"/>'
    + f'<circle cx="50" cy="12" r="2" fill="{AIR}"/>')

ICONS["RedAire_Components"] = svg(
    "".join(f'<rect x="{x}" y="{y}" width="20" height="20" rx="3" fill="{c}" stroke="{INK}" stroke-width="2"/>'
            for x, y, c in ((8, 8, "#ffffff"), (36, 8, "#dfe8f0"), (8, 36, "#dfe8f0"), (36, 36, "#ffffff")))
    + f'<path d="M18 13v10M13 18h10" stroke="{AIR}" stroke-width="2.4" stroke-linecap="round"/>')

ICONS["RedAire_Balance"] = svg(
    f'<path d="M32 8v44M14 52h36" stroke="{INK}" stroke-width="2.6" stroke-linecap="round"/>'
    + f'<path d="M10 18h44" stroke="{INK}" stroke-width="2.6" stroke-linecap="round"/>'
    + f'<path d="M10 18l-6 14h12zM54 18l-6 14h12z" fill="#dfe8f0" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + f'<circle cx="32" cy="18" r="4" fill="{AIR}"/>')

ICONS["RedAire_Clash"] = svg(
    duct_h(4, 22, 56)
    + f'<rect x="26" y="6" width="12" height="52" rx="2" fill="#c9d6e2" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M24 24l16 16M40 24l-16 16" stroke="#d62828" stroke-width="3.4" stroke-linecap="round"/>')

ICONS["RedAire_FireDampers"] = svg(
    duct_h(4, 22, 56)
    + f'<rect x="27" y="4" width="10" height="56" rx="1" fill="#e9c46a" stroke="{INK}" stroke-width="2"/>'
    + '<path d="M32 30c-5 6-1 11 0 13 1-2 5-7 0-13zM32 36c-2 3 0 5 0 6 1-1 2-3 0-6z" fill="#d62828"/>')

ICONS["RedAire_FireSectors"] = svg(
    f'<path d="M6 8h28v22H6z" fill="#f4a98a" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M34 8h24v48H34z" fill="#b9dcc2" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M6 30h28v26H6z" fill="#dfe8f0" stroke="{INK}" stroke-width="2"/>'
    + '<path d="M34 8v22H6" fill="none" stroke="#d62828" stroke-width="4.4"/>'
    + '<path d="M20 34c-8 9-3 18 0 20 3-2 8-11 0-20zM20 43c-3 4-1 8 0 9 1-1 3-5 0-9z" fill="#d62828"/>')

ICONS["RedAire_Ambiente"] = svg(
    f'<rect x="6" y="20" width="52" height="34" rx="3" fill="#dfe8f0" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M4 22L32 6l28 16" fill="none" stroke="{INK}" stroke-width="2.6" stroke-linejoin="round"/>'
    + f'<rect x="14" y="36" width="14" height="10" rx="3" fill="#ffffff" stroke="{INK}" stroke-width="2"/>'
    + f'<rect x="36" y="36" width="14" height="10" rx="3" fill="#ffffff" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M12 28h40" stroke="{AIR}" stroke-width="2.4" stroke-dasharray="4 3"/>')

ICONS["RedAire_Start"] = svg(
    f'<path d="M12 4h28l12 12v44H12z" fill="#ffffff" stroke="{INK}" stroke-width="2.2" stroke-linejoin="round"/>'
    + f'<path d="M40 4v12h12" fill="none" stroke="{INK}" stroke-width="2.2" stroke-linejoin="round"/>'
    + f'<text x="32" y="46" font-family="Arial" font-weight="bold" font-size="26" text-anchor="middle" '
      f'fill="{AIR}">?</text>')

# Trazado
ICONS["RedAire_Network"] = svg(
    duct_h(4, 12, 44) + duct_v(30, 20, 36) + duct_h(36, 40, 24, 12)
    + f'<rect x="2" y="9" width="12" height="20" rx="2" fill="url(#bl)" stroke="{INK}" stroke-width="2"/>'
    + arrow(18, 19, 28, 19, "#fff", 2.6) + badge("plus"))
ICONS["RedAire_Route"] = svg(
    duct_h(4, 44, 30) + duct_v(20, 16, 34) + duct_h(20, 12, 18, 12) + pencil(45, 38, 0.85))
ICONS["RedAire_Branch"] = svg(            # ramal: conducto principal y derivación en te desde su mitad
    duct_h(2, 40, 60) + duct_v(22, 10, 32) + arrow(29, 30, 29, 12, AIR, 3) + pencil(50, 18, 0.7))
ICONS["RedAire_Guide"] = svg(             # pasos: lista numerada con el primero hecho y el siguiente marcado
    paper(8, 4, 40, 54)
    + f'<circle cx="17" cy="20" r="4.5" fill="url(#gr)" stroke="{INK}" stroke-width="1.5"/>'
    + '<path d="M15 20l1.6 1.6 3-3.2" stroke="#fff" stroke-width="1.8" fill="none" stroke-linecap="round"/>'
    + f'<path d="M25 20h15" stroke="{INK}" stroke-width="2.5" stroke-linecap="round" stroke-opacity=".5"/>'
    + f'<circle cx="17" cy="32" r="4.5" fill="url(#or)" stroke="{INK}" stroke-width="1.5"/>'
    + f'<path d="M25 32h15" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
    + f'<circle cx="17" cy="44" r="4.5" fill="#fff" stroke="{INK}" stroke-width="1.5"/>'
    + f'<path d="M25 44h11" stroke="{INK}" stroke-width="2.5" stroke-linecap="round" stroke-opacity=".5"/>'
    + badge("info", 50, 50, 11))
ICONS["RedAire_Source"] = svg(
    f'<rect x="4" y="8" width="44" height="40" rx="4" fill="url(#st)" stroke="{INK}" stroke-width="2"/>'
    + f'<rect x="8" y="12" width="36" height="32" rx="3" fill="#f6f9fb" stroke="{INK}" stroke-opacity=".4"/>'
    + fan(26, 28, 13) + duct_h(48, 21, 14, 14) + arrow(50, 28, 62, 28, AIR, 3))
ICONS["RedAire_Fancoil"] = svg(
    f'<rect x="3" y="16" width="58" height="30" rx="4" fill="url(#st)" stroke="{INK}" stroke-width="2"/>'
    + f'<rect x="7" y="20" width="22" height="22" rx="1.5" fill="#d8eefc" stroke="{INK}" stroke-width="1.6"/>'
    + "".join(f'<path d="M{x} 21v20" stroke="#b5651d" stroke-width="1.6"/>' for x in range(10, 28, 3))
    + f'<path d="M7 26h22M7 31h22M7 36h22" stroke="{AIR}" stroke-width="1.6"/>'
    + fan(45, 31, 11)
    + f'<path d="M14 6v8M10 8l8 4M18 8l-8 4" stroke="{AIR}" stroke-width="2.2" stroke-linecap="round"/>'
    + arrow(18, 50, 18, 62, AIR, 3) + arrow(45, 50, 45, 62, AIR, 3))
ICONS["RedAire_Recovery"] = svg(
    f'<rect x="8" y="8" width="48" height="48" rx="5" fill="url(#st)" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M32 12l20 20-20 20-20-20z" fill="#f6f9fb" stroke="{INK}" stroke-width="1.8" stroke-linejoin="round"/>'
    + f'<path d="M22 22l20 20M42 22l-20 20" stroke="{INK}" stroke-opacity=".25" stroke-width="5"/>'
    + arrow(14, 14, 50, 50, RED, 3.2) + arrow(50, 14, 14, 50, AIR, 3.2))
ICONS["RedAire_Terminal"] = svg(
    grille(8, 10, 40, 28, 4) + arrow(14, 44, 14, 58) + arrow(28, 44, 28, 60) + arrow(42, 44, 42, 58) + badge("plus", 52, 14, 10))
ICONS["RedAire_Diffuser"] = svg(
    f'<path d="M4 20h56l-6 10H10z" fill="url(#st)" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + f'<rect x="20" y="6" width="24" height="14" rx="1.5" fill="url(#stv)" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M14 30h36l-4 6H18z" fill="url(#pa)" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + f'<path d="M20 33h24" stroke="{INK}" stroke-opacity=".5" stroke-width="1.5"/>'
    + arrow(18, 38, 6, 54) + arrow(28, 40, 24, 58) + arrow(36, 40, 40, 58) + arrow(46, 38, 58, 54)
    + badge("plus", 52, 12, 10))
ICONS["RedAire_Flex"] = svg(
    f'<rect x="2" y="6" width="26" height="14" rx="2" fill="url(#st)" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M24 13c14 0 20 6 20 20v6" fill="none" stroke="{INK}" stroke-width="13" stroke-linecap="butt"/>'
    + '<path d="M24 13c14 0 20 6 20 20v6" fill="none" stroke="#e9e6dc" stroke-width="10" stroke-linecap="butt"/>'
    + "".join(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{INK}" stroke-opacity=".55" stroke-width="1.4"/>'
              for x1, y1, x2, y2 in ((29, 8, 29, 18), (34, 9, 33, 19), (38, 11, 36, 20), (42, 15, 38, 22),
                                     (45, 19, 39, 25), (47, 24, 40, 28), (49, 29, 40, 31), (49, 34, 39, 34)))
    + f'<path d="M30 40h28l-4 7H34z" fill="url(#pa)" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + arrow(38, 49, 34, 60) + arrow(50, 49, 54, 60))
ICONS["RedAire_Series"] = svg(
    duct_h(2, 14, 60, 16) + grille(6, 32, 14, 9, 2) + grille(25, 32, 14, 9, 2) + grille(44, 32, 14, 9, 2)
    + arrow(13, 44, 13, 58) + arrow(32, 44, 32, 58) + arrow(51, 44, 51, 58))
ICONS["RedAire_Place"] = svg(
    duct_h(4, 8, 46) + duct_v(20, 16, 14, 12) + grille(10, 30, 32, 16, 3)
    + f'<path d="M50 34l8 20 4-8 8-4z" transform="translate(-8 0)" fill="url(#or)" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>')
ICONS["RedAire_Connect"] = svg(
    duct_h(4, 8, 40) + grille(8, 40, 30, 16, 3)
    + f'<path d="M22 22v14" stroke="{ORANGE}" stroke-width="3" stroke-dasharray="4 3" stroke-linecap="round"/>'
    + badge("link", 50, 46))
ICONS["RedAire_ExtraLoss"] = svg(
    duct_h(2, 22, 60, 20)
    + f'<circle cx="32" cy="32" r="13" fill="#f6f9fb" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M22 40l20-16" stroke="{RED}" stroke-width="5" stroke-linecap="round"/>'
    + f'<circle cx="32" cy="32" r="2.6" fill="{INK}"/>'
    + f'<text x="32" y="16" font-family="DejaVu Sans,Arial" font-weight="bold" font-size="13" text-anchor="middle" fill="{INK}">Δp</text>'
    + arrow(4, 54, 22, 54, AIR, 3) + arrow(42, 54, 60, 54, AIR2, 3))

# Cálculo
ICONS["RedAire_Calculate"] = svg(gauge(30, 32, 24, -30) + badge("check"))
ICONS["RedAire_UpdateResults"] = svg(gauge(30, 32, 24, 15) + badge("refresh"))
ICONS["RedAire_Resize"] = svg(
    f'<rect x="10" y="20" width="24" height="18" rx="2" fill="url(#st)" stroke="{INK}" stroke-width="2" stroke-dasharray="4 2"/>'
    + f'<rect x="6" y="12" width="42" height="34" rx="3" fill="none" stroke="{AIR}" stroke-width="3"/>'
    + arrow(28, 30, 44, 16, AIR, 2.6) + badge("resize"))
ICONS["RedAire_Results"] = svg(
    f'<rect x="6" y="8" width="44" height="40" rx="3" fill="url(#pa)" stroke="{INK}" stroke-width="2"/>'
    + f'<rect x="6" y="8" width="44" height="9" rx="3" fill="url(#bl)" stroke="{INK}" stroke-width="2"/>'
    + "".join(f'<path d="M6 {y}h44" stroke="{INK}" stroke-opacity=".35" stroke-width="1.5"/>' for y in (26, 35))
    + "".join(f'<path d="M{x} 17v31" stroke="{INK}" stroke-opacity=".35" stroke-width="1.5"/>' for x in (20, 35))
    + f'<circle cx="44" cy="44" r="9" fill="#fff" fill-opacity=".8" stroke="{INK}" stroke-width="3"/>'
    + f'<path d="M50.5 50.5l8 8" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>')

ICONS["RedAire_Query"] = svg(
    duct_h(2, 30, 46, 16)
    + f'<circle cx="26" cy="22" r="13" fill="#fff" fill-opacity=".75" stroke="{INK}" stroke-width="3.5"/>'
    + f'<path d="M35.5 31.5l9 9" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
    + '<path d="M19 18a8 8 0 0 1 8-4" stroke="#fff" stroke-width="2.5" stroke-linecap="round" fill="none"/>'
    + badge("info"))
ICONS["RedAire_Warnings"] = svg(
    duct_h(2, 40, 60, 14)
    + f'<path d="M32 4l24 40H8z" fill="url(#or)" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>'
    + f'<path d="M32 17v13" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
    + f'<circle cx="32" cy="37" r="3" fill="{INK}"/>')

ICONS["RedAire_CopyArea"] = svg(
    f'<path d="M4 6h30v22H4z" fill="none" stroke="{INK}" stroke-width="1.8" stroke-dasharray="4 3"/>'
    + duct_h(6, 12, 26, 10)
    + f'<path d="M26 30h32v24H26z" fill="#fff" stroke="{INK}" stroke-width="1.8"/>'
    + duct_h(28, 37, 28, 10)
    + '<path d="M20 30l8 6" stroke="#1667b8" stroke-width="3" stroke-linecap="round"/>'
    + '<path d="M23 37l5-1-1-5" fill="none" stroke="#1667b8" stroke-width="3" stroke-linecap="round"/>'
    + badge("plus", 52, 14, 10))

# Documentos
ICONS["RedAire_Report"] = svg(
    paper(8, 4, 40, 54)
    + "".join(f'<rect x="{x}" y="{58 - 8 - h}" width="6" height="{h}" fill="{c}" stroke="{INK}" stroke-width="1.4"/>'
              for x, h, c in ((14, 10, AIR2), (22, 18, AIR), (30, 26, "#1667b8")))
    + f'<path d="M14 14h20M14 20h26M14 26h16" stroke="{INK}" stroke-opacity=".45" stroke-width="2.2" stroke-linecap="round"/>'
    + badge("check"))
ICONS["RedAire_Labels"] = svg(
    duct_h(2, 30, 52, 14)
    + f'<path d="M8 6h28l8 9-8 9H8z" fill="url(#or)" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + f'<circle cx="36" cy="15" r="2.2" fill="#fff" stroke="{INK}" stroke-width="1.4"/>'
    + f'<text x="20" y="19.5" font-family="DejaVu Sans,Arial" font-weight="bold" font-size="11" text-anchor="middle" fill="{INK}">T3</text>'
    + f'<path d="M20 24v6" stroke="{INK}" stroke-width="2"/>' + badge("dxf"))
ICONS["RedAire_Sheet"] = svg(
    paper(4, 8, 56, 44)
    + f'<path d="M10 14h44v32H10z" fill="none" stroke="{INK}" stroke-width="1.6"/>'
    + '<path d="M14 26h20v8h12" fill="none" stroke="#1667b8" stroke-width="3.2" stroke-linejoin="round"/>'
    + '<path d="M22 22l4 4-4 4" fill="none" stroke="#1667b8" stroke-width="1.8"/>'
    + f'<path d="M34 38h20v8H34zM34 42h20M44 38v8" fill="#fff" stroke="{INK}" stroke-width="1.4"/>'
    + badge("pdf"))
ICONS["RedAire_Joint"] = svg(
    paper(4, 8, 56, 44)
    + '<path d="M10 14h44v32H10zM10 30h16M34 14v12M34 36v10" fill="none" stroke="#b4bcc4" stroke-width="2.4"/>'
    + '<path d="M14 21h34" fill="none" stroke="#1667b8" stroke-width="3.4"/>'
    + '<path d="M18 21v19h14" fill="none" stroke="#d02018" stroke-width="2.6"/>'
    + '<path d="M44 21v14" fill="none" stroke="#1f9a55" stroke-width="2.6"/>'
    + badge("pdf"))
ICONS["RedAire_Workshop"] = svg(
    f'<path d="M6 40l16-26h28l-16 26z" fill="url(#st)" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + f'<path d="M6 40v8h28l16-26v-8" fill="#8ea2b4" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + f'<path d="M34 40v8" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M14 30l6-10M22 30l6-10M30 30l6-10" stroke="{INK}" stroke-opacity=".3" stroke-width="1.5"/>'
    + f'<rect x="30" y="44" width="30" height="9" rx="1.5" fill="#ffd34d" stroke="{INK}" stroke-width="1.8" transform="rotate(-20 45 48)"/>'
    + "".join(f'<path d="M{x} 44v4" stroke="{INK}" stroke-width="1.3" transform="rotate(-20 45 48)"/>' for x in range(34, 60, 4)))
ICONS["RedAire_ExportBC3"] = svg(
    paper(8, 4, 40, 54)
    + "".join(f'<path d="M14 {y}h14M32 {y}h10" stroke="{INK}" stroke-opacity=".45" stroke-width="2.2" stroke-linecap="round"/>'
              for y in (18, 25, 32, 39))
    + f'<path d="M30 46h12" stroke="{INK}" stroke-width="2.6" stroke-linecap="round"/>' + badge("euro"))

# BIM
ICONS["RedAire_BIM"] = svg(
    iso_cube(30, 34, 22, "#e8eef4", "#b9c7d4", "#8ea2b4")
    + f'<path d="M12 40.5l18 10.4 0 -9" stroke="{AIR}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    + f'<path d="M30 42l16-9.3" stroke="{AIR}" stroke-width="5" stroke-linecap="round"/>'
    + badge("plus"))
ICONS["RedAire_IFC"] = svg(
    iso_cube(28, 30, 20)
    + f'<text x="28" y="20.5" font-family="DejaVu Sans,Arial" font-weight="bold" font-size="9" text-anchor="middle" '
      f'fill="{INK}">IFC</text>' + badge("down"))

# Vista y cortes
ICONS["RedAire_CutLine"] = svg(
    duct_h(4, 22, 56, 20)
    + '<path d="M32 4v56" stroke="#d62b2b" stroke-width="3.2" stroke-dasharray="9 3 2 3" stroke-linecap="round"/>'
    + '<path d="M32 6h14M32 58h14" stroke="#d62b2b" stroke-width="3" stroke-linecap="round"/>'
    + '<path d="M50 6l-7-4v8zM50 58l-7-4v8z" fill="#d62b2b"/>'
    + f'<text x="8" y="14" font-family="Arial" font-weight="bold" font-size="13" fill="{INK}">A</text>')
ICONS["RedAire_ExportView"] = svg(
    f'<rect x="4" y="8" width="44" height="34" rx="3" fill="#f6f9fb" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M10 34h14v-12h14" fill="none" stroke="{AIR}" stroke-width="5" stroke-linejoin="round"/>'
    + '<path d="M10 30h14v-12h14" fill="none" stroke="#e0a400" stroke-width="1.6" stroke-dasharray="3 2"/>'
    + f'<path d="M18 48h18l-4-6h-10z" fill="#c9d6e2" stroke="{INK}" stroke-width="1.6" stroke-linejoin="round"/>'
    + badge("dxf"))

# Gimnasio: mancuerna sobre su sala
_MANCUERNA = "".join(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="2" fill="url(#bl)" stroke="{INK}" stroke-width="2"/>'
                     for x, y, w, h in ((14, 28, 36, 7), (10, 20, 8, 23), (46, 20, 8, 23), (5, 25, 5, 13), (54, 25, 5, 13)))
ICONS["RedAire_GymSetup"] = svg(duct_h(6, 4, 52, 10) + _MANCUERNA + badge("info"))
ICONS["RedAire_ArqLocales"] = svg(
    f'<rect x="5" y="7" width="54" height="50" fill="#f6f9fb" stroke="{INK}" stroke-width="3"/>'
    + f'<path d="M34 7v18M34 37v20M34 41h25" fill="none" stroke="{INK}" stroke-width="4"/>'
    + f'<path d="M34 25v12" stroke="{AIR}" stroke-width="3" stroke-dasharray="3 2"/>'
    + f'<path d="M12 57h12M40 7h12" stroke="{AIR}" stroke-width="6"/>')
ICONS["RedAire_TrazarLocal"] = svg(
    f'<rect x="5" y="7" width="54" height="50" fill="#f6f9fb" stroke="{INK}" stroke-width="3"/>'
    + f'<path d="M22 14H12v36M42 14h10v36" fill="none" stroke="{AIR}" stroke-width="5" stroke-linejoin="round"/>'
    + arrow(17, 34, 28, 34) + arrow(47, 34, 36, 34))
ICONS["RedAire_GymCheck"] = svg(duct_h(6, 4, 52, 10) + _MANCUERNA + badge("check"))

# Ayuda y actualización
ICONS["RedAire_Help"] = svg(
    f'<circle cx="32" cy="32" r="26" fill="url(#bl)" stroke="{INK}" stroke-width="2"/>'
    + '<path d="M23 25a9 9 0 1 1 12 8.5c-2.3.9-3 2.4-3 5" stroke="#fff" stroke-width="6" stroke-linecap="round" fill="none"/>'
    + '<circle cx="32" cy="47" r="3.8" fill="#fff"/>')
ICONS["RedAire_CheatSheet"] = svg(
    paper(10, 4, 40, 54)
    + "".join(f'<path d="M17 {y}h{w}" stroke="{INK}" stroke-width="2.4" stroke-linecap="round"/>'
              for y, w in ((18, 20), (27, 26), (36, 16), (45, 22)))
    + badge("star", 48, 48, 11))
ICONS["RedAire_Update"] = svg(
    f'<path d="M18 46a12 12 0 0 1-1-24 16 16 0 0 1 30 3 10 10 0 0 1-1 21z" fill="url(#pa)" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + badge("down", 32, 40, 12))
ICONS["RedAire_Demo"] = svg(
    f'<path d="M4 18h18l4 5h30v29H4z" fill="#ffd34d" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + f'<path d="M4 52l7-22h50l-5 22z" fill="#ffe58a" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    + badge("star", 48, 16, 11))

#: grupos de la barra (para la hoja de muestra)
GROUPS = [
    ("Edificio", ["RedAire_Start", "RedAire_Ambiente", "RedAire_Floors", "RedAire_AlignFloors", "RedAire_Organizer", "RedAire_Components"]),
    ("Trazado", ["RedAire_Guide", "RedAire_Source", "RedAire_Route", "RedAire_Branch", "RedAire_Place",
                 "RedAire_Terminal"]),
    ("Editar red", ["RedAire_Network", "RedAire_Series", "RedAire_Connect", "RedAire_ExtraLoss", "RedAire_CopyArea"]),
    ("Climatización", ["RedAire_Diffuser", "RedAire_Flex", "RedAire_Fancoil", "RedAire_Recovery"]),
    ("Cálculo", ["RedAire_Calculate", "RedAire_UpdateResults", "RedAire_Resize", "RedAire_Results",
                 "RedAire_Query", "RedAire_Warnings", "RedAire_Balance", "RedAire_Clash", "RedAire_FireSectors", "RedAire_FireDampers"]),
    ("Documentos", ["RedAire_Report", "RedAire_Labels", "RedAire_Sheet", "RedAire_Joint", "RedAire_CutLine", "RedAire_ExportView", "RedAire_Workshop",
                    "RedAire_ExportBC3"]),
    ("BIM", ["RedAire_BIM", "RedAire_IFC"]),
    ("Otros", ["RedAire_CheatSheet", "RedAire_Help", "RedAire_Update", "RedAire_Demo"]),
]


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, s in ICONS.items():
        with open(os.path.join(OUT, f"{name}.svg"), "w", encoding="utf-8") as fh:
            fh.write(s)
    print(f"{len(ICONS)} iconos en {OUT}")


if __name__ == "__main__":
    main()
