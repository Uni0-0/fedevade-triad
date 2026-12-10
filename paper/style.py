"""Matplotlib style shared by fig2.py, fig3.py and fig4.py.

use_style() sets the rcParams, PALETTE holds the Okabe-Ito colors, save() writes the PNG and prints layout notes to
stderr (the notes never change the image).
"""

from __future__ import annotations

import os
import sys

import matplotlib as mpl
import matplotlib.pyplot as plt

# Final printed widths in inches. Build every figure at the size it will be
# printed at: rescaling in LaTeX rescales the text with it.
COLUMN = 3.25  # one column of a two-column paper (ICML, CVPR, IEEE)
TEXT = 5.5  # \textwidth of a single-column paper (NeurIPS, article)
WIDE = 6.75  # both columns of a two-column paper (figure*)

# Okabe-Ito: distinguishable under every common form of color blindness and in
# greyscale print. Use in this order so the first two series stay the furthest
# apart.
PALETTE = {
    "blue": "#0072B2",
    "orange": "#E69F00",
    "green": "#009E73",
    "red": "#D55E00",
    "purple": "#CC79A7",
    "cyan": "#56B4E9",
    "yellow": "#F0E442",
    "black": "#000000",
}
CYCLE = [PALETTE[k] for k in ("blue", "orange", "green", "red", "purple", "cyan")]


# Figure text is sans by default. It is what Nature and Science require in
# figures, it holds its strokes at the 5-8pt sizes tick labels actually print
# at, and a figure is scanned rather than read linearly. Each stack runs from
# best to always-present: Helvetica metrics where the machine has them, the
# TeX/Linux clones next, and matplotlib's bundled fonts last so a script still
# renders on a bare box.
SANS = [
    "Helvetica Neue", "Helvetica", "Arial",
    "TeX Gyre Heros", "Nimbus Sans", "Liberation Sans",
    "DejaVu Sans",
]
# STIXGeneral leads the serif stack over Times New Roman deliberately: it has
# the same metrics, ships with matplotlib, and so renders identically on every
# machine instead of silently depending on what is installed.
SERIF = ["STIXGeneral", "TeX Gyre Termes", "Nimbus Roman", "Times New Roman", "DejaVu Serif"]

_resolved_font: str | None = None


def _available_font(stack) -> str | None:
    """The first font in `stack` this machine actually has."""
    import matplotlib.font_manager as fm

    installed = {f.name for f in fm.fontManager.ttflist}
    return next((name for name in stack if name in installed), None)


def use_style(family: str = "sans") -> None:
    """Apply the house rcParams. Call once, before creating any figure.

    Sans is the default. Pass `family="serif"` to match a serif-set document
    when the figure carries heavy math and you want it to read as part of the
    body text; for a plain `article` in Computer Modern, set
    `mathtext.fontset` to `"cm"` afterwards.
    """
    # Figure scripts only ever write files, and often run where no display
    # exists; picking Agg up front avoids a backend failure at import.
    mpl.use("Agg")
    global _resolved_font
    _resolved_font = _available_font(SERIF if family == "serif" else SANS)
    mpl.rcParams.update({
        "font.family": "serif" if family == "serif" else "sans-serif",
        "font.serif": SERIF,
        "font.sans-serif": SANS,
        # stixsans pairs with a Helvetica-metric text face and is bundled, so
        # math in a figure does not fall back to a different-looking family.
        "mathtext.fontset": "stix" if family == "serif" else "stixsans",
        # arXiv rejects Type 3 fonts; 42 embeds TrueType outlines instead.
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "font.size": 8,
        "axes.labelsize": 8,
        "axes.titlesize": 8,
        "legend.fontsize": 7,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "figure.dpi": 200,
        "savefig.dpi": 600,
        "savefig.transparent": False,
        "axes.prop_cycle": mpl.cycler(color=CYCLE),
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.linewidth": 0.6,
        "axes.grid": True,
        "axes.grid.axis": "y",
        "axes.axisbelow": True,
        "grid.color": "#D9D9D9",
        "grid.linewidth": 0.4,
        "lines.linewidth": 1.2,
        "lines.markersize": 3.5,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.5,
        "ytick.major.size": 2.5,
        "legend.frameon": False,
        "legend.handlelength": 1.4,
        "legend.columnspacing": 1.0,
        "legend.borderaxespad": 0.3,
    })


def _looks_numeric(label: str) -> bool:
    try:
        float(label.replace("\u2212", "-").replace("%", "").rstrip("kMBT"))
        return True
    except ValueError:
        return False


