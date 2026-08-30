#!/usr/bin/env python3
"""Draw publication-ready black-and-white V06 manuscript figures."""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "revisions" / "v06_submission_candidate" / "assets"
OUT.mkdir(parents=True, exist_ok=True)

mpl.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
        "font.size": 8,
        "axes.linewidth": 0.8,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "text.color": "#111111",
    }
)

BLACK = "#111111"
MID = "#777777"
LIGHT = "#F3F3F3"
ACCENT = "#E8E8E8"


def save(fig: plt.Figure, stem: str) -> None:
    fig.savefig(OUT / f"{stem}.png", dpi=600, bbox_inches="tight", pad_inches=0.08)
    fig.savefig(OUT / f"{stem}.svg", bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)


def box(ax, x, y, width, height, heading, lines, face="white", dashed=False, fontsize=7.2):
    ax.add_patch(
        Rectangle(
            (x, y),
            width,
            height,
            linewidth=0.9,
            edgecolor=BLACK,
            facecolor=face,
            linestyle="--" if dashed else "-",
        )
    )
    ax.text(x + width / 2, y + height * 0.67, heading, ha="center", va="center", fontsize=fontsize + 0.3, weight="bold")
    ax.text(x + width / 2, y + height * 0.29, lines, ha="center", va="center", fontsize=fontsize, linespacing=1.22)


def arrow(ax, x1, y1, x2, y2):
    ax.add_patch(
        FancyArrowPatch(
            (x1, y1),
            (x2, y2),
            arrowstyle="-|>",
            mutation_scale=8,
            linewidth=0.8,
            color=BLACK,
            shrinkA=0,
            shrinkB=0,
        )
    )


def figure1() -> None:
    fig, ax = plt.subplots(figsize=(7.2, 8.5))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.text(0.5, 0.979, "PRISMA flow for the BPR/VDF model-development review", ha="center", va="top", fontsize=13, weight="bold")
    ax.text(0.5, 0.947, "Primary synthesis restricted to lead-reviewer-confirmed Core A model-origin studies", ha="center", va="top", fontsize=8)

    box(ax, 0.04, 0.838, 0.48, 0.072, "Main database identification", "Records identified: n = 2,367\nFive databases searched: 21 May 2026", face=LIGHT)
    box(ax, 0.04, 0.748, 0.48, 0.055, "Duplicate records removed", "n = 1,005")
    box(ax, 0.04, 0.652, 0.48, 0.065, "Title/abstract screening", "Records screened: n = 1,362")
    box(ax, 0.58, 0.652, 0.38, 0.065, "Records excluded", "Title/abstract screening: n = 1,149", face=LIGHT)
    box(ax, 0.04, 0.548, 0.48, 0.070, "Main-route reports sought", "n = 213\nReports not retrieved: n = 4")
    box(ax, 0.04, 0.456, 0.48, 0.060, "Main-route reports assessed", "n = 209")
    box(ax, 0.58, 0.548, 0.38, 0.070, "Supplementary recovery", "Reports sought: n = 33\nReports not retrieved: n = 1", dashed=True)
    box(ax, 0.58, 0.456, 0.38, 0.060, "Supplementary reports assessed", "n = 32", dashed=True)
    box(ax, 0.20, 0.350, 0.60, 0.070, "Full-text reports assessed", "n = 241 (209 main; 32 supplementary)\nDuplicate report copies resolved: n = 4", face=ACCENT)
    box(ax, 0.20, 0.265, 0.60, 0.052, "Unique study identities classified", "n = 237", face=ACCENT)
    box(ax, 0.02, 0.085, 0.30, 0.105, "Primary synthesis", "Core A model-origin studies: n = 56\nMain route: 52; supplementary: 4", face=LIGHT, fontsize=6.8)
    box(ax, 0.35, 0.085, 0.30, 0.105, "Supporting evidence", "Core B: n = 81; secondary: n = 11\nContextual: n = 19\n(not model origins)", dashed=True, fontsize=6.8)
    box(ax, 0.68, 0.085, 0.30, 0.105, "Excluded identities", "Application-only: n = 31\nOut of scope: n = 24; language: n = 15", fontsize=6.8)

    arrow(ax, 0.28, 0.838, 0.28, 0.803)
    arrow(ax, 0.28, 0.748, 0.28, 0.717)
    arrow(ax, 0.52, 0.684, 0.58, 0.684)
    arrow(ax, 0.28, 0.652, 0.28, 0.618)
    arrow(ax, 0.28, 0.548, 0.28, 0.516)
    arrow(ax, 0.77, 0.548, 0.77, 0.516)
    arrow(ax, 0.28, 0.456, 0.38, 0.420)
    arrow(ax, 0.77, 0.456, 0.62, 0.420)
    arrow(ax, 0.50, 0.350, 0.50, 0.317)
    arrow(ax, 0.50, 0.265, 0.17, 0.190)
    arrow(ax, 0.50, 0.265, 0.50, 0.190)
    arrow(ax, 0.50, 0.265, 0.83, 0.190)
    save(fig, "figure1_prisma_flow")


