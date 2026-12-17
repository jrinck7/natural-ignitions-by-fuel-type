"""linkedin_kde_map.py - scientific LinkedIn images of the natural ignition kernel density map.

Draws the existing KDE raster (no results are recomputed) as two images:
    outputs/linkedin_kde_v4_square.png     1200 x 1200 design (1:1, primary), saved at 2x -> 2400 x 2400
    outputs/linkedin_kde_v4_portrait.png   1200 x 1500 design (4:5), saved at 2x -> 2400 x 3000
plus a JPEG copy of each under 5 MB. Prints layout checks (clearances, label centering, text sizes).

Run from anywhere:   /opt/conda/envs/gds/bin/python scripts/linkedin_kde_map.py
Inputs:              data/processed/natural_ignition_kde_5.1km_sigma.tif  (Gaussian KDE, σ = 5.1 km, 1 km grid, EPSG:5070)
                     data/processed/ecoregions_l3_albers_nb.gpkg          (EPA Level III ecoregions, EPSG:5070; land outline only)
"""

from pathlib import Path

import geopandas as gpd
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.colors import LogNorm, to_rgb
from matplotlib.patches import Polygon, Rectangle
from PIL import Image
from pyproj import Proj, Transformer
from shapely.geometry import box
from shapely.prepared import prep

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data/processed"
OUT = ROOT / "outputs"
VERSION = "v4"                 # new file names so earlier exports are kept

# ---- Text. No acronyms; "kilometers" is always spelled out ----
TITLE = "Natural wildfire ignition density in the contiguous United States, 1992–2024"
# Project2.py cv_bandwidth: Gaussian KernelDensity, 5-fold shuffled GridSearchCV, two-stage search -> σ = 5.1 km
METHOD = "Kernel density estimate: Gaussian kernel, 5.1\u00a0kilometer bandwidth selected by cross-validation."   # \u00a0: no break after 5.1
CREDIT = ("Jansen Rinck, University of Montana. Data: Fire Program Analysis, 7th edition. "
          "Albers equal-area projection. Scale and north are approximate away from the central meridian.")
LEGEND_TITLE = "Natural ignitions per square kilometer"
NODATA_LABEL = "Fewer than 0.001 ignitions\nper square kilometer"   # gray = density below VMIN, not only zero

# ---- Style. Sizes are in design pixels at 1200 px wide; images are saved at 2x ----
DPI = 100                      # 1 design px = 1/100 in, so figsize = px / 100
SCALE = 2                      # export at 2x
MARGIN = 60
FONT = "Liberation Sans"       # metric-compatible with Arial
INK = "#1a1a1a"                # text: near-black on the light background
MUTED = "#4a4a4a"              # gray for the method line and the footer
BG = "#f5f4f0"                 # light neutral background
LAND = "#c9c4ba"               # warm mid-light gray base: where density < 0.001; darker than viridis' pale end
COAST = "#8c877d"
CMAP = matplotlib.colormaps["viridis_r"].copy()   # sequential, colorblind-safe, dark = more ignitions
VMIN = 0.001                   # same lower bound as the notebook's log color scale
CAP = 0.716                    # cap / digit height of the font, as a fraction of its size

# Scale bar and north arrow: one left-aligned block in the Gulf of Mexico
BAR_KM = 1000                  # scale bar length in true kilometers (two equal 500 kilometer segments)
GULF_X = (0.0, 1_450_000)      # range tried for the block's left edge (EPSG:5070 meters): the Gulf under Texas / Louisiana
GULF_Y0 = 950_000              # search for a clear spot starting at this northing and moving south
CLEAR = 40                     # minimum px between the block and any land, and between the block and the legend
ARROW_W, ARROW_H = 38, 56      # north arrow, drawn with the same outline weight and black / white split as the bar
BAR_H, TICK_L, LW = 12, 8, 1.4

# Per-version text sizes (maximums; the script shrinks text until it fits the line limits)
STYLES = {
    "square":   dict(size=(1200, 1200), title_max=52, method_max=26, legend_px=28, credit_max=25, bar_h=24),
    "portrait": dict(size=(1200, 1500), title_max=60, method_max=32, legend_px=34, credit_max=30, bar_h=44),
}


def pt(px):
    """Design pixels -> points (matplotlib font sizes are in points; 1 px = 0.72 pt at 100 dpi)."""
    return px * 72 / DPI


plt.rcParams.update({"font.family": FONT, "text.color": INK})

# ---- Data ----
with rasterio.open(DATA / "natural_ignition_kde_5.1km_sigma.tif") as src:
    density = src.read(1)
    left, bottom, right, top = src.bounds
