"""Compact docs/integration-test-flow.png — integration test #1 create-booking chain."""

import matplotlib

matplotlib.use("Agg")

import os

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = "docs/integration-test-flow.png"
FIG_W, FIG_H, DPI = 6.4, 5.2, 110

BG = "#060a16"
INK = "#f2f6ff"
MUTED = "#8fa0c4"
DARK = "#02040a"
AMBER, CYAN, LIME, VIOLET, ROSE = "#f5a623", "#35cdf0", "#4ade80", "#a78bfa", "#f0557e"
REAL_C, FAKE_C = "#4ade80", "#f0557e"


def mix(hex_color, t=0.14):
    h = hex_color.lstrip("#")
    c = [int(h[i : i + 2], 16) for i in (0, 2, 4)]
    b = [int(BG[1 + 2 * i : 1 + 2 * i + 2], 16) for i in range(3)]
    return "#%02x%02x%02x" % tuple(int(b[i] + (c[i] - b[i]) * t) for i in range(3))


def box(ax, x, y, w, h, color, title, sub, assert_line, badge):
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0,rounding_size=0.06",
            facecolor=mix(color),
            edgecolor=color,
            linewidth=1.1,
            zorder=2,
        )
    )
    bx = REAL_C if badge == "REAL" else FAKE_C
    ax.text(x + w - 0.04, y + h - 0.04, badge, ha="right", va="top", color=bx, fontsize=5, fontweight="bold", zorder=3)
    ax.text(x + 0.05, y + h - 0.13, title, ha="left", va="top", color=INK, fontsize=6.2, fontweight="bold", zorder=3)
    ax.text(
        x + 0.05,
        y + h - 0.24,
        sub,
        ha="left",
        va="top",
        color=MUTED,
        fontsize=5.2,
        family="DejaVu Sans Mono",
        zorder=3,
    )
    if assert_line:
        ax.text(
            x + 0.05,
            y + 0.04,
            assert_line,
            ha="left",
            va="bottom",
            color=color,
            fontsize=4.8,
            family="DejaVu Sans Mono",
            zorder=3,
        )


def v_arr(ax, x, y0, y1, color):
    ax.add_patch(
        FancyArrowPatch(
            (x, y0),
            (x, y1),
            arrowstyle="-|>,head_width=2.2,head_length=3.5",
            linewidth=1.1,
            color=color,
            zorder=1,
        )
    )


fig, ax = plt.subplots(figsize=(FIG_W, FIG_H), dpi=DPI)
fig.patch.set_facecolor(BG)
ax.set_facecolor(BG)
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")

ax.text(0.5, 0.975, "Integration #1 · create booking", ha="center", color=INK, fontsize=8.5, fontweight="bold")
ax.text(
    0.5,
    0.948,
    "test_create_booking_flows_through_agent_mcp_and_operations",
    ha="center",
    color=MUTED,
    fontsize=4.6,
    family="DejaVu Sans Mono",
)

X, W, H = 0.08, 0.84, 0.095
steps = [
    (AMBER, "1 ENTRY · _run_chain → OrderAgentSession.ask()", "PROMPT · INSTRUCTIONS + User request", "assert prompt · tool · args", "REAL"),
    (ROSE, "2 FAKE · _ChainAgent.send()", "mcp.call_tool(create_order, TOOL_ARGS)", "finished → json.dumps(payload)", "FAKE"),
    (CYAN, "3 mcp_server.mcp.call_tool", "FastMCP create_order dispatch", "assert ok · bookingid 101", "REAL"),
    (LIME, "4 operations.create_order (spy)", "validate · client.create_booking()", "assert ops_args Sam · checkin", "REAL"),
    (VIOLET, "5 BookerClient", "auth gate · HTTP parse → {ok,status,data}", "POST /booking", "REAL"),
    (ROSE, "6 EXIT · httpx.MockTransport", "_http_booker canned handler · test#1 uses MagicMock", "assert payload · booking 101", "FAKE"),
]

tops = [0.86 - i * 0.125 for i in range(6)]
cx = X + W / 2
arrow_colors = [AMBER, ROSE, CYAN, LIME, VIOLET, ROSE]
for i, (color, title, sub, a, badge) in enumerate(steps):
    box(ax, X, tops[i], W, H, color, title, sub, a, badge)
for i in range(1, 6):
    v_arr(ax, cx, tops[i - 1] - 0.006, tops[i] + H + 0.006, arrow_colors[i])

ax.text(
    0.5,
    0.045,
    "RETURN ask()→JSON  ·  GREEN=real code  PINK=faked",
    ha="center",
    va="center",
    color=MUTED,
    fontsize=5,
    family="DejaVu Sans Mono",
)
v_arr(ax, cx, tops[5] - 0.006, 0.07, ROSE)

os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
fig.savefig(OUT, dpi=DPI, facecolor=BG, bbox_inches="tight", pad_inches=0.05)

from PIL import Image

im = Image.open(OUT)
print("saved", OUT, "size", im.size)