def figure2() -> None:
    fig = plt.figure(figsize=(8.2, 6.1))
    grid = fig.add_gridspec(1, 2, width_ratios=[2.3, 5.7], left=0.02, right=0.98, top=0.82, bottom=0.10, wspace=0.03)
    labels = fig.add_subplot(grid[0, 0])
    ax = fig.add_subplot(grid[0, 1])
    labels.set_xlim(0, 1)
    labels.set_ylim(-0.15, 6.55)
    labels.axis("off")
    ax.set_xlim(1984, 2031)
    ax.set_ylim(-0.15, 6.55)
    ax.axis("off")
    fig.text(0.5, 0.965, "Structural evolution of Core A BPR/VDF model development", ha="center", fontsize=13, weight="bold")
    fig.text(0.5, 0.925, "Seven structural families (n = 56); points show representative model-development studies", ha="center", fontsize=8)
    for year in [1985, 1990, 2000, 2010, 2020, 2026]:
        ax.vlines(year, -0.15, 6.55, color="#D0D0D0", linewidth=0.65)
        ax.text(year, 6.67, str(year), ha="center", va="bottom", fontsize=7)
    lanes = [
        ("BPR power modifications", 16, 6, [(1987, "Kim & Mahmassani"), (2005, "Yun et al."), (2021, "Saric & Lovric")]),
        ("Alternative static\nanalytic VDFs", 5, 5, [(1990, "Spiess"), (1991, "Akcelik"), (2016.5, "So lineage")]),
        ("Flow-speed-density /\nFD-derived", 5, 4, [(1986, "Shieh & Walton"), (2012, "Chen et al."), (2023, "Pan et al.")]),
        ("Capacity / queue /\noversaturation", 9, 3, [(2010, "STAQ"), (2022, "Pan et al."), (2025, "Shi et al.")]),
        ("Stochastic / reliability /\nuncertainty", 12, 2, [(2008, "Lam et al."), (2023, "Gore et al."), (2025, "Kato et al.")]),
        ("Dynamic / time-dependent\nLPFs", 3, 1, [(2003, "Li"), (2022, "Pan et al.")]),
        ("Data-driven / hybrid\nimpedance", 6, 0, [(2019, "Liang et al."), (2022, "Huo et al."), (2025, "Al-Haydari")]),
    ]
    labels.text(0.02, 6.68, "Structural family", fontsize=7.5, weight="bold", ha="left")
    labels.text(0.95, 6.68, "n", fontsize=7.5, weight="bold", ha="right")
    for label, count, y, points in lanes:
        ax.hlines(y, 1985, 2026, color=MID, linewidth=0.75)
        labels.text(0.02, y, label, va="center", ha="left", fontsize=7.0, weight="bold")
        labels.text(0.95, y, str(count), va="center", ha="right", fontsize=7.2)
        for idx, (year, point_label) in enumerate(points):
            ax.plot(year, y, marker="o", color=BLACK, markersize=3.6)
            offset = 0.18 if idx % 2 == 0 else -0.23
            va = "bottom" if offset > 0 else "top"
            ax.text(year + 0.25, y + offset, f"{point_label} ({int(year) if year != 2016.5 else '2016-17'})", fontsize=6.1, va=va, ha="left")
    fig.text(
        0.02,
        0.035,
        "Representative labels are selected from the confirmed Core A matrix; the complete 56-study inventory is reported in Table S1.",
        ha="left",
        va="center",
        fontsize=6.5,
    )
    save(fig, "figure2_structural_evolution")


def figure3() -> None:
    fig, ax = plt.subplots(figsize=(7.1, 8.0))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.text(0.5, 0.975, "From curve replacement to layered impedance design", ha="center", va="top", fontsize=13, weight="bold")
    ax.text(0.5, 0.943, "Review-derived architecture for next-generation assignment-compatible VDFs", ha="center", va="top", fontsize=8)
    layers = [
        (0.835, "Observed or assigned loading", "Flow or demand, vehicle composition and operating conditions", "white"),
        (0.705, "Interpretable base impedance kernel", "BPR, conical or FD-derived baseline with auditable parameters", ACCENT),
        (0.575, "Traffic-state representation", "V/C, density, binding capacity, queue, discharge and residual demand", "white"),
        (0.445, "Context adjustment", "HGV share, signals, geometry, weather, road condition and time", "white"),
        (0.315, "Uncertainty and reliability layer", "Stochastic capacity, travel-time distribution and reliability cost", "white"),
        (0.185, "Assignment and deployment tests", "Monotonicity, convergence, stability, transferability and decision relevance", ACCENT),
    ]
    for idx, (y, heading, text, face) in enumerate(layers):
        box(ax, 0.13, y, 0.74, 0.075, heading, text, face=face, fontsize=6.7)
        if idx < len(layers) - 1:
            arrow(ax, 0.50, y, 0.50, layers[idx + 1][0] + 0.075)
    box(ax, 0.04, 0.035, 0.43, 0.090, "Evidence pressure", "Capacity/VOC treatment: 32 Core A studies\nState, context and uncertainty motivate layers.", face=LIGHT, fontsize=6.4)
    box(ax, 0.53, 0.035, 0.43, 0.090, "Validation obligation", "Independent transfer and network testing\nremain sparse in the confirmed evidence.", face=LIGHT, fontsize=6.4)
    ax.text(
        0.50,
        0.005,
        "The architecture states review-derived requirements; it is not a proposed or validated new equation.",
        ha="center",
        va="bottom",
        fontsize=6.3,
    )
    save(fig, "figure3_next_generation_framework")


def main() -> None:
    figure1()
    figure2()
    figure3()
    print(f"created={OUT / 'figure1_prisma_flow.png'}")
    print(f"created={OUT / 'figure2_structural_evolution.png'}")
    print(f"created={OUT / 'figure3_next_generation_framework.png'}")


if __name__ == "__main__":
    main()