VMAX = float(np.nanmax(density))
density = np.ma.masked_where(~np.isfinite(density) | (density < VMIN), density)  # below scale -> land shows through

conus = gpd.read_file(DATA / "ecoregions_l3_albers_nb.gpkg").dissolve()
conus_geom = conus.geometry.iloc[0]
land = prep(conus_geom)
MAP_ASPECT = (right - left) / (top - bottom)

# ---- Scale bar length from the actual projection scale at the map's center ----
_lon, _lat = Transformer.from_crs(5070, 4326, always_xy=True).transform((left + right) / 2, (top + bottom) / 2)
_factors = Proj("EPSG:5070").get_factors(_lon, _lat)
EW_SCALE = _factors.parallel_scale                 # grid distance / true distance along a parallel (east-west)
BAR_GRID_M = BAR_KM * 1000 * EW_SCALE              # grid meters that span BAR_KM true kilometers at the center

_wcache = {}


def text_width(fig, s, size_px, weight="normal"):
    """Rendered width of a (single-line) string in design px."""
    key = (s, size_px, weight)
    if key not in _wcache:
        t = fig.text(0, 0, s, fontsize=pt(size_px), weight=weight)
        _wcache[key] = t.get_window_extent(fig.canvas.get_renderer()).width * DPI / fig.dpi
        t.remove()
    return _wcache[key]


def block_h(fig, lines, size_px, weight="normal", ls=1.15):
    """Rendered height of a multi-line text block in design px."""
    t = fig.text(0, 0, "\n".join(lines), fontsize=pt(size_px), weight=weight, linespacing=ls, va="top")
    h = t.get_window_extent(fig.canvas.get_renderer()).height * DPI / fig.dpi
    t.remove()
    return h


STOP = {"a", "an", "the", "of", "in", "on", "at", "to", "for", "and", "or", "with", "by", "from", "than", "per"}


