# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib==3.10.3", "numpy==2.2.6"]
# ///
"""Render the manuscript figure from tabulated equilibria and the archived bridge geometry."""
import csv
import json
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "figures"
SLATE, BLUE, GREEN, RUST = "#536d7a", "#2a6498", "#277d66", "#bd542b"
LIGHT, GRAY = "#d5dde0", "#627078"
SERIES = [
    ("h0", "H0 web", SLATE, "-", "o"),
    ("h0-matched", "H0 matched rise", BLUE, "--", "^"),
    ("h3", "H3 hangers", GREEN, "-", "s"),
]


def read_table(name):
    with (DATA / name).open() as f:
        return list(csv.DictReader(f))


def column(rows, key):
    return [float(r[key]) for r in rows]


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", linewidth=0.4, color="#e5e8e9")
    ax.set_axisbelow(True)
    ax.tick_params(length=2.6, width=0.55, pad=2)


def panel_label(fig, slot, letter, structure=None):
    box = slot.get_position(fig)
    fig.text(box.x0 - 0.073, box.y1 + 0.012, f"({letter})",
             fontsize=11.3, weight="bold", va="bottom")
    if structure:
        fig.text(box.x0, box.y1 + 0.012, structure, fontsize=9.6, weight="bold", va="bottom")


def deck_profiles(ax):
    rows = read_table("deck_profiles.csv")
    pressures = [(0, SLATE), (2.5, GREEN), (5, BLUE), (10, RUST)]
    for pressure, color in pressures:
        midpoint = []
        for name, dash in [("h0", "-"), ("h3", (0, (3, 2)))]:
            edge = [r for r in rows if r["series"] == name and r["side"] == "0"
                    and float(r["pressure_kPa"]) == pressure and float(r["x_m"]) <= 0]
            x, y = column(edge, "x_m"), column(edge, "y_mm")
            ax.plot(x, y, linestyle=dash, color=color, lw=1.30)
            ax.plot(x[-1], y[-1], marker="o", color=color, markersize=2.2)
            midpoint.append(y[-1])
        ax.text(1.9, sum(midpoint) / len(midpoint), f"{pressure:g} kPa",
                color=color, fontsize=7.2, va="center")
    ax.axhline(0, color="#aab4b8", lw=0.55, zorder=0)
    ax.set(xlim=(-78, 18), ylim=(-95, 43), xticks=[-75, -50, -25, 0],
           yticks=[-80, -40, 0, 40], xlabel="Longitudinal coordinate (m)",
           ylabel="Vertical displacement (mm)")
    ax.legend(handles=[Line2D([0], [0], color="#35434b", lw=1.3, label="H0 web"),
                       Line2D([0], [0], color="#35434b", lw=1.3, ls=(0, (3, 2)), label="H3 hangers")],
              loc="lower left", handlelength=2.0)


def bridge_sweep(ax, rows, key, ylabel, fractions=False):
    for name, label, color, dash, marker in SERIES:
        selected = [r for r in rows if r["series"] == name]
        ax.plot(column(selected, "pressure_kPa"), column(selected, key),
                color=color, ls=dash, lw=1.25, marker=marker, ms=2.8,
                mew=0.65, mfc="white" if name != "h3" else color, label=label)
    ax.set(xlim=(-0.14, 10.15), xticks=[0, 2.5, 5, 7.5, 10],
           xlabel="Deck pressure (kPa)", ylabel=ylabel)
    ax.xaxis.set_major_formatter(mpl.ticker.FormatStrFormatter("%g"))
    if fractions:
        ax.set(ylim=(55, 103), yticks=[60, 70, 80, 90, 100])
    else:
        ax.set(ylim=(-3, 125), yticks=[0, 30, 60, 90, 120])
        ax.legend(loc="upper left", handlelength=2.2)


def recruitment_panel(fig, slot, metrics):
    grid = slot.subgridspec(2, 1, height_ratios=[1.25, 1], hspace=0.10)
    ax = fig.add_subplot(grid[0])
    tab = fig.add_subplot(grid[1])
    model_path = HERE.parents[1] / "public/research/evidence/H0_H3/models/H0/model.v1.json"
    model = json.loads(model_path.read_text())
    nodes = model["nodes"]
    change = metrics["bridge"]["recruitment"]
    gained = set(change["h0"]["gained"])
    background, old_cables, new_cables = [], [], []
    for member in model["members"]:
        a, b = nodes[member["a"]], nodes[member["b"]]
        if a.get("side") != 0 or b.get("side") != 0:
            continue
        segment = [a["position"][:2], b["position"][:2]]
        if member["behavior"] == "tension_only_cable":
            (new_cables if member["id"] in gained else old_cables).append(segment)
        elif member["type"] in ("rib", "root", "deck"):
            background.append(segment)
    for segments, color, width in [(background, SLATE, 0.45), (old_cables, LIGHT, 0.40),
                                   (new_cables, RUST, 0.93)]:
        ax.add_collection(LineCollection(segments, colors=color, linewidths=width))
    ax.set(xlim=(-80, 80), ylim=(-12, 34), aspect="equal")
    ax.axis("off")
    ax.text(0.98, 0.92, f"{change['p0_kPa']:g}–{change['p1_kPa']:g} kPa",
            transform=ax.transAxes, ha="right", fontsize=7.2)
    ax.text(0.5, 0.025, f"{len(new_cables)} newly taut",
            transform=ax.transAxes, ha="center", color=RUST, fontsize=7.35)
    tab.set_axis_off()
    tab.set(xlim=(0, 1), ylim=(0, 1))
    tab.text(0.68, 0.88, "Midspan compliance (mm/kPa)", ha="center", fontsize=7.6)
    columns = [(0.43, "H0", "h0", SLATE), (0.68, "H0 matched", "h0-matched", BLUE),
               (0.93, "H3", "h3", GREEN)]
    tab.text(0, 0.61, "Pressure", fontsize=7.25)
    for x, label, _, color in columns:
        tab.text(x, 0.61, label, ha="center", fontsize=7.25, weight="bold", color=color)
    tab.plot([0, 1], [0.51, 0.51], lw=0.55, color=LIGHT)
    for y, label, key in [(0.28, "0–2.5 kPa", "low_mm_per_kPa"),
                           (0.01, "7.5–10 kPa", "high_mm_per_kPa")]:
        tab.text(0, y, label, fontsize=7.6)
        for x, _, name, _ in columns:
            value = metrics["bridge"]["slopes"][name][key]
            tab.text(x, y, f"{value:.2f}", ha="center", fontsize=7.6)


