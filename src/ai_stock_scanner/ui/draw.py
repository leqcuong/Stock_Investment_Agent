"""Server-drawn figures for the pages without a chart library: a treemap layout and small inline SVG charts. Pure functions from
numbers to text; nothing is loaded. The browser shows a mark's own values on hover (<title>); the page prints the main numbers."""
from __future__ import annotations

import html
from typing import Sequence

COLOR = {"up": "var(--up)", "dn": "var(--down)", "ref": "var(--ref)", "": "var(--mut)"}


def squarify(weights: Sequence[float], x: float, y: float, w: float, h: float) -> list[tuple[float, float, float, float]]:
    """Rectangles (x, y, width, height) that fill the box in proportion to `weights` (positive, largest first), as square as
    they get (Bruls, Huizing, van Wijk 2000)."""
    out: list[tuple[float, float, float, float]] = []
    total, i = sum(weights), 0
    scale = w * h / total if total else 0
    while i < len(weights):
        side = min(w, h)
        row, best = [], float("inf")
        for v in weights[i:]:
            area = v * scale
            s = sum(row) + area
            worst = max(side * side * max(*row, area) / (s * s), s * s / (side * side * min(*row, area))) if row else max(side * side / area, area / (side * side))
            if worst > best:
                break
            row.append(area)
            best = worst
        thick, at = sum(row) / side, 0.0
        for a in row:
            out.append((x, y + at, thick, a / thick) if w >= h else (x + at, y, a / thick, thick))
            at += a / thick
        x, y, w, h = (x + thick, y, w - thick, h) if w >= h else (x, y + thick, w, h - thick)
        i += len(row)
    return out


def trend(values: Sequence[float]) -> str:
    """The colour class of a line: its last value against its first."""
    return "up" if values[-1] > values[0] else "dn" if values[-1] < values[0] else "ref"


def _svg(w: float, h: float, body: str, label: str) -> str:
    return f'<svg class="fig" viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(label)}">{body}</svg>'


def _hover(titles: Sequence[str], step: float, h: float, left: float = 0) -> str:
    """One invisible full-height target per point, wider than any mark."""
    return "".join(f'<rect class="hit" x="{left + i * step:.1f}" y="0" width="{step:.1f}" height="{h}"><title>{html.escape(t)}</title></rect>'
                   for i, t in enumerate(titles))


def spark(values: Sequence[float], w: int = 130, h: int = 44) -> str:
    """Decorative: the card prints the numbers. Its colour says where the drawn sessions ended, not the last day."""
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pts = " ".join(f"{i * (w - 2) / (len(values) - 1) + 1:.1f},{h - 2 - (v - lo) / span * (h - 4):.1f}" for i, v in enumerate(values))
    return (f'<svg class="fig" viewBox="0 0 {w} {h}" aria-hidden="true" focusable="false">'
            f'<polyline points="{pts}" fill="none" stroke="{COLOR[trend(values)]}" stroke-width="1.5"/></svg>')


def area(values: Sequence[float], titles: Sequence[str], ends: tuple[str, str], ticks: Sequence[tuple[float, str]], label: str, cls: str,
         w: int = 340, h: int = 170) -> str:
    """A line with a light fill. `ends`: the texts under its first and last point; `ticks`: (value, text) gridlines."""
    lo, hi = min(values), max(values)
    span, right, foot = (hi - lo) or 1, w - 44, h - 18

    def y(v):
        return foot - 4 - (v - lo) / span * (foot - 14)
    step = right / max(len(values) - 1, 1)
    pts = " ".join(f"{i * step:.1f},{y(v):.1f}" for i, v in enumerate(values))
    grid = "".join(f'<line x1="0" x2="{right}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="gl"/><text x="{w}" y="{y(v) + 3.5:.1f}" text-anchor="end">{html.escape(t)}</text>'
                   for v, t in ticks)
    return _svg(w, h, f'{grid}<polygon points="0,{foot} {pts} {right},{foot}" fill="{COLOR[cls]}" opacity=".12"/>'
                f'<polyline points="{pts}" fill="none" stroke="{COLOR[cls]}" stroke-width="2" stroke-linejoin="round"/>'
                f'<circle cx="{right}" cy="{y(values[-1]):.1f}" r="4" fill="{COLOR[cls]}" class="ring"/>'
                f'<text x="0" y="{h - 3}">{html.escape(ends[0])}</text><text x="{right}" y="{h - 3}" text-anchor="end">{html.escape(ends[1])}</text>'
                + _hover(titles, step, foot, -step / 2), label)


def columns(values: Sequence[float], titles: Sequence[str], ends: tuple[str, str], label: str, *, classes: Sequence[str] | None = None,
            line: Sequence[float | None] = (), w: int = 340, h: int = 150) -> str:
    """Columns from a zero line (negative ones hang below it). `line`: a second measure on the same scale."""
    top, low, foot = max([0, *values, *(x for x in line if x is not None)]), min([0, *values]), h - 18
    span = (top - low) or 1

    def y(v):
        return 6 + (top - v) / span * (foot - 12)
    step = w / len(values)
    wide = min(step - 2, 24)
    bars = "".join(f'<rect x="{(i + .5) * step - wide / 2:.1f}" y="{min(y(v), y(0)):.1f}" width="{wide:.1f}" height="{max(abs(y(v) - y(0)), 1):.1f}" rx="2" '
                   f'fill="{COLOR[classes[i]] if classes else "var(--info)"}"/>' for i, v in enumerate(values))
    pts = " ".join(f"{(i + .5) * step:.1f},{y(v):.1f}" for i, v in enumerate(line) if v is not None)
    return _svg(w, h, f'{bars}<line x1="0" x2="{w}" y1="{y(0):.1f}" y2="{y(0):.1f}" class="gl"/>'
                + (f'<polyline points="{pts}" fill="none" stroke="var(--ref)" stroke-width="2" stroke-linejoin="round"/>' if pts else "")
                + f'<text x="0" y="{h - 3}">{html.escape(ends[0])}</text><text x="{w}" y="{h - 3}" text-anchor="end">{html.escape(ends[1])}</text>'
                + _hover(titles, step, foot), label)


def shares(rows: Sequence[Sequence[float]], classes: Sequence[str], titles: Sequence[str], ends: tuple[str, str], label: str,
           w: int = 340, h: int = 170) -> str:
    """One 100% column per row; the first class is at the bottom."""
    right, foot = w - 34, h - 18
    step, out = right / len(rows), []
    for i, r in enumerate(rows):
        base = float(foot)
        for v, c in zip(r, classes):
            tall = v / (sum(r) or 1) * (foot - 6)
            base -= tall
            if tall > 1:
                out.append(f'<rect x="{i * step:.1f}" y="{base:.1f}" width="{step - 1.5:.1f}" height="{tall - 1:.1f}" fill="{COLOR[c]}"/>')
    grid = "".join(f'<text x="{w}" y="{foot - k * (foot - 6) + 3.5:.1f}" text-anchor="end">{k:.0%}</text>' for k in (0, .5, 1))
    return _svg(w, h, "".join(out) + grid + f'<text x="0" y="{h - 3}">{html.escape(ends[0])}</text>'
                f'<text x="{right:.0f}" y="{h - 3}" text-anchor="end">{html.escape(ends[1])}</text>' + _hover(titles, step, foot), label)
