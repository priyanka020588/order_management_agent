"""Render testing-layers.png — five testing phases stacked base to peak."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon

OUT = "docs/testing-layers.png"

BG = "#060a16"
GRID = "#131c33"
INK = "#f2f6ff"
MUTED = "#8fa0c4"
DARK = "#02040a"

AMBER = "#f5a623"
CYAN = "#35cdf0"
LIME = "#4ade80"
VIOLET = "#a78bfa"
ROSE = "#f0557e"

LAYERS = [
    {
        "num": "1",
        "title": "UNIT TESTING",
        "sub": "26 tests · 4 files · isolated modules",
        "color": AMBER,
        "glyph": "[u]",
        "bullets": [
            ("Order agent", True),
            ("MCP server", True),
            ("Flask server", True),
            ("Booker client", True),
            ("MagicMock / patch — no real I/O", False),
        ],
        "footer": "tests/",
    },
    {
        "num": "2",
        "title": "INTEGRATION TESTING",
        "sub": "12 tests · agent_mcp_flow.py",
        "color": CYAN,
        "glyph": "[i]",
        "bullets": [
            ("Order agent session", True),
            ("+ MCP server tools", True),
            ("+ operations / Booker client", True),
            ("MockTransport @ HTTP boundary", False),
        ],
        "footer": "tests/integration/",
    },
    {
        "num": "3",
        "title": "END-TO-END TESTING",
        "sub": "Flask /api/chat → final JSON response",
        "color": LIME,
        "glyph": "[e]",
        "bullets": [
            ("Chat input (HTTP POST)", True),
            ("→ Agent → MCP → Booker API", True),
            ("Booker faked at HTTP", False),
            ("Black-box: no layer assertions", False),
        ],
        "footer": "tests/e2e/",
    },
    {
        "num": "4",
        "title": "AGENT EVALUATION",
        "sub": "behavior & quality scoring",
        "color": VIOLET,
        "glyph": "[a]",
        "bullets": [
            ("Agent under evaluation", True),
            ("Tool choice & reasoning", True),
            ("Known scenario benchmarks", False),
        ],
        "footer": "planned",
    },
    {
        "num": "5",
        "title": "PERFORMANCE TESTING",
        "sub": "speed · load · stability",
        "color": ROSE,
        "glyph": "[p]",
        "bullets": [
            ("Latency & throughput", True),
            ("Peak / sustained load", True),
            ("Resource & reliability checks", False),
        ],
        "footer": "planned",
    },
]


def mix(hex_color, bg=BG, t=0.16):
    def parts(h):
        h = h.lstrip("#")
        return [int(h[i : i + 2], 16) for i in (0, 2, 4)]

    c, b = parts(hex_color), parts(bg)
    return "#%02x%02x%02x" % tuple(int(b[i] + (c[i] - b[i]) * t) for i in range(3))


def glow(ax, x, y, w, h, color, layers=4, spread=0.85, radius=2.0):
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
                alpha=0.045,
                zorder=1,
            )
        )


def panel(ax, x, y, w, h, color, radius=2.2):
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


def header(ax, x, y, w, color, glyph, title, sub, title_size=14.0):
    ax.add_patch(
        FancyBboxPatch(
            (x + 1.2, y),
            w - 2.4,
            7.2,
            boxstyle="round,pad=0,rounding_size=1.6",
            facecolor=color,
            edgecolor="none",
            alpha=0.93,
            zorder=4,
        )
    )
    ax.add_patch(
        FancyBboxPatch(
            (x + 2.8, y + 1.2),
            5.0,
            4.8,
            boxstyle="round,pad=0,rounding_size=1.0",
            facecolor=DARK,
            edgecolor="none",
            alpha=0.88,
            zorder=5,
        )
    )
    ax.text(
        x + 5.3,
        y + 3.6,
        glyph,
        ha="center",
        va="center",
        color=color,
        fontsize=11.5,
        fontweight="bold",
        family="DejaVu Sans Mono",
        zorder=6,
    )
    ax.text(x + 10.0, y + 4.5, title, ha="left", va="center", color=DARK, fontsize=title_size, fontweight="bold", zorder=6)
    ax.text(x + 10.0, y + 1.8, sub, ha="left", va="center", color=DARK, fontsize=8.8, alpha=0.82, zorder=6)


def bullets(ax, x, y_top, lines, color, lead=4.8, size=10.0):
    y = y_top
    for text, strong in lines:
        ax.add_patch(
            Polygon(
                [(x, y), (x + 0.85, y + 0.85), (x + 1.7, y), (x + 0.85, y - 0.85)],
                closed=True,
                facecolor=color,
                edgecolor="none",
                alpha=0.95 if strong else 0.5,
                zorder=5,
            )
        )
        ax.text(
            x + 3.0,
            y,
            text,
            ha="left",
            va="center",
            color=INK if strong else MUTED,
            fontsize=size + (0.5 if strong else 0),
            fontweight="bold" if strong else "normal",
            zorder=5,
        )
        y -= lead


def upward_arrow(ax, x, y0, y1, color, label):
    ax.add_patch(
        FancyArrowPatch(
            (x, y0),
            (x, y1),
            connectionstyle="arc3,rad=0.25",
            arrowstyle="-|>,head_width=5,head_length=9",
            mutation_scale=1.0,
            linewidth=3.0,
            color=color,
            alpha=0.9,
            zorder=8,
        )
    )
    my = (y0 + y1) / 2
    ax.add_patch(
        FancyBboxPatch(
            (x + 2.2, my - 2.3),
            len(label) * 0.55 + 4.0,
            4.2,
            boxstyle="round,pad=0,rounding_size=2.0",
            facecolor=DARK,
            edgecolor=color,
            linewidth=1.4,
            zorder=9,
        )
    )
    ax.text(
        x + 4.2 + (len(label) * 0.27),
        my,
        label,
        ha="center",
        va="center",
        color=color,
        fontsize=8.0,
        fontweight="bold",
        family="DejaVu Sans Mono",
        zorder=10,
    )


fig, ax = plt.subplots(figsize=(14.0, 16.5), dpi=150)
fig.patch.set_facecolor(BG)
ax.set_facecolor(BG)
ax.set_xlim(0, 100)
ax.set_ylim(0, 132)
ax.axis("off")

for gx in range(0, 101, 5):
    ax.plot([gx, gx], [0, 132], color=GRID, linewidth=0.45, alpha=0.45, zorder=0)
for gy in range(0, 133, 5):
    ax.plot([0, 100], [gy, gy], color=GRID, linewidth=0.45, alpha=0.45, zorder=0)
for gx in range(0, 101, 10):
    for gy in range(0, 133, 10):
        ax.add_patch(Circle((gx, gy), 0.35, facecolor="#24355c", edgecolor="none", alpha=0.55, zorder=0))

ax.text(50, 126, "TESTING LAYERS — ORDER AGENT SDK", ha="center", va="center", color=INK, fontsize=22, fontweight="bold")
ax.text(
    50,
    121.5,
    "base: fast isolated checks   ·   peak: load & reliability",
    ha="center",
    va="center",
    color=MUTED,
    fontsize=11.0,
)

PX, PW = 8.0, 68.0
layer_h = 19.5
gap = 2.2
base_y = 14.0

coords = []
for i, layer in enumerate(LAYERS):
    y = base_y + i * (layer_h + gap)
    coords.append((layer, y))
    h = layer_h
    panel(ax, PX, y, PW, h, layer["color"])
    header(ax, PX, y + h - 8.6, PW, layer["color"], layer["glyph"], layer["title"], layer["sub"], 13.5)
    bullets(ax, PX + 4.5, y + h - 14.5, layer["bullets"], layer["color"], lead=4.6, size=9.6)
    ax.add_patch(
        FancyBboxPatch(
            (PX + PW - 22.0, y + 2.2),
            18.0,
            5.0,
            boxstyle="round,pad=0,rounding_size=1.4",
            facecolor=DARK,
            edgecolor=layer["color"],
            linewidth=1.3,
            alpha=0.85,
            zorder=5,
        )
    )
    ax.text(
        PX + PW - 13.0,
        y + 4.7,
        layer["footer"],
        ha="center",
        va="center",
        color=layer["color"],
        fontsize=8.5,
        fontweight="bold",
        family="DejaVu Sans Mono",
        zorder=6,
    )
    ax.text(
        PX - 3.5,
        y + h / 2,
        layer["num"],
        ha="center",
        va="center",
        color=layer["color"],
        fontsize=18,
        fontweight="bold",
        family="DejaVu Sans Mono",
        zorder=6,
    )

arrow_x = PX + PW + 6.5
for i in range(len(coords) - 1):
    (_, y0), (layer_next, y1) = coords[i], coords[i + 1]
    y_bottom = y0 + layer_h + 0.3
    y_top = y1 - 0.3
    upward_arrow(ax, arrow_x, y_bottom, y_top, layer_next["color"], "feeds")

ax.add_patch(
    FancyBboxPatch(
        (18.0, 3.5),
        64.0,
        6.0,
        boxstyle="round,pad=0,rounding_size=2.5",
        facecolor=DARK,
        edgecolor="#2d3d66",
        linewidth=1.6,
        zorder=6,
    )
)
ax.text(
    50,
    6.5,
    "UNIT  →  INTEGRATION  →  E2E  →  AGENT EVAL  →  PERFORMANCE",
    ha="center",
    va="center",
    color="#c4d2f0",
    fontsize=10.5,
    fontweight="bold",
    family="DejaVu Sans Mono",
    zorder=7,
)

ax.text(
    50,
    0.8,
    "scope widens ↑   confidence in full system ↑",
    ha="center",
    va="center",
    color=MUTED,
    fontsize=9.5,
    style="italic",
    zorder=7,
)

import os

os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
fig.savefig(OUT, dpi=150, facecolor=BG, bbox_inches="tight", pad_inches=0.3)
print("saved", OUT)