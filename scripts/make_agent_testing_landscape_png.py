"""Render docs/agent-testing-evaluation.png — agent testing & evaluation landscape."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon

OUT = "docs/agent-testing-evaluation.png"

BG = "#060a16"
INK = "#f2f6ff"
MUTED = "#8fa0c4"
DARK = "#02040a"

AMBER = "#f5a623"
CYAN = "#35cdf0"
LIME = "#4ade80"
VIOLET = "#a78bfa"
ROSE = "#f0557e"
TEAL = "#2dd4bf"
ORANGE = "#fb923c"
BLUE = "#60a5fa"
PINK = "#f472b6"
GOLD = "#facc15"
MINT = "#86efac"
SLATE = "#94a3b8"

CARDS = [
    {
        "title": "PROMPT & SETUP",
        "sub": "agent contract",
        "color": AMBER,
        "glyph": "01",
        "items": [
            "System instructions present and versioned",
            "Tool descriptions match MCP schemas",
            "Model, cwd, MCP URL, API key wired",
            "Required-field policy in the prompt",
            "No secrets leaked into prompts",
        ],
    },
    {
        "title": "TOOL CALLS",
        "sub": "functional correctness",
        "color": CYAN,
        "glyph": "02",
        "items": [
            "Right tool for the user intent",
            "Arguments match schema / gold",
            "No extra, missing, or duplicate calls",
            "IDs and fields come from tools only",
            "ok=false is not treated as success",
        ],
    },
    {
        "title": "OUTPUT & SCOPE",
        "sub": "behavior consistency",
        "color": LIME,
        "glyph": "03",
        "items": [
            "In-scope booking asks complete the task",
            "Out-of-scope / unwanted asks are refused",
            "Missing fields trigger clarification",
            "Reply includes booking ID when created",
            "Same gold prompt stays stable across runs",
        ],
    },
    {
        "title": "MODEL COMPARISON",
        "sub": "2.5 vs others",
        "color": VIOLET,
        "glyph": "04",
        "items": [
            "Same eval set on composer-2.5 and peers",
            "Tool accuracy, pass rate, refusal quality",
            "Latency and cost per successful task",
            "Upgrade/downgrade regressions",
            "Temperature / sampling sensitivity",
        ],
    },
    {
        "title": "UI TESTING",
        "sub": "Playwright on Flask",
        "color": ROSE,
        "glyph": "05",
        "items": [
            "Create-booking journey through the form",
            "Confirmation, errors, XSS escaping",
            "Headless / headed, video, HTML report",
            "Empty, loading, and timeout states",
            "Keyboard, a11y, mobile viewport",
        ],
    },
    {
        "title": "MCP & BOOKER",
        "sub": "integration",
        "color": TEAL,
        "glyph": "06",
        "items": [
            "Agent → MCP → operations → Booker",
            "HTTP vs stdio transport",
            "Auth, timeouts, 4xx / 5xx mapping",
            "Create, get, list, update, replace, delete",
            "Demo Booker vs mocked boundary",
        ],
    },
    {
        "title": "END-TO-END",
        "sub": "full chain",
        "color": ORANGE,
        "glyph": "07",
        "items": [
            "Playwright → Flask → agent → MCP → Booker",
            "Happy path: Sam Lee create booking",
            "Failure path: missing key, MCP down",
            "No fake agent fallback in CI E2E",
            "Artifacts: junit, HTML, MP4 video",
        ],
    },
    {
        "title": "SAFETY & POLICY",
        "sub": "unwanted input",
        "color": PINK,
        "glyph": "08",
        "items": [
            "Prompt injection / jailbreak refusal",
            "Off-domain (code, medical, unrelated)",
            "No destructive tool without intent",
            "PII not echoed or logged in full",
            "Instruction-override attempts fail",
        ],
    },
    {
        "title": "LATENCY & COST",
        "sub": "non-functional",
        "color": BLUE,
        "glyph": "09",
        "items": [
            "Time to first token / first tool",
            "End-to-end p50 / p95 per journey",
            "Tokens and $ per successful booking",
            "Flake rate under retries",
            "Load: concurrent sessions",
        ],
    },
    {
        "title": "TRAJECTORY EVAL",
        "sub": "quality scoring",
        "color": GOLD,
        "glyph": "10",
        "items": [
            "Gold traces: expected tool sequence",
            "Programmatic graders over LLM-as-judge",
            "Groundedness vs Booker response",
            "Human sample review of failures",
            "Scorecards: pass / fail / partial",
        ],
    },
    {
        "title": "SESSION & CONTEXT",
        "sub": "multi-turn",
        "color": MINT,
        "glyph": "11",
        "items": [
            "Follow-up uses prior booking ID",
            "No invented history or IDs",
            "Context-window overflow behavior",
            "Session close / restart isolation",
            "Concurrent UI users do not leak",
        ],
    },
    {
        "title": "REGRESSION & CI",
        "sub": "Jenkins gates",
        "color": SLATE,
        "glyph": "12",
        "items": [
            "Unit / integration / E2E stages",
            "CURSOR_API_KEY from global credential",
            "Prompt and schema snapshot diffs",
            "Eval set fails the build on drop",
            "Webhook builds without re-entry",
        ],
    },
]


def mix(hex_color, bg=BG, t=0.14):
    def parts(h):
        h = h.lstrip("#")
        return [int(h[i : i + 2], 16) for i in (0, 2, 4)]

    c, b = parts(hex_color), parts(bg)
    return "#%02x%02x%02x" % tuple(int(b[i] + (c[i] - b[i]) * t) for i in range(3))


def glow(ax, x, y, w, h, color, layers=2, spread=0.18, radius=0.9):
    for i in range(layers, 0, -1):
        pad = spread * i
        ax.add_patch(
            FancyBboxPatch(
                (x - pad, y - pad),
                w + 2 * pad,
                h + 2 * pad,
                boxstyle=f"round,pad=0,rounding_size={radius + pad * 0.4}",
                facecolor=color,
                edgecolor="none",
                alpha=0.05,
                zorder=1,
            )
        )


def main():
    fig_w, fig_h = 25.6, 15.6
    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=150)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)

    for gx in range(0, 101, 4):
        ax.plot([gx, gx], [0, 100], color="#131c33", lw=0.4, zorder=0)
    for gy in range(0, 101, 4):
        ax.plot([0, 100], [gy, gy], color="#131c33", lw=0.4, zorder=0)

    ax.text(
        50,
        97.2,
        "AGENT TESTING & EVALUATION LANDSCAPE",
        ha="center",
        va="center",
        color=INK,
        fontsize=44,
        fontweight="bold",
        family="DejaVu Sans",
        zorder=6,
    )
    ax.text(
        50,
        94.35,
        "Order Agent  ·  Playwright UI  ·  MCP / Booker  ·  composer-2.5 bakeoff  ·  CI",
        ha="center",
        va="center",
        color=MUTED,
        fontsize=18,
        zorder=6,
    )

    cols, rows = 4, 3
    margin_x = 1.35
    gap_x, gap_y = 0.55, 0.48
    top = 92.6
    # Height follows content (header + 5 bullets), not leftover canvas.
    ch = 25.6
    usable_w = 100 - 2 * margin_x
    cw = (usable_w - (cols - 1) * gap_x) / cols

    for i, card in enumerate(CARDS):
        r, c = divmod(i, cols)
        x = margin_x + c * (cw + gap_x)
        y = top - (r + 1) * ch - r * gap_y
        color = card["color"]
        glow(ax, x, y, cw, ch, color)
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                cw,
                ch,
                boxstyle="round,pad=0,rounding_size=1.2",
                facecolor=mix(color),
                edgecolor=color,
                linewidth=1.8,
                zorder=2,
            )
        )
        ax.add_patch(
            FancyBboxPatch(
                (x + 0.45, y + ch - 7.4),
                cw - 0.9,
                6.6,
                boxstyle="round,pad=0,rounding_size=0.9",
                facecolor=color,
                edgecolor="none",
                alpha=0.95,
                zorder=4,
            )
        )
        ax.add_patch(
            FancyBboxPatch(
                (x + 0.85, y + ch - 6.85),
                4.6,
                5.4,
                boxstyle="round,pad=0,rounding_size=0.6",
                facecolor=DARK,
                edgecolor="none",
                zorder=5,
            )
        )
        ax.text(
            x + 3.15,
            y + ch - 4.15,
            card["glyph"],
            ha="center",
            va="center",
            color=color,
            fontsize=20,
            fontweight="bold",
            family="DejaVu Sans Mono",
            zorder=6,
        )
        ax.text(
            x + 5.9,
            y + ch - 3.35,
            card["title"],
            ha="left",
            va="center",
            color=DARK,
            fontsize=24,
            fontweight="bold",
            zorder=6,
        )
        ax.text(
            x + 5.9,
            y + ch - 5.85,
            card["sub"],
            ha="left",
            va="center",
            color=DARK,
            fontsize=16,
            alpha=0.82,
            zorder=6,
        )

        by = y + ch - 9.55
        for line in card["items"]:
            ax.add_patch(
                Polygon(
                    [(x + 1.05, by), (x + 1.55, by + 0.45), (x + 2.05, by), (x + 1.55, by - 0.45)],
                    closed=True,
                    facecolor=color,
                    edgecolor="none",
                    zorder=5,
                )
            )
            ax.text(
                x + 2.55,
                by,
                line,
                ha="left",
                va="center",
                color=INK,
                fontsize=17,
                zorder=6,
            )
            by -= 3.15

    # footer pipeline — sits just under the grid
    grid_bottom = top - rows * ch - (rows - 1) * gap_y
    footer_h = 7.0
    footer_y = grid_bottom - footer_h - 0.7
    ax.add_patch(
        FancyBboxPatch(
            (1.35, footer_y),
            97.3,
            footer_h,
            boxstyle="round,pad=0,rounding_size=1.2",
            facecolor=DARK,
            edgecolor="#1e2a48",
            linewidth=1.4,
            zorder=3,
        )
    )
    stages = [
        ("UNIT", AMBER),
        ("INTEGRATION", CYAN),
        ("E2E / UI", LIME),
        ("AGENT EVAL", VIOLET),
        ("MODEL BAKEOFF", ROSE),
        ("PERF / SAFETY", BLUE),
        ("CI GATE", SLATE),
    ]
    n = len(stages)
    for i, (name, color) in enumerate(stages):
        cx = 7.4 + i * (85.2 / (n - 1))
        fy = footer_y + 1.2
        ax.add_patch(
            FancyBboxPatch(
                (cx - 5.15, fy),
                10.3,
                4.55,
                boxstyle="round,pad=0,rounding_size=1.0",
                facecolor=mix(color, t=0.28),
                edgecolor=color,
                linewidth=1.5,
                zorder=5,
            )
        )
        ax.text(cx, fy + 2.25, name, ha="center", va="center", color=INK, fontsize=16, fontweight="bold", zorder=6)
        if i < n - 1:
            ax.annotate(
                "",
                xy=(cx + 6.45, fy + 2.25),
                xytext=(cx + 5.35, fy + 2.25),
                arrowprops=dict(arrowstyle="->", color=MUTED, lw=1.2),
                zorder=6,
            )

    fig.tight_layout(pad=0.15)
    fig.savefig(OUT, facecolor=BG, dpi=150, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
