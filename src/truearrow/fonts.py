"""Measure text with the same font file the diagram ships, so text never spills."""
from __future__ import annotations

import re
import base64
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont

NODE = Path(__file__).parent / "node"
FILES = NODE / "node_modules/@fontsource/inter/files"


@lru_cache
def _font(weight):
    f = TTFont(FILES / f"inter-latin-{weight}-normal.woff")
    return f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm


def width(text, size, weight=400):
    cmap, hmtx, em = _font(weight)
    fallback = hmtx[cmap[ord("M")]][0]
    return sum(hmtx[cmap[ord(c)]][0] if ord(c) in cmap else fallback for c in text) * size / em


def wrap(text, size, weight, limit):
    lines, cur = [], ""
    for word in text.split():
        while width(word, size, weight) > limit:  # a long identifier: break after _ . or before a Capital, else anywhere
            cut = max(i for i in range(1, len(word) + 1) if width(word[:i], size, weight) <= limit)
            soft = max((m.end() for m in re.finditer(r"[_.]|[a-z0-9](?=[A-Z])", word[:cut + 1]) if m.end() <= cut), default=0)
            cut = soft if soft > 3 else cut
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:cut])
            word = word[cut:]
        t = f"{cur} {word}".strip()
        if width(t, size, weight) <= limit:
            cur = t
        else:
            lines.append(cur)
            cur = word
    return lines + [cur] if cur else lines


def ttf_paths():
    out = []
    for w in (400, 600):
        p = NODE / f"inter-{w}.ttf"
        if not p.exists():
            f = TTFont(FILES / f"inter-latin-{w}-normal.woff")
            f.flavor = None
            for r in f["name"].names:  # one family, two weights, so the PNG renderer can pick by weight
                if r.nameID in (1, 16):
                    r.string = "Inter"
                elif r.nameID in (2, 17):
                    r.string = {400: "Regular", 600: "SemiBold"}[w]
            f["OS/2"].usWeightClass = w
            f.save(p)
        out.append(str(p))
    return out


def css_faces():
    return "".join(
        f"@font-face{{font-family:Inter;font-weight:{w};src:url(data:font/woff2;base64,"
        f"{base64.b64encode((FILES / f'inter-latin-{w}-normal.woff2').read_bytes()).decode()}) format('woff2')}}" for w in (400, 600))