def _greedy(fig, words, size_px, max_w, weight):
    lines, line = [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if line and text_width(fig, trial, size_px, weight) > max_w:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


def balanced(fig, s, size_px, max_w, weight="normal", max_lines=2, strict=True, break_after=None):
    """Wrap s to at most max_lines lines; None if it cannot fit.
    Two lines: choose the break with the narrowest widest line, preferring sentence ends and punctuation, and (strict)
    never ending a line on an article / preposition or leaving a single word alone. break_after limits the break
    characters (e.g. (".",) breaks only between sentences). Three lines: balanced greedy wrap."""
    words = s.split(" ")                                       # single spaces only, so \u00a0 keeps words together
    if text_width(fig, s, size_px, weight) <= max_w:
        return [s]
    if max_lines == 2:
        best = None
        for i in range(1, len(words)):
            last = words[i - 1]
            if break_after and last[-1] not in break_after:
                continue
            if strict and (last.lower().strip(",.:;") in STOP or i == 1 or i == len(words) - 1):
                continue
            l1, l2 = " ".join(words[:i]), " ".join(words[i:])
            w = max(text_width(fig, l1, size_px, weight), text_width(fig, l2, size_px, weight))
            if w > max_w:
                continue
            score = w - (150 if last[-1] == "." else 60 if last[-1] in ":," else 0)
            if best is None or score < best[0]:
                best = (score, [l1, l2])
        return best[1] if best else None
    narrowest = max(text_width(fig, w, size_px, weight) for w in words)
    if narrowest > max_w:
        return None
    lines = _greedy(fig, words, size_px, max_w, weight)
    if len(lines) > max_lines:
        return None
    lo, hi = narrowest, max_w
    for _ in range(14):                                        # narrowest width that keeps the same line count
        mid = (lo + hi) / 2
        if len(_greedy(fig, words, size_px, mid, weight)) <= len(lines):
            hi = mid
        else:
            lo = mid
    return _greedy(fig, words, size_px, hi, weight)


def fit(fig, s, max_px, max_w, weight="normal", max_lines=2, min_px=18, break_after=None, strict_drop=8):
    """Largest size <= max_px at which s wraps cleanly to at most max_lines lines. Returns (lines, size).
    Tries the strict break rules first (down to strict_drop px smaller), then the loose ones; with break_after
    it tries those break characters first and falls back to any break."""
    for ba in ([break_after, None] if break_after else [None]):
        for strict, floor in ((True, max(min_px, int(max_px) - strict_drop)), (False, min_px)):
            for size in range(int(max_px), floor - 1, -1):
                lines = balanced(fig, s, size, max_w, weight, max_lines, strict, ba)
                if lines:
                    return lines, size
    raise ValueError(f"text does not fit in {max_lines} lines at {min_px} px: {s[:40]}...")


def build(name, size, title_max, method_max, legend_px, credit_max, bar_h):
    width, height = size
    fig = plt.figure(figsize=(width / DPI, height / DPI), dpi=DPI, facecolor=BG)
    rend = fig.canvas.get_renderer()
    inner = width - 2 * MARGIN
    notes = []

    # ---- Text blocks ----
    title_lines, title_px = fit(fig, TITLE, title_max, inner, "bold", 2, 30)
    method_lines, method_px = fit(fig, METHOD, method_max, inner, "normal", 2, 18, break_after=(":", ",", "."))
    try:
        credit_lines, credit_px = fit(fig, CREDIT, credit_max, inner, "normal", 2, 22, break_after=(".",))
    except ValueError:
        credit_lines, credit_px = fit(fig, CREDIT, credit_max, inner, "normal", 3, 18)
    title_h = block_h(fig, title_lines, title_px, "bold", 1.08)
    method_h = block_h(fig, method_lines, method_px)
    credit_h = block_h(fig, credit_lines, credit_px)
    text_end = MARGIN + title_h + 10 + method_h                # bottom of the method line

    # ---- Legend size, and the scale bar / north arrow block (labels use the legend label size) ----
    fs = legend_px
    c = CAP * fs
    legend_h = fs * 1.5 + bar_h + fs * 1.3                     # title + bar + tick labels
    nodata_lines = NODATA_LABEL.split("\n")
    sw = fs * 1.2
    nodata_w = sw + 12 + max(text_width(fig, x, fs) for x in nodata_lines)
    w0, w1000, wkm = (text_width(fig, x, fs) for x in ("0", "1,000", "kilometers"))
    wN = text_width(fig, "N", fs, "bold")
    km_gap = 0.65 * fs                                         # clear space between "1,000" and "kilometers"
    arrow_tip = c + 8                                          # N cap height, gap, then the arrow
    bar_top = arrow_tip + ARROW_H + 22                         # at least 20 px of clear space under the arrow
    num_base = bar_top + BAR_H + TICK_L + 6 + c                # baseline of the numbers and "kilometers"
    block_height = num_base

    def components(x0, ytop, L):
        """Rectangles (x0, y0, x1, y1) of the north arrow, scale bar and its labels, in px."""
        pad = max(0, (wN - ARROW_W) / 2)
        return {
            "north arrow": (x0 - pad, ytop, x0 + ARROW_W + pad, ytop + arrow_tip + ARROW_H),
            "scale bar": (x0, ytop + bar_top, x0 + L, ytop + bar_top + BAR_H + TICK_L),
            "scale labels": (x0 - w0 / 2, ytop + num_base - c, x0 + L + w1000 / 2 + km_gap + wkm, ytop + num_base),
        }

    def to_meters(px, py_rel, s, map_x):
        return left + (px - map_x) / s, top - py_rel / s

    def clear_of_land(comps, s, map_x):
        for x0, y0, x1, y1 in comps.values():
            X0, Y1 = to_meters(x0 - CLEAR, y0 - CLEAR, s, map_x)
            X1, Y0 = to_meters(x1 + CLEAR, y1 + CLEAR, s, map_x)
            if land.intersects(box(X0, Y0, X1, Y1)):
                return False
        return True

    def find_block(s, map_x):
        """Highest spot in the Gulf where the block is CLEAR px from land and inside the margins."""
        L = BAR_GRID_M * s
        best = None
        for x0 in np.arange(map_x + (GULF_X[0] - left) * s, map_x + (GULF_X[1] - left) * s, 6):
            if components(x0, 0, L)["scale labels"][2] > width - MARGIN:
                break
            y = (top - GULF_Y0) * s
            while y < (top - bottom) * s + 400:
                if clear_of_land(components(x0, y, L), s, map_x):
                    break
                y += 4
            else:
                continue
            if best is None or y < best[1]:
                best = (x0, y)
        return best

    # ---- Vertical budget: title, method line, map + block, legend, footer, with even spacing ----
    G1, G2, G3 = 18, CLEAR + 4, 34                             # method->map, block->legend, legend->footer minimums
    fixed = text_end + legend_h + credit_h + MARGIN + G1 + G2 + G3
    for map_w in np.arange(inner, 300, -4):
        s = map_w / (right - left)
        map_x = MARGIN + (inner - map_w) / 2
        pos = find_block(s, map_x)
        if pos is None:
            continue
        frame_h = map_w / MAP_ASPECT
        extent_h = max(frame_h, pos[1] + block_height)         # the block hangs below the map where the Gulf is shallow
        if fixed + extent_h <= height:
            break
    slack = height - fixed - extent_h
    e = slack / 3                                              # spare height goes evenly into the three gaps
    map_top = text_end + G1 + e
    legend_top = map_top + extent_h + G2 + e
    if map_w < inner:
        notes.append(f"map is height-limited: {map_w:.0f} of {inner} px wide")

    # ---- Draw ----
    def fy(y_px):                                              # px from the top -> figure fraction
        return 1 - y_px / height

    def put(x_px, y_px, s_, size_px, va="top", **kw):
        return fig.text(x_px / width, fy(y_px), s_, fontsize=pt(size_px), va=va, **kw)

    put(MARGIN, MARGIN, "\n".join(title_lines), title_px, weight="bold", linespacing=1.08)
    put(MARGIN, MARGIN + title_h + 10, "\n".join(method_lines), method_px, color=MUTED, linespacing=1.15)
    put(MARGIN, height - MARGIN, "\n".join(credit_lines), credit_px, va="bottom", color=MUTED, linespacing=1.15)

    ax = fig.add_axes([map_x / width, fy(map_top + frame_h), map_w / width, frame_h / height])
    ax.set_axis_off()
    conus.plot(ax=ax, color=LAND, edgecolor="none", zorder=1)
    ax.imshow(density, extent=(left, right, bottom, top), cmap=CMAP,
              norm=LogNorm(vmin=VMIN, vmax=VMAX), interpolation="antialiased", zorder=2)
    conus.boundary.plot(ax=ax, color=COAST, linewidth=0.6, zorder=3)
    ax.set_xlim(left, right); ax.set_ylim(bottom, top)

    sax = fig.add_axes([0, 0, 1, 1], facecolor="none"); sax.set_axis_off()    # overlay in page px, y down
    sax.set_xlim(0, width); sax.set_ylim(height, 0)

    def bbox_of(artist):
        bb = artist.get_window_extent(rend)
        return (bb.x0 * DPI / fig.dpi, height - bb.y1 * DPI / fig.dpi,
                bb.x1 * DPI / fig.dpi, height - bb.y0 * DPI / fig.dpi)

    # Scale bar + north arrow block: arrow, then the bar (two equal segments, black then white, thin outline),
    # with ticks at 0 / 500 / 1,000, each number centered under its tick, and "kilometers" once at the end
    x0, ytop_rel = pos
    ytop = map_top + ytop_rel
    L = BAR_GRID_M * s
    nx = x0 + ARROW_W / 2
    tip, base = ytop + arrow_tip, ytop + arrow_tip + ARROW_H
    notch = tip + ARROW_H * 0.72
    sax.add_patch(Polygon([(nx, tip), (nx + ARROW_W / 2, base), (nx, notch)], closed=True, facecolor=INK, lw=0))
    sax.add_patch(Polygon([(nx, tip), (nx - ARROW_W / 2, base), (nx, notch)], closed=True, facecolor=BG, lw=0))
    sax.add_patch(Polygon([(nx, tip), (nx + ARROW_W / 2, base), (nx, notch), (nx - ARROW_W / 2, base)],
                          closed=True, facecolor="none", edgecolor=INK, lw=LW, joinstyle="miter"))
    sax.text(nx, ytop + c, "N", ha="center", va="baseline", fontsize=pt(fs), weight="bold")
    by = ytop + bar_top
    for i in range(2):
        sax.add_patch(Rectangle((x0 + i * L / 2, by), L / 2, BAR_H,
                                facecolor=INK if i == 0 else BG, edgecolor=INK, lw=LW))
    base_y = ytop + num_base
    num_artists = []
    for dx, label in ((0, "0"), (L / 2, "500"), (L, "1,000")):
        sax.plot([x0 + dx, x0 + dx], [by + BAR_H, by + BAR_H + TICK_L], color=INK, lw=LW, solid_capstyle="butt")
        num_artists.append((x0 + dx, sax.text(x0 + dx, base_y, label, ha="center", va="baseline", fontsize=pt(fs))))
    sax.text(x0 + L + w1000 / 2 + km_gap, base_y, "kilometers", ha="left", va="baseline", fontsize=pt(fs))

    # Legend: color bar with the gray swatch level with it on the right
    bar_w = inner - nodata_w - 56
    put(MARGIN, legend_top, LEGEND_TITLE, fs, weight="bold")
    bar_y = legend_top + fs * 1.5
    cax = fig.add_axes([MARGIN / width, fy(bar_y + bar_h), bar_w / width, bar_h / height])
    grad = np.logspace(np.log10(VMIN), np.log10(VMAX), 512)[None, :]
    cax.imshow(grad, aspect="auto", cmap=CMAP, norm=LogNorm(vmin=VMIN, vmax=VMAX),
               extent=(np.log10(VMIN), np.log10(VMAX), 0, 1))
    cax.set_xlim(np.log10(VMIN), np.log10(VMAX)); cax.set_yticks([])
    cax.set_xticks(np.log10([0.001, 0.01, 0.1, 1]), ["0.001", "0.01", "0.1", "1"])
    cax.tick_params(axis="x", length=6, width=1.2, color=INK, labelsize=pt(fs), pad=4)
    for sp in cax.spines.values(): sp.set_visible(False)
    sw_x, sw_y = MARGIN + inner - nodata_w, bar_y + (bar_h - sw) / 2
    sax.add_patch(Rectangle((sw_x, sw_y), sw, sw, facecolor=LAND, edgecolor=COAST, lw=1.2))
    sax.text(sw_x + sw + 12, sw_y + sw / 2, NODATA_LABEL, ha="left", va="center", fontsize=pt(fs), linespacing=1.1)

    # ---- Checks ----
    comps = components(x0, ytop, L)
    nearest = []
    for k, (a, b, c2, d) in comps.items():
        X0, Y1 = to_meters(a, b - map_top, s, map_x)
        X1, Y0 = to_meters(c2, d - map_top, s, map_x)
        nearest.append(conus_geom.distance(box(X0, Y0, X1, Y1)) * s)
        if a < MARGIN or c2 > width - MARGIN:
            notes.append(f"{k} runs outside the margins")
    block_bottom = max(r[3] for r in comps.values())
    notes.insert(0, f"title {title_px} px ({len(title_lines)} lines), method {method_px} px ({len(method_lines)} lines), "
                    f"footer {credit_px} px ({len(credit_lines)} lines); map {map_w:.0f} x {frame_h:.0f} px")
    notes.append(f"scale bar {BAR_KM} kilometers = {L:.0f} px (projection scale {EW_SCALE:.5f} at {_lat:.1f}° N); "
                 f"block left edge at x = {(x0 - map_x) / s + left:,.0f} m")
    notes.append(f"clearance: land {min(nearest):.0f} px, legend {legend_top - block_bottom:.0f} px, "
                 f"arrow base to scale bar {bar_top - arrow_tip - ARROW_H:.0f} px")
    offs = []
    for tick_x, art in num_artists:                            # tick_x is already in page px
        bb = bbox_of(art)
        offs.append((bb[0] + bb[2]) / 2 - tick_x)
    notes.append("number centering vs tick (px): " + ", ".join(f"{o:+.1f}" for o in offs))
    parts = list(comps.values())
    for a, b in zip(parts, parts[1:]):
        if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
            notes.append("block pieces overlap")

    # ---- Save: lossless 2x PNG and a JPEG copy under 5 MB ----
    png = OUT / f"linkedin_kde_{VERSION}_{name}.png"
    fig.savefig(png, dpi=DPI * SCALE, facecolor=BG)
    plt.close(fig)
    img = Image.open(png).convert("RGB")
    jpg = OUT / f"linkedin_kde_{VERSION}_{name}.jpg"
    for q in (92, 85, 75):
        img.save(jpg, quality=q, optimize=True)
        if jpg.stat().st_size < 5e6:
            break
    return png, jpg, notes


def contrast_check():
    """Lowest ramp color vs the land fill: CIE L* (lightness) and ΔE (CIE76) difference."""
    def lab(col):
        rgb = np.array(to_rgb(col))
        lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
        xyz = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]) @ lin
        f = lambda t: np.where(t > 0.008856, np.cbrt(t), 7.787 * t + 16 / 116)
        fx, fy_, fz = f(xyz / np.array([0.95047, 1.0, 1.08883]))
        return np.array([116 * fy_ - 16, 500 * (fx - fy_), 200 * (fy_ - fz)])
    low, ld = lab(CMAP(0.0)), lab(LAND)
    return low[0], ld[0], float(np.linalg.norm(low - ld))


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    l_low, l_land, de = contrast_check()
    print(f"lowest ramp color L*={l_low:.0f} vs land L*={l_land:.0f}; ΔE={de:.0f} (ΔE > 10 is clearly distinct)")
    for name, style in STYLES.items():
        png, jpg, notes = build(name, **style)
        print(f"{png.name}: {Image.open(png).size}, {png.stat().st_size / 1e6:.1f} MB | "
              f"{jpg.name}: {jpg.stat().st_size / 1e6:.1f} MB")
        for n in notes:
            print("  note:", n)
