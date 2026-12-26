"""Render test-phases.png — unit testing at a glance: mock, test, measure, gate."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle

OUT = "test-phases.png"

BG = "#060a16"
GRID = "#131c33"
INK = "#f2f6ff"
MUTED = "#8fa0c4"
DARK = "#02040a"

AMBER = "#f5a623"
CYAN = "#35cdf0"
LIME = "#4ade80"
ROSE = "#f0557e"


def mix(hex_color, bg=BG, t=0.16):
    """Blend a hex colour toward the background to get a tinted fill."""

    def parts(h):
        h = h.lstrip("#")
        return [int(h[i : i + 2], 16) for i in (0, 2, 4)]

    c, b = parts(hex_color), parts(bg)
    return "#%02x%02x%02x" % tuple(int(b[i] + (c[i] - b[i]) * t) for i in range(3))


def glow(ax, x, y, w, h, color, layers=5, spread=1.0, radius=2.2):
    for i in range(layers, 0, -1):
        pad = spread * i
        ax.add_patch(
            FancyBboxPatch(
                (x - pad, y - pad),
                w + 2 * pad,
                h + 2 * pad,
                boxstyle=f"round,pad=0,rounding_size={radius + pad}",
                facecolor=color,
                edgecolor="none",
                alpha=0.04,
                zorder=1,
            )
        )


def panel(ax, x, y, w, h, color, radius=2.4):
    glow(ax, x, y, w, h, color, radius=radius)
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle=f"round,pad=0,rounding_size={radius}",
            facecolor=mix(color),
            edgecolor=color,
            linewidth=2.0,
            zorder=2,
        )
    )


def header(ax, x, y, w, color, glyph, title, sub, title_size=15.0):
    """Coloured strip with a monospace glyph badge across the top of a panel."""
    ax.add_patch(
        FancyBboxPatch(
            (x + 1.4, y),
            w - 2.8,
            8.0,
            boxstyle="round,pad=0,rounding_size=1.8",
            facecolor=color,
            edgecolor="none",
            alpha=0.93,
            zorder=4,
        )
    )
    ax.add_patch(
        FancyBboxPatch(
            (x + 3.2, y + 1.4),
            5.6,
            5.2,
            boxstyle="round,pad=0,rounding_size=1.2",
            facecolor=DARK,
            edgecolor="none",
            alpha=0.88,
            zorder=5,
        )
    )
    ax.text(
        x + 6.0,
        y + 3.9,
        glyph,
        ha="center",
        va="center",
        color=color,
        fontsize=12.5,
        fontweight="bold",
        family="DejaVu Sans Mono",
        zorder=6,
    )
    ax.text(x + 11.5, y + 5.0, title, ha="left", va="center", color=DARK, fontsize=title_size, fontweight="bold", zorder=6)
    ax.text(x + 11.5, y + 2.0, sub, ha="left", va="center", color=DARK, fontsize=9.2, alpha=0.8, zorder=6)


def bullets(ax, x, y_top, lines, color, lead=5.2, size=10.6):
    """Diamond-bulleted list; strong lines are bright, detail lines muted."""
    y = y_top
    for text, strong in lines:
        ax.add_patch(
            Polygon(
                [(x, y), (x + 0.95, y + 0.95), (x + 1.9, y), (x + 0.95, y - 0.95)],
                closed=True,
                facecolor=color,
                edgecolor="none",
                alpha=0.95 if strong else 0.5,
                zorder=5,
            )
        )
        ax.text(
            x + 3.4,
            y,
            text,
            ha="left",
            va="center",
            color=INK if strong else MUTED,
            fontsize=size + (0.6 if strong else 0),
            fontweight="bold" if strong else "normal",
            zorder=5,
        )
        y -= lead


def arrow(ax, x0, x1, y, color, label):
    ax.add_patch(
        FancyArrowPatch(
            (x0, y),
            (x1, y),
            connectionstyle="arc3,rad=-0.3",
            arrowstyle="-|>,head_width=5,head_length=9",
            mutation_scale=1.0,
            linewidth=3.2,
            color=color,
            alpha=0.92,
            zorder=3,
        )
    )
    mx = (x0 + x1) / 2
    ax.add_patch(
        FancyBboxPatch(
            (mx - 5.4, y + 3.8),
            10.8,
            4.6,
            boxstyle="round,pad=0,rounding_size=2.3",
            facecolor=DARK,
            edgecolor=color,
            linewidth=1.5,
            zorder=6,
        )
    )
    ax.text(
        mx,
        y + 6.1,
        label,
        ha="center",
        va="center",
        color=color,
        fontsize=8.4,
        fontweight="bold",
        family="DejaVu Sans Mono",
        zorder=7,
    )


fig, ax = plt.subplots(figsize=(23.0, 9.0), dpi=150)
fig.patch.set_facecolor(BG)
ax.set_facecolor(BG)
ax.set_xlim(0, 282)
ax.set_ylim(0, 92)
ax.axis("off")

# circuit-board backdrop: fine grid plus solder dots
for gx in range(0, 283, 7):
    ax.plot([gx, gx], [0, 92], color=GRID, linewidth=0.5, alpha=0.5, zorder=0)
for gy in range(0, 93, 7):
    ax.plot([0, 282], [gy, gy], color=GRID, linewidth=0.5, alpha=0.5, zorder=0)
for gx in range(0, 283, 14):
    for gy in range(0, 93, 14):
        ax.add_patch(Circle((gx, gy), 0.45, facecolor="#24355c", edgecolor="none", alpha=0.6, zorder=0))

ax.text(141, 83.0, "UNIT TESTING AT A GLANCE", ha="center", va="center", color=INK, fontsize=32, fontweight="bold")
ax.text(
    141,
    75.5,
    "mock every dependency   ·   assert on real behaviour   ·   measure what was touched   ·   gate every push",
    ha="center",
    va="center",
    color=MUTED,
    fontsize=12.5,
)

B1 = (8.0, 12.0, 60.0, 56.0)
B2 = (80.0, 14.0, 60.0, 52.0)
B3 = (152.0, 16.0, 60.0, 48.0)
B4 = (224.0, 18.0, 50.0, 44.0)

# ---- 1. mock layer -----------------------------------------------------------
x, y, w, h = B1
panel(ax, x, y, w, h, AMBER)
header(ax, x, y + h - 9.4, w, AMBER, "[~]", "MOCK LAYER", "har external dependency fake", 15.0)
bullets(
    ax,
    x + 5.5,
    y + h - 16.0,
    [
        ("4 mocking styles", True),
        ("patch()  —  module-level global", False),
        ("patch.object()  —  one attribute", False),
        ("MockTransport  —  injected HTTP", False),
        ("MagicMock  —  injected client", False),
        ("no network, no LLM, no DB", True),
    ],
    AMBER,
)
ax.text(
    x + w / 2,
    y + 3.6,
    "tests kabhi bahar nahi jaate",
    ha="center",
    va="center",
    color=AMBER,
    fontsize=9.8,
    fontweight="bold",
    alpha=0.9,
    zorder=6,
)

# ---- 2. test files -----------------------------------------------------------
x, y, w, h = B2
panel(ax, x, y, w, h, CYAN)
header(ax, x, y + h - 9.4, w, CYAN, "[>]", "TEST FILES", "assertions on top of the mocks", 15.0)
bullets(
    ax,
    x + 5.5,
    y + h - 16.0,
    [
        ("26 tests across 4 files", True),
        ("booker client  —  4", False),
        ("MCP server  —  12", False),
        ("order agent  —  4", False),
        ("Flask server  —  6", False),
        ("plain functions, clear names", True),
    ],
    CYAN,
)
ax.text(
    x + w / 2,
    y + 3.6,
    "poora suite ek second se kam",
    ha="center",
    va="center",
    color=CYAN,
    fontsize=9.8,
    fontweight="bold",
    alpha=0.9,
    zorder=6,
)

# ---- 3. coverage -------------------------------------------------------------
x, y, w, h = B3
panel(ax, x, y, w, h, LIME)
header(ax, x, y + h - 9.4, w, LIME, "[%]", "COVERAGE", "kitna code actually touch hua", 15.0)
bullets(
    ax,
    x + 5.5,
    y + h - 16.0,
    [
        ("60% overall, branch-aware", True),
        ("operations.py  —  94%", False),
        ("MCP server  —  52%", False),
        ("line = kya chali", False),
        ("branch = dono raaste chale", False),
    ],
    LIME,
    lead=5.4,
)
ax.text(
    x + w / 2,
    y + 3.6,
    "branch coverage zyada honest",
    ha="center",
    va="center",
    color=LIME,
    fontsize=9.8,
    fontweight="bold",
    alpha=0.9,
    zorder=6,
)

# ---- 4. ci pipeline ----------------------------------------------------------
x, y, w, h = B4
panel(ax, x, y, w, h, ROSE)
header(ax, x, y + h - 9.4, w, ROSE, "[!]", "CI PIPELINE", "har push pe gate", 13.5)
bullets(
    ax,
    x + 5.0,
    y + h - 15.5,
    [
        ("Jenkins + Docker", True),
        ("pytest Docker mein chalta hai", False),
        ("--cov-fail-under gate", False),
        ("branch coverage enforced", False),
    ],
    ROSE,
    lead=5.2,
    size=9.8,
)
ax.text(
    x + w / 2,
    y + 3.6,
    "bar se neeche = build fail",
    ha="center",
    va="center",
    color=ROSE,
    fontsize=9.8,
    fontweight="bold",
    alpha=0.9,
    zorder=6,
)

arrow(ax, B1[0] + B1[2] + 1.0, B2[0] - 1.0, 38.0, AMBER, "INJECT")
arrow(ax, B2[0] + B2[2] + 1.0, B3[0] - 1.0, 38.0, CYAN, "MEASURE")
arrow(ax, B3[0] + B3[2] + 1.0, B4[0] - 1.0, 38.0, LIME, "GATE")

ax.add_patch(
    FancyBboxPatch(
        (70.0, 4.0),
        142.0,
        5.4,
        boxstyle="round,pad=0,rounding_size=2.7",
        facecolor=DARK,
        edgecolor="#2d3d66",
        linewidth=1.6,
        zorder=6,
    )
)
ax.text(
    141,
    6.7,
    "MOCK   >   TEST   >   MEASURE   >   GATE",
    ha="center",
    va="center",
    color="#c4d2f0",
    fontsize=12.0,
    fontweight="bold",
    family="DejaVu Sans Mono",
    zorder=7,
)

fig.savefig(OUT, dpi=150, facecolor=BG, bbox_inches="tight", pad_inches=0.25)
print("saved", OUT)