def _audit(fig) -> list[str]:
    """Check a figure for common layout problems (font embedding, width, titles, axis labels, text size, overlaps)."""
    problems = []
    if mpl.rcParams["pdf.fonttype"] != 42:
        problems.append("use_style() was never called: fonts will embed as Type 3, which arXiv rejects")
    if _resolved_font is None or _resolved_font.startswith("DejaVu"):
        problems.append(
            "no publication font on this machine, so the figure carries matplotlib's "
            "default DejaVu look — install Helvetica/Arial, or a Liberation or TeX Gyre package"
        )

    width = fig.get_size_inches()[0]
    if not any(abs(width - known) < 0.02 for known in (COLUMN, TEXT, WIDE)):
        problems.append(
            f"width {width:.2f}in is not a known column width "
            f"({COLUMN}/{TEXT}/{WIDE}); it will be rescaled on import and the text with it"
        )

    for ax in fig.axes:
        if not ax.axison:
            continue
        if ax.get_title():
            problems.append(f"axes title {ax.get_title()!r} duplicates the caption — delete it")
        # A colorbar carries its own label. Two signals because the first is a
        # private attribute: a rename would otherwise fail every heatmap.
        if getattr(ax, "_colorbar", None) is not None or ax.get_label() == "<colorbar>":
            continue
        for axis, name, shared in (
            (ax.xaxis, "x", ax.get_shared_x_axes()),
            (ax.yaxis, "y", ax.get_shared_y_axes()),
        ):
            if axis.get_label().get_text() or not ax.get_visible():
                continue
            # A shared axis is labelled once, on whichever panel shows the ticks.
            if any(
                getattr(sib, f"get_{name}label")() for sib in shared.get_siblings(ax) if sib is not ax
            ):
                continue
            # Categorical ticks (benchmark or variant names) label themselves;
            # an axis title over them just repeats the tick text. Only a linear
            # axis can be categorical — a log axis is quantitative by
            # construction, and its formatter emits mathtext that no numeric
            # test would accept.
            ticks = [t.get_text() for t in axis.get_ticklabels() if t.get_text().strip()]
            if (
                axis.get_scale() == "linear"
                and ticks
                and not all(_looks_numeric(t) for t in ticks)
            ):
                continue
            problems.append(f"an axes has no {name} label")

    # Anything below 5pt is unreadable in print. Bar value labels sit at 5.
    tiny = {
        round(t.get_fontsize(), 1)
        for t in fig.findobj(mpl.text.Text)
        if t.get_text().strip() and t.get_fontsize() < 5
    }
    if tiny:
        problems.append(f"text below the 5pt floor: sizes {sorted(tiny)}")

    problems.extend(_text_collisions(fig))
    return problems


def _text_collisions(fig) -> list[str]:
    """Report text that overlaps other text or runs off the canvas.

    A label sitting on the axis or through a tick label is the most common way
    a figure that satisfies every other rule is still unusable, and it is
    invisible until the figure is drawn.
    """
    fig.canvas.draw()
    try:
        renderer = fig.canvas.get_renderer()
    except AttributeError:
        return ["text could not be inspected: no Agg-family canvas — call use_style() first"]

    # A locator can emit ticks just past the view limits; their label artists
    # exist and carry a position but are never drawn. Exclude them by tick
    # location rather than by geometry, which cannot tell them apart.
    offscreen = set()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            lo, hi = sorted(axis.get_view_interval())
            span = hi - lo
            for tick in list(axis.get_major_ticks()) + list(axis.get_minor_ticks()):
                if not lo - span * 1e-6 <= tick.get_loc() <= hi + span * 1e-6:
                    offscreen.update({id(tick.label1), id(tick.label2)})

    boxes = []
    hidden = set()
    for ax in fig.axes:
        if ax.axison:
            continue
        # Its axis artists still carry positions but are never drawn; the
        # axes' own text is the figure and must stay in the comparison.
        for part in (ax.xaxis, ax.yaxis):
            hidden.update(id(t) for t in part.findobj(mpl.text.Text))
    for text in fig.findobj(mpl.text.Text):
        if id(text) in offscreen or id(text) in hidden:
            continue
        if not text.get_visible() or not text.get_text().strip():
            continue
        try:
            box = text.get_window_extent(renderer)
        except (RuntimeError, ValueError):
            continue
        if box.width > 0 and box.height > 0:
            boxes.append((text, box))

    problems, tolerance = [], 1.5
    clipped = [
        text.get_text()
        for text, box in boxes
        if box.x0 < fig.bbox.x0 - tolerance
        or box.x1 > fig.bbox.x1 + tolerance
        or box.y0 < fig.bbox.y0 - tolerance
        or box.y1 > fig.bbox.y1 + tolerance
    ]
    if clipped:
        problems.append(
            f"text runs off the canvas and will be clipped: {sorted(set(clipped))[:3]}"
        )

    hits = []
    for i, (text_a, box_a) in enumerate(boxes):
        for text_b, box_b in boxes[i + 1 :]:
            overlap = mpl.transforms.Bbox.intersection(box_a, box_b)
            if overlap is None:
                continue
            if overlap.width > tolerance and overlap.height > tolerance:
                hits.append(f"{text_a.get_text()[:22]!r} over {text_b.get_text()[:22]!r}")
    if hits:
        shown = "; ".join(hits[:3]) + (f" (+{len(hits) - 3} more)" if len(hits) > 3 else "")
        problems.append(f"overlapping text: {shown}")
    return problems


def save(fig, stem: str, formats=("pdf", "svg"), close: bool = True) -> list[str]:
    """Write the figure as `stem.<ext>` for each format (the figures of this repository use PNG only).

    No `bbox_inches="tight"`: trimming to content changes the physical width
    and defeats building at the final size.
    """
    # Write first: the audit inspects a live canvas and must never be the
    # reason a finished figure is lost.
    parent = os.path.dirname(stem)
    if parent:
        os.makedirs(parent, exist_ok=True)
    paths = []
    for ext in formats:
        path = f"{stem}.{ext}"
        fig.savefig(path, format=ext)
        paths.append(path)
    try:
        problems = _audit(fig)
    finally:
        if close:
            plt.close(fig)
    # Printed, not raised: a hard failure mid-analysis loses the figure, but a
    # silent pass is how an unpublishable figure reaches the paper.
    if problems:
        print(f"layout notes {stem}: {len(problems)} (informational; the image is unchanged)", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
    else:
        print(f"figure audit {stem}: clean", file=sys.stderr)
    return paths


