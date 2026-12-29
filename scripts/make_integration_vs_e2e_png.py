"""Render docs/integration-vs-e2e.png — clear integration vs E2E table."""

import matplotlib

matplotlib.use("Agg")

import os

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

OUT = "docs/integration-vs-e2e.png"
FIG_W, FIG_H, DPI = 9.0, 6.2, 120

BG = "#0a0e1a"
INK = "#ffffff"
MUTED = "#b8c4e0"
HDR_INT = "#1a4d6e"
HDR_E2E = "#1a5e3a"
ROW_A = "#141c2e"
ROW_B = "#101826"
LINE = "#3d4f6f"

# (aspect, integration, e2e) — keep cells to 2–4 words
ROWS = [
    ("Entry point", "Session.ask direct", "POST /api/chat"),
    ("LLM", "Fake ChainAgent", "Fake ChainAgent"),
    ("MCP server", "Real tools", "Real tools"),
    ("Operations", "Real layer", "Real layer"),
    ("BookerClient", "Real client", "Real client"),
    ("Booker HTTP", "MockTransport", "MockTransport"),
    ("Flask server", "Not used", "Real client"),
    ("What it proves", "Modules wired", "HTTP journey"),
    ("Speed", "Fast in-process", "Slower HTTP"),
]


fig, ax = plt.subplots(figsize=(FIG_W, FIG_H), dpi=DPI)
fig.patch.set_facecolor(BG)
ax.set_facecolor(BG)
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")

ax.text(0.5, 0.94, "Integration  vs  E2E", ha="center", va="center", color=INK, fontsize=22, fontweight="bold")

# Column geometry
lx, col_w = 0.06, 0.28
ax_l, ax_w = lx, 0.20
int_x, e2e_x = lx + ax_w + 0.04, lx + ax_w + col_w + 0.08
hdr_h, row_h = 0.075, 0.078
y_top = 0.86


def draw_cell(x, y, w, h, bg, text, size=13, color=INK, weight="normal"):
    ax.add_patch(Rectangle((x, y), w, h, facecolor=bg, edgecolor=LINE, linewidth=1.5, zorder=1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=color, fontsize=size, fontweight=weight, zorder=2)


# Header row
draw_cell(ax_l, y_top, ax_w, hdr_h, ROW_A, "Row", size=12, color=MUTED, weight="bold")
draw_cell(int_x, y_top, col_w, hdr_h, HDR_INT, "Integration", size=15, weight="bold")
draw_cell(e2e_x, y_top, col_w, hdr_h, HDR_E2E, "E2E", size=15, weight="bold")

y = y_top - row_h - 0.012
for i, (aspect, int_val, e2e_val) in enumerate(ROWS):
    bg = ROW_A if i % 2 == 0 else ROW_B
    draw_cell(ax_l, y, ax_w, row_h, bg, aspect, size=11, color=MUTED, weight="bold")
    draw_cell(int_x, y, col_w, row_h, bg, int_val, size=13, weight="bold")
    draw_cell(e2e_x, y, col_w, row_h, bg, e2e_val, size=13, weight="bold")
    y -= row_h + 0.008

os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
fig.savefig(OUT, dpi=DPI, facecolor=BG, bbox_inches="tight", pad_inches=0.15)

from PIL import Image

im = Image.open(OUT)
print("saved", OUT, "size", im.size)