"""
Generate a detailed system architecture diagram for the FraudOps AI Agent.
Saves to output/architecture.png, replacing the auto-generated LangGraph version.
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch

# =============================================================================
# COLOUR PALETTE
# =============================================================================

C_LLM        = "#4A90D9"   # blue  — LLM nodes
C_PY         = "#27AE60"   # green — Python nodes
C_HYBRID     = "#8E44AD"   # purple — LLM + Python hybrid
C_CACHE      = "#E67E22"   # orange — cache
C_IO         = "#7F8C8D"   # grey  — I/O artefacts
C_ROUTE      = "#E74C3C"   # red   — conditional routing
C_ARROW      = "#2C3E50"   # near-black arrows
C_RETRY      = "#E74C3C"   # retry arrows
C_BG         = "#F8F9FA"   # background
C_TITLE_BG   = "#2C3E50"   # title bar
C_TEXT_LIGHT = "#FFFFFF"
C_TEXT_DARK  = "#2C3E50"


# =============================================================================
# HELPERS
# =============================================================================

def node_box(ax, x, y, w, h, label, sublabel, color, text_color=C_TEXT_LIGHT,
             fontsize=9, radius=0.3):
    """Draw a rounded-rectangle node with a bold label and a sublabel."""
    box = FancyBboxPatch(
        (x - w / 2, y - h / 2), w, h,
        boxstyle=f"round,pad=0,rounding_size={radius}",
        linewidth=1.4, edgecolor="#FFFFFF", facecolor=color,
        zorder=3,
    )
    ax.add_patch(box)
    ax.text(x, y + 0.07, label, ha="center", va="center",
            fontsize=fontsize, fontweight="bold", color=text_color, zorder=4)
    if sublabel:
        ax.text(x, y - 0.30, sublabel, ha="center", va="center",
                fontsize=7.2, color=text_color, alpha=0.88, zorder=4)


def io_box(ax, x, y, w, h, lines, color=C_IO):
    """Draw a grey I/O file box with multiple lines of text."""
    box = FancyBboxPatch(
        (x - w / 2, y - h / 2), w, h,
        boxstyle="round,pad=0,rounding_size=0.2",
        linewidth=1.2, edgecolor="#BDC3C7", facecolor=color,
        zorder=3,
    )
    ax.add_patch(box)
    step = h / (len(lines) + 1)
    for i, line in enumerate(lines, 1):
        ax.text(x, y + h / 2 - i * step, line, ha="center", va="center",
                fontsize=7.5, color=C_TEXT_LIGHT, zorder=4)


def arrow(ax, x1, y1, x2, y2, color=C_ARROW, lw=1.6, style="->",
          label="", label_x=None, label_y=None, connectionstyle="arc3,rad=0"):
    ax.annotate(
        "", xy=(x2, y2), xytext=(x1, y1),
        arrowprops=dict(
            arrowstyle=style, color=color, lw=lw,
            connectionstyle=connectionstyle,
        ),
        zorder=2,
    )
    if label:
        lx = label_x if label_x is not None else (x1 + x2) / 2
        ly = label_y if label_y is not None else (y1 + y2) / 2
        ax.text(lx, ly, label, ha="center", va="center", fontsize=7,
                color=color, fontweight="bold",
                bbox=dict(fc="white", ec="none", pad=1.5), zorder=5)


def diamond(ax, cx, cy, w, h, label, color=C_ROUTE):
    """Draw a diamond routing node."""
    pts = [(cx, cy + h / 2), (cx + w / 2, cy),
           (cx, cy - h / 2), (cx - w / 2, cy)]
    diamond_patch = plt.Polygon(pts, closed=True,
                                linewidth=1.4, edgecolor="white",
                                facecolor=color, zorder=3)
    ax.add_patch(diamond_patch)
    ax.text(cx, cy, label, ha="center", va="center",
            fontsize=7.5, fontweight="bold", color="white", zorder=4)


# =============================================================================
# BUILD DIAGRAM
# =============================================================================

def build():
    fig, ax = plt.subplots(figsize=(20, 15))
    ax.set_xlim(0, 20)
    ax.set_ylim(0, 15)
    ax.axis("off")
    fig.patch.set_facecolor(C_BG)
    ax.set_facecolor(C_BG)

    # ── Title bar ────────────────────────────────────────────────────────────
    title_bar = FancyBboxPatch((0, 14.1), 20, 0.9,
                               boxstyle="square,pad=0",
                               facecolor=C_TITLE_BG, edgecolor="none", zorder=1)
    ax.add_patch(title_bar)
    ax.text(10, 14.55, "FraudOps AI Agent — System Architecture",
            ha="center", va="center", fontsize=15, fontweight="bold",
            color="white", zorder=2)
    ax.text(10, 14.18, "LangGraph · Azure OpenAI · DLB Investigation Framework",
            ha="center", va="center", fontsize=9, color="#BDC3C7", zorder=2)

    # ── Column headers ────────────────────────────────────────────────────────
    for x, label in [(2.8, "INPUTS"), (10, "PIPELINE  (LangGraph)"), (17.2, "OUTPUTS")]:
        ax.text(x, 13.75, label, ha="center", va="center",
                fontsize=8.5, fontweight="bold", color="#7F8C8D",
                style="italic")

    # Vertical dividers
    for xd in [4.9, 15.1]:
        ax.plot([xd, xd], [0.4, 13.55], color="#DEE2E6", lw=1.2,
                linestyle="--", zorder=1)

    # =========================================================================
    # INPUT COLUMN  (x ≈ 2.8)
    # =========================================================================
    IX = 2.8
    io_box(ax, IX, 12.6, 4.0, 1.1,
           ["input/sample_claims/", "clm*.json  (Claim JSON)"], color="#5D6D7E")
    io_box(ax, IX, 11.1, 4.0, 1.1,
           ["input/", "*.docx  (SOP Document)"], color="#5D6D7E")
    io_box(ax, IX, 9.6, 4.0, 1.1,
           ["input/", "api_catalog.json  (48 APIs)"], color="#5D6D7E")
    io_box(ax, IX, 8.1, 4.0, 1.1,
           ["input/clients/", "*.json  (Client Profile)"], color="#5D6D7E")

    # Cache box (input column, lower)
    cache_box = FancyBboxPatch(
        (0.8, 5.45), 4.0, 1.55,
        boxstyle="round,pad=0,rounding_size=0.25",
        linewidth=1.8, edgecolor=C_CACHE, facecolor="#FEF9E7", zorder=3,
    )
    ax.add_patch(cache_box)
    ax.text(2.8, 6.55, "SOP Cache", ha="center", va="center",
            fontsize=9, fontweight="bold", color=C_CACHE, zorder=4)
    ax.text(2.8, 6.18, "input/sop_cache/*.json", ha="center", va="center",
            fontsize=7.5, color="#7F8C8D", zorder=4)
    ax.text(2.8, 5.82, "Skips LLM on cache hit", ha="center", va="center",
            fontsize=7.2, color="#7F8C8D", style="italic", zorder=4)

    # =========================================================================
    # PIPELINE COLUMN  (x = 10)
    # =========================================================================
    PX = 10

    # Node 1 — Claim Intake
    node_box(ax, PX, 12.6, 4.6, 0.90,
             "Node 1 · Claim Intake", "Python | Load claim, SOP, API catalog, client profile",
             C_PY)

    # Node 2 — Claim Summary
    node_box(ax, PX, 11.15, 4.6, 0.90,
             "Node 2 · Claim Summary", "LLM | Natural-language investigation summary",
             C_LLM)

    # Node 3 — Client SOP
    node_box(ax, PX, 9.7, 4.6, 0.90,
             "Node 3 · Client-Specific SOP", "LLM + Python | Parse SOP → annotate API availability",
             C_HYBRID)

    # Conditional routing diamond
    diamond(ax, PX, 8.55, 2.2, 0.80,
            "Route: SOP OK?")

    # Early-exit path (left branch of diamond)
    node_box(ax, 6.8, 7.4, 2.8, 0.70,
             "Early Exit", "No layers / zero APIs",
             C_ROUTE, fontsize=8)

    # Node 4 — Strategy
    node_box(ax, PX, 7.15, 4.6, 0.90,
             "Node 4 · Strategy", "LLM | DLB-aligned collection plan with cost estimates",
             C_LLM)

    # Node 4b — Evaluator
    node_box(ax, PX, 5.65, 4.6, 0.90,
             "Node 4b · Evaluator", "LLM | Quality-check strategy; approve or reject",
             C_LLM)

    # Retry routing diamond
    diamond(ax, PX, 4.55, 2.4, 0.80,
            "Approved / max retries?")

    # Node 5 — Task Tree
    node_box(ax, PX, 3.4, 4.6, 0.90,
             "Node 5 · Task Tree", "LLM | Grouped, prioritised tasks with STOP/PASS gates",
             C_LLM)

    # Node 6 — Validation
    node_box(ax, PX, 1.95, 4.6, 0.90,
             "Node 6 · Validation", "Python | Budget check · SOP coverage · compile final output",
             C_PY)

    # END
    end_circle = plt.Circle((PX, 0.95), 0.38, color=C_TITLE_BG, zorder=3)
    ax.add_patch(end_circle)
    ax.text(PX, 0.95, "END", ha="center", va="center",
            fontsize=9, fontweight="bold", color="white", zorder=4)

    # =========================================================================
    # OUTPUT COLUMN  (x ≈ 17.2)
    # =========================================================================
    OX = 17.2
    io_box(ax, OX, 12.0, 3.8, 1.1,
           ["output/", "<claim_ref>_output_<ts>.json"], color="#1A5276")
    io_box(ax, OX, 10.6, 3.8, 0.9,
           ["output/architecture.png"], color="#1A5276")

    # =========================================================================
    # ARROWS — MAIN FLOW
    # =========================================================================
    # Inputs → Node 1
    for iy in [12.6, 11.1, 9.6, 8.1]:
        arrow(ax, 4.8, iy, 7.7, 12.6 if iy == 12.6 else
              (12.6 + (iy - 12.6) * 0.5), C_ARROW, lw=1.2)

    # Simplified: single grouped input arrow
    arrow(ax, 4.8, 12.6, 7.69, 12.6, C_ARROW, lw=1.4)

    # Node 1 → Node 2
    arrow(ax, PX, 12.14, PX, 11.61)
    # Node 2 → Node 3
    arrow(ax, PX, 10.69, PX, 10.16)
    # Node 3 → diamond
    arrow(ax, PX, 9.24, PX, 8.96)
    # Diamond → Node 4 (yes/normal path)
    arrow(ax, PX, 8.14, PX, 7.61, label="SOP OK", label_x=10.7, label_y=7.88)
    # Node 4 → Evaluator
    arrow(ax, PX, 6.69, PX, 6.11)
    # Evaluator → retry diamond
    arrow(ax, PX, 5.19, PX, 4.96)
    # Retry diamond → Task Tree (approved / max retries)
    arrow(ax, PX, 4.14, PX, 3.86,
          label="Approved /\nmax retries", label_x=11.3, label_y=4.0)
    # Task Tree → Validation
    arrow(ax, PX, 2.94, PX, 2.41)
    # Validation → END
    arrow(ax, PX, 1.49, PX, 1.34)

    # ── Early exit path ──────────────────────────────────────────────────────
    arrow(ax, 8.9, 8.55, 8.2, 8.0, C_ROUTE, lw=1.3,
          label="No SOP /\nno APIs", label_x=7.8, label_y=8.38)
    arrow(ax, 6.8, 7.04, 6.8, 2.5, C_ROUTE, lw=1.2,
          connectionstyle="arc3,rad=0")
    arrow(ax, 6.8, 2.5, 7.69, 1.95, C_ROUTE, lw=1.2)

    # ── Retry loop (Evaluator → Strategy) ────────────────────────────────────
    arrow(ax, 12.3, 4.55, 13.5, 5.0, C_RETRY, lw=1.3,
          connectionstyle="arc3,rad=0")
    ax.annotate("", xy=(12.31, 7.15), xytext=(13.5, 5.0),
                arrowprops=dict(arrowstyle="->", color=C_RETRY, lw=1.3,
                                connectionstyle="arc3,rad=-0.25"), zorder=2)
    ax.text(14.3, 6.1, "Reject\n(retry)", ha="center", va="center",
            fontsize=7.5, color=C_RETRY, fontweight="bold",
            bbox=dict(fc="white", ec=C_RETRY, pad=2, lw=0.8), zorder=5)

    # ── Cache ↔ Node 3 ───────────────────────────────────────────────────────
    arrow(ax, 4.8, 6.22, 7.69, 9.7, C_CACHE, lw=1.4,
          connectionstyle="arc3,rad=0.25",
          label="cache hit /\nwrite", label_x=5.8, label_y=8.2)

    # ── Input arrows to Node 1 ────────────────────────────────────────────────
    arrow(ax, 4.8, 11.1,  7.69, 12.2, C_ARROW, lw=1.1)
    arrow(ax, 4.8, 9.6,   7.69, 11.9, C_ARROW, lw=1.1)
    arrow(ax, 4.8, 8.1,   7.69, 11.6, C_ARROW, lw=1.1)

    # ── Output arrows ─────────────────────────────────────────────────────────
    arrow(ax, 12.31, 1.95, 15.3, 12.0, C_ARROW, lw=1.2,
          connectionstyle="arc3,rad=-0.25")
    arrow(ax, 12.31, 12.6, 15.3, 10.6, C_ARROW, lw=1.1)

    # =========================================================================
    # LEGEND
    # =========================================================================
    legend_items = [
        mpatches.Patch(facecolor=C_PY,     label="Python node"),
        mpatches.Patch(facecolor=C_LLM,    label="LLM node (Azure OpenAI)"),
        mpatches.Patch(facecolor=C_HYBRID, label="LLM + Python node"),
        mpatches.Patch(facecolor=C_ROUTE,  label="Conditional routing / early exit"),
        mpatches.Patch(facecolor=C_CACHE,  label="SOP cache (input/sop_cache/)"),
        mpatches.Patch(facecolor=C_IO,     label="Input / Output artefact"),
    ]
    ax.legend(handles=legend_items, loc="lower left",
              bbox_to_anchor=(0.01, 0.01),
              fontsize=7.8, framealpha=0.95, edgecolor="#BDC3C7",
              ncol=3, columnspacing=1.2, handlelength=1.4)

    # ── Node index labels ──────────────────────────────────────────────────────
    for ny, tag in [(12.6, "1"), (11.15, "2"), (9.7, "3"),
                    (7.15, "4"), (5.65, "4b"), (3.4, "5"), (1.95, "6")]:
        badge = plt.Circle((7.77, ny), 0.22, color="white", zorder=5)
        ax.add_patch(badge)
        ax.text(7.77, ny, tag, ha="center", va="center",
                fontsize=6.5, fontweight="bold", color=C_TITLE_BG, zorder=6)

    # ── Footer ─────────────────────────────────────────────────────────────────
    ax.text(10, 0.18, "48 APIs · 21 Providers · DLB Layers: 0 → 1a → 1b → 2 → 3 → 4",
            ha="center", va="center", fontsize=7.5, color="#95A5A6")

    # ── Save ───────────────────────────────────────────────────────────────────
    os.makedirs("output", exist_ok=True)
    out_path = os.path.join("output", "architecture.png")
    plt.tight_layout(pad=0)
    plt.savefig(out_path, dpi=180, bbox_inches="tight",
                facecolor=C_BG, edgecolor="none")
    plt.close()
    print(f"Architecture diagram saved to: {out_path}")
    return out_path


if __name__ == "__main__":
    build()