def tower_panel(fig, slot):
    grid = slot.subgridspec(2, 1, height_ratios=[2.05, 1.0], hspace=0.17)
    top = fig.add_subplot(grid[0])
    err = fig.add_subplot(grid[1], sharex=top)
    for ax in (top, err):
        style(ax)
    rows = read_table("wind.csv")
    rows += [dict(rows[0], angle_deg=360)]
    angle = column(rows, "angle_deg")
    top.plot(angle, column(rows, "max_horizontal_mm"), color=BLUE, label="Studio solve",
             marker="o", ms=2.2, lw=1.2)
    top.plot(angle, column(rows, "superposed_max_horizontal_mm"), color=RUST,
             label="Superposition", ls=(0, (3, 2)), lw=1.15)
    top.set(ylim=(55, 121), yticks=[60, 80, 100, 120], ylabel="Peak drift (mm)")
    top.tick_params(axis="x", labelbottom=False)
    top.legend(loc="lower left", handlelength=1.8,
               bbox_to_anchor=(-0.01, -0.01), fontsize=7.0)
    errors = column(rows, "max_horizontal_field_error_mm")
    err.fill_between(angle, 0, errors, color="#dbe4e8")
    err.plot(angle, errors, color=SLATE, lw=1.0)
    err.set(xlim=(0, 360), ylim=(0, 11), xticks=[0, 90, 180, 270, 360],
            yticks=[0, 10], xlabel="Wind direction (°)", ylabel="Error (mm)")
    err.text(0.53, 0.72, f"{max(errors):.1f} mm", transform=err.transAxes, fontsize=7.4)


def roof_panel(ax):
    rows = read_table("roof.csv")
    for name, label, color, marker in [("roof-full", "Full roof", BLUE, "o"),
                                       ("roof-half", "Half roof", RUST, "s")]:
        trial = [r for r in rows if r["series"] == name]
        onset = next(r for r in trial if r["onset_check"] == "True")
        endpoint = float(onset["downward_force_kN"])
        valid = [r for r in trial if float(r["downward_force_kN"]) < endpoint] + [onset]
        ax.plot(column(valid, "downward_force_kN"), column(valid, "min_net_kN"),
                color=color, lw=1.35, marker=marker, ms=2.5, mew=0.6,
                mfc="white" if name == "roof-full" else color, label=label)
        ax.plot(endpoint, 0, marker=marker, color=color, markersize=3.8)
        ax.text(endpoint, -1.25, f"{endpoint:.1f}", va="top", ha="center",
                fontsize=7.6, color=color, weight="bold")
    ax.axhline(0, lw=0.65, color="#697579", zorder=0)
    ax.set(xlim=(-5, 350), ylim=(-3.4, 19.5), xticks=[0, 100, 200, 300],
           yticks=[0, 5, 10, 15], xlabel="Total downward force (kN)",
           ylabel="Minimum net tension (kN)")
    ax.legend(loc="upper right", handlelength=2.0)


def main():
    mpl.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
        "font.size": 8.1, "axes.labelsize": 8.4, "axes.labelpad": 3, "axes.linewidth": 0.6,
        "axes.edgecolor": "#51595d", "xtick.labelsize": 7.6, "ytick.labelsize": 7.6,
        "legend.fontsize": 7.5, "legend.frameon": False, "legend.borderpad": 0.2,
        "legend.labelspacing": 0.25, "legend.handletextpad": 0.45, "pdf.fonttype": 42,
        "savefig.facecolor": "white",
    })
    bridge = read_table("bridge.csv")
    metrics = json.loads((DATA / "metrics.json").read_text())
    fig = plt.figure(figsize=(7.15, 6.65))
    grid = fig.add_gridspec(3, 2, left=0.099, right=0.975, top=0.947, bottom=0.071,
                            wspace=0.34, hspace=0.59)
    other_structures = {"e": "Loop Towers", "f": "Woven-Wing Pavilion"}
    for index, letter in enumerate("abcdef"):
        panel_label(fig, grid[index // 2, index % 2], letter, other_structures.get(letter))
    a = fig.add_subplot(grid[0, 0])
    b = fig.add_subplot(grid[0, 1])
    c = fig.add_subplot(grid[1, 0])
    f = fig.add_subplot(grid[2, 1])
    for ax in (a, b, c, f):
        style(ax)
    deck_profiles(a)
    bridge_sweep(b, bridge, "peak_deck_increment_mm", "Peak deck increment (mm)")
    bridge_sweep(c, bridge, "taut_percent", "Taut cables (%)", fractions=True)
    recruitment_panel(fig, grid[1, 1], metrics)
    tower_panel(fig, grid[2, 0])
    roof_panel(f)
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT / "load_paths.pdf")
    fig.savefig(OUT / "load_paths.png", dpi=240)
    plt.close(fig)


if __name__ == "__main__":
    main()
