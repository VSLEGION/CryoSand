"""Schematic figures for the written report (no physics, no CoolProp).

    python scripts/make_schematics.py
Writes report/figures/sch1_heat_path.*, sch2_closures.*, sch3_architecture.*
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "report" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

BLUE, GREEN, ORANGE = "#2a78d6", "#1baf7a", "#eb6834"
INK, INK2, FILL, WARM = "#0b0b0b", "#52514e", "#eef3fb", "#fbe3d6"
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
                     "mathtext.fontset": "stix", "font.size": 11, "savefig.dpi": 300})


def save(fig, name):
    for ext in ("pdf", "png"):
        fig.savefig(OUT / f"{name}.{ext}", bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


def box(ax, x, y, w, h, text, fc="white", ec=INK2, fs=11, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fc, ec=ec, lw=1.1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "normal", color=INK)


def arrow(ax, p, q, text="", off=(0, 0.12), color=INK2, ls="-", fs=10.5, ha="center"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=12, lw=1.2,
                                 color=color, linestyle=ls, shrinkA=2, shrinkB=2))
    if text:
        ax.text((p[0] + q[0]) / 2 + off[0], (p[1] + q[1]) / 2 + off[1], text,
                ha=ha, va="bottom", fontsize=fs, color=INK)


def resistor(ax, x0, x1, y, n=6, amp=0.09, color=INK2):
    """Zig-zag resistor symbol between x0 and x1 at height y."""
    xs, ys = [x0], [y]
    lead = 0.15 * (x1 - x0)
    xs.append(x0 + lead); ys.append(y)
    step = (x1 - x0 - 2 * lead) / (2 * n)
    for i in range(2 * n):
        xs.append(x0 + lead + (i + 0.5) * step)
        ys.append(y + (amp if i % 2 == 0 else -amp))
    xs += [x1 - lead, x1]; ys += [y, y]
    ax.plot(xs, ys, color=color, lw=1.2)


# ------------------------------------------------ 1. heat path / network ---
def heat_path():
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    ax.set_xlim(0, 10.4); ax.set_ylim(0, 5.2); ax.axis("off")

    box(ax, 0.05, 3.55, 1.6, 1.1, "Sun and\nEarth (L0)", fc="#fff6d9")
    box(ax, 2.35, 3.55, 1.7, 1.1, "Outer\nsurface $T_s$")
    box(ax, 8.45, 3.55, 1.9, 1.1, "Liquid\n$T_{sat}$ (L3)", fc=FILL)
    arrow(ax, (1.7, 4.1), (2.35, 4.1), r"$q_{abs}$", off=(0, 0.12))

    # series path: MLI then wall
    y = 4.1
    resistor(ax, 4.1, 6.3, y)
    ax.text(5.2, y - 0.42, r"MLI: $n\,R_{blanket}$ (L1)", ha="center", fontsize=10.5)
    resistor(ax, 6.3, 8.4, y, n=3)
    ax.text(7.35, y - 0.42, r"wall: $R_{wall}$ (L2)", ha="center", fontsize=10.5)
    # parallel strut path
    ax.plot([4.1, 4.1], [y, 2.85], color=INK2, lw=1.2)
    ax.plot([8.4, 8.4], [2.85, y], color=INK2, lw=1.2)
    resistor(ax, 4.1, 8.4, 2.85, n=8)
    ax.text(6.35, 2.45, r"struts and pipes: $1/G_{strut}$ (parallel, L1)", ha="center", fontsize=10.5)
    ax.text(6.25, 4.45, r"$\dot Q_{leak}$ = series path + parallel path", ha="center",
            fontsize=10.5, color=BLUE)

    # active branch
    box(ax, 8.45, 0.2, 1.9, 1.15, "Cryocooler\n(L4)", fc="#e6f6ef")
    arrow(ax, (9.4, 3.55), (9.4, 1.35), r"$\dot Q_{lift}$", off=(0.12, -0.1), color=GREEN, ha="left")
    box(ax, 4.9, 0.2, 2.2, 1.15, "Power system\n$s_{pow}$", fc="#f3f2ee")
    arrow(ax, (7.1, 0.78), (8.45, 0.78), r"$W_{in}$", off=(0, 0.08), color=GREEN)
    box(ax, 0.05, 0.2, 2.9, 1.15, "Radiator to 4 K sink\n$A_{rad}$, $s_{rad}$", fc="#f3f2ee")
    ax.add_patch(FancyArrowPatch((9.4, 0.2), (1.5, 0.2), connectionstyle="arc3,rad=-0.0",
                                 arrowstyle="-|>", mutation_scale=12, lw=1.2, color=ORANGE,
                                 shrinkA=0, shrinkB=0))
    ax.text(3.7, -0.05, r"$\dot Q_{reject}=\dot Q_{lift}+W_{in}$", ha="center", va="top",
            fontsize=10.5, color=INK)
    ax.text(0.1, 2.75, "Passive strategy: more MLI,\naccept boil-off $\\dot Q_{leak}/h_{fg}$",
            fontsize=10.5, color=INK2, va="top")
    save(fig, "sch1_heat_path")


# ---------------------------------------------------- 2. three closures ---
def tank(ax, x, title, kind):
    w, h = 2.2, 3.0
    ax.add_patch(Rectangle((x, 0.3), w, h, fc="white", ec=INK2, lw=1.4))
    liq = 0.9 * h
    if kind == "vented":
        ax.add_patch(Rectangle((x, 0.3), w, liq, fc=FILL, ec="none"))
        ax.add_patch(FancyArrowPatch((x + w / 2, 0.3 + h - 0.05), (x + w / 2, 0.3 + h + 0.55),
                                     arrowstyle="-|>", mutation_scale=12, color=ORANGE, lw=1.3))
        ax.text(x + w / 2 + 0.1, 0.3 + h + 0.3, r"vent $\dot m=\dot Q/h_{fg}$", fontsize=10.5, ha="left")
        note = "P constant (1 atm)"
    elif kind == "hom":
        ax.add_patch(Rectangle((x, 0.3), w, h, fc="#f6d0bc", ec="none", alpha=0.55))
        ax.add_patch(Rectangle((x, 0.3), w, liq, fc="#f3b99b", ec="none", alpha=0.55))
        ax.text(x + w / 2, 0.3 + liq / 2, "all mass\nshares heat", ha="center", va="center", fontsize=10.5)
        note = "slowest pressure rise"
    else:
        layer = 0.28
        ax.add_patch(Rectangle((x, 0.3), w, liq - layer, fc=FILL, ec="none"))
        ax.add_patch(Rectangle((x, 0.3 + liq - layer), w, layer, fc="#eb6834", ec="none", alpha=0.75))
        ax.add_patch(Rectangle((x, 0.3 + liq), w, h - liq, fc="#f6d0bc", ec="none", alpha=0.8))
        ax.text(x + w / 2, 0.3 + (liq - layer) / 2, "cold zone\n(inert)", ha="center",
                va="center", fontsize=10.5)
        ax.annotate(r"warm zone: $m_{surf}$ + ullage", xy=(x + w, 0.3 + liq - 0.1),
                    xytext=(x + w - 0.6, 0.3 + h + 0.45), fontsize=10.5, ha="left",
                    arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
        note = "fastest pressure rise"
    ax.add_patch(Rectangle((x, 0.3), w, h, fc="none", ec=INK2, lw=1.4))
    for yy in (1.0, 2.0, 3.0):  # heat in through the walls
        ax.add_patch(FancyArrowPatch((x - 0.45, yy * 0.95), (x - 0.02, yy * 0.95),
                                     arrowstyle="-|>", mutation_scale=9, color=INK2, lw=1.0))
    ax.text(x + w / 2, -0.15, title, ha="center", va="top", fontsize=10, fontweight="bold")
    ax.text(x + w / 2, -0.95, note, ha="center", va="top", fontsize=10.5, color=INK2)


def closures():
    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    ax.set_xlim(-0.6, 13.2); ax.set_ylim(-1.5, 4.3); ax.axis("off")
    tank(ax, 0.0, "Vented\n", "vented")
    tank(ax, 4.0, "Homogeneous\n(slow bound)", "hom")
    tank(ax, 8.0, "Two-zone surface\n(fast bound)", "surf")
    save(fig, "sch2_closures")


# ---------------------------------------------------- 3. code structure ---
def architecture():
    fig, ax = plt.subplots(figsize=(7.0, 3.3))
    ax.set_xlim(-1.5, 10.55); ax.set_ylim(-0.05, 5.3); ax.axis("off")
    for yl, t in ((4.7, "Tier 3\nscripts"), (2.7, "Tier 2\nassembly"), (0.7, "Tier 1\npure\nphysics")):
        ax.text(-0.75, yl, t, fontsize=10.5, color=INK2, fontweight="bold", va="center", ha="center")
    fs = 10.5
    box(ax, 0.0, 4.2, 3.2, 1.0, "run_case.py\ncases and sweeps", fs=fs)
    box(ax, 3.7, 4.2, 3.2, 1.0, "make_figures.py\nfigures and macros", fs=fs)
    box(ax, 7.6, 4.2, 2.8, 1.0, "report\n(uses macros)", fs=fs, fc="#f3f2ee")
    box(ax, 0.0, 2.2, 2.3, 1.0, "parameters.yaml\n(register)", fs=fs, fc="#fff6d9")
    box(ax, 2.7, 2.2, 1.7, 1.0, "scenario.py", fs=fs)
    box(ax, 4.8, 2.2, 1.8, 1.0, "model.py\nclosed tank", fs=fs)
    box(ax, 7.0, 2.2, 1.8, 1.0, "trade.py\noptimise, $t^*$", fs=fs)
    box(ax, 9.1, 2.2, 1.3, 1.0, "CoolProp", fs=fs, fc=FILL)
    box(ax, 0.0, 0.1, 5.2, 1.2, "layers L0 to L5:\nenvironment, insulation, wall,\n"
        "ullage, cooling, closure", fs=fs, fc="#e6f6ef")
    box(ax, 5.6, 0.1, 4.8, 1.2, "core:\nconstants, network, types,\nproperties (CoolProp wrapper)",
        fs=fs, fc="#e6f6ef")
    arrow(ax, (2.3, 2.7), (2.7, 2.7))
    arrow(ax, (9.75, 2.2), (9.75, 1.2))
    arrow(ax, (3.55, 3.2), (1.6, 4.2))
    arrow(ax, (3.55, 3.2), (5.0, 4.2))
    arrow(ax, (5.7, 3.2), (5.6, 4.2))
    arrow(ax, (7.9, 3.2), (6.4, 4.2))
    arrow(ax, (6.9, 4.7), (7.6, 4.7))
    arrow(ax, (2.6, 1.2), (5.5, 2.2))
    arrow(ax, (3.6, 1.2), (7.6, 2.2))
    save(fig, "sch3_architecture")


def build(out_dir=None):
    """Regenerate all schematics, optionally into `out_dir` (so make_figures.py
    can drive them into a per-report figures directory)."""
    global OUT
    if out_dir is not None:
        OUT = Path(out_dir)
        OUT.mkdir(parents=True, exist_ok=True)
    heat_path()
    closures()
    architecture()
    print("schematics written to", OUT)


if __name__ == "__main__":
    build()
