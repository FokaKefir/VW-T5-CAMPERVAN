"""Egységes stílusú ábrák a dolgozathoz (matplotlib, PDF/PNG).

Szabályok: minden mennyiség saját tengelyen (nincs kettős y-tengely), a komponensek
színe minden ábrán ugyanaz, a töltési szakaszok szürke sávokkal + felirattal jelölve.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

# Komponens -> szín (fix hozzárendelés, nem sorrend szerint)
C = {
    "akku": "#257de0",
    "napelem": "#f47230",
    "dcdc": "#00b894",
    "huto": "#6a4ce2",
    "ref": "#666666",
}
TEXT = "#191919"
GRID = "#e6e6e6"
STAGE_FILL = {"Bulk": "#eeeeee", "Absorption": "#dcdcdc", "Float": "#f7f7f7", "Kész": "#f7f7f7"}

FIG_W = 6.3  # inch – A4 szövegszélesség


def use_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
            "mathtext.fontset": "stix",
            "font.size": 9,
            "axes.titlesize": 9,
            "axes.labelsize": 9,
            "legend.fontsize": 8,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "axes.edgecolor": "#999999",
            "axes.labelcolor": TEXT,
            "xtick.color": "#666666",
            "ytick.color": "#666666",
            "axes.grid": True,
            "axes.axisbelow": True,
            "grid.color": GRID,
            "grid.linewidth": 0.6,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "lines.linewidth": 1.5,
            "legend.frameon": False,
            "figure.dpi": 150,
            "savefig.bbox": "tight",
        }
    )


def save(fig: Figure, name: str, targets: list[tuple[Path, tuple[str, ...]]]) -> None:
    """Ábra mentése; targets: (mappa, formátumok), pl. (docs/latex/figures, ("pdf",))."""
    for d, formats in targets:
        d.mkdir(parents=True, exist_ok=True)
        for fmt in formats:
            if fmt == "pdf":
                # dátum nélkül: azonos ábra -> azonos fájl (a git csak a valódi változást látja)
                fig.savefig(d / f"{name}.pdf", metadata={"CreationDate": None})
            else:
                fig.savefig(d / f"{name}.{fmt}", dpi=200)
    plt.close(fig)


def stage_bands(axes, t: pd.Series, stage: pd.Series, label_ax=None) -> None:
    """Töltési szakaszok szürke háttérsávként, a felső tengelyen felirattal."""
    seg = (stage != stage.shift()).cumsum()
    label_ax = label_ax or axes[0]
    for _, grp in stage.groupby(seg):
        name = grp.iloc[0]
        if name not in STAGE_FILL:
            continue
        t0, t1 = t.loc[grp.index[0]], t.loc[grp.index[-1]]
        for ax in axes:
            ax.axvspan(t0, t1, color=STAGE_FILL[name], zorder=0, lw=0)
        frac = (t1 - t0) / (t.iloc[-1] - t.iloc[0])
        if frac > 0.008:
            short = {"Absorption": "Abs."}.get(name, name) if frac < 0.06 else name
            label_ax.text(
                (t0 + t1) / 2,
                1.02,
                short,
                transform=label_ax.get_xaxis_transform(),
                ha="center",
                va="bottom",
                fontsize=8,
                color="#444444",
            )


def _stack(n: int, height: float = 1.55):
    fig, axes = plt.subplots(n, 1, figsize=(FIG_W, height * n + 0.4), sharex=True)
    return fig, np.atleast_1d(axes)


# --- Ábrák ---------------------------------------------------------------------


def fig_pv_curves(pv, states=("felhos", "napos")) -> Figure:
    labels = {"felhos": "Felhős", "napos": "Napos", "stc": "STC"}
    shades = {"felhos": "#f9b48f", "napos": "#f47230", "stc": "#b84d14"}
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(FIG_W, 2.6))
    cases = [("felhos", *pv.p.states["felhos"]), ("stc", 1000.0, 25.0)]
    cases += [("napos", *pv.p.states["napos"])]
    for key, g, t in cases:
        v, i, p = pv.iv_curve(g, t)
        op = pv.mpp(g, t)
        ax1.plot(v, i, color=shades[key], label=f"{labels[key]}: {g:.0f} W/m², {t:.0f} °C")
        ax2.plot(v, p, color=shades[key])
        ax1.plot(op.v_mp, op.i_mp, "o", ms=4, color=shades[key])
        ax2.plot(op.v_mp, op.p_mp, "o", ms=4, color=shades[key])
        ax2.annotate(
            f"{op.p_mp:.0f} W",
            (op.v_mp, op.p_mp),
            xytext=(6, -3),
            textcoords="offset points",
            fontsize=8,
            color=TEXT,
        )
    ax1.set(xlabel="U [V]", ylabel="I [A]", xlim=(0, 26), ylim=(0, None))
    ax2.set(xlabel="U [V]", ylabel="P [W]", xlim=(0, 26), ylim=(0, None))
    ax1.legend(loc="lower left")
    fig.tight_layout()
    return fig


def fig_mppt_po(df: pd.DataFrame) -> Figure:
    fig, axes = _stack(3, 1.3)
    axes[0].plot(df["t"], df["g"], color=C["ref"])
    axes[0].set_ylabel("G [W/m²]")
    axes[1].plot(df["t"], df["p_mpp"], color=C["ref"], ls="--", lw=1, label="$P_{MPP}$ (elméleti)")
    axes[1].plot(df["t"], df["p_pv"], color=C["napelem"], label="$P_{PV}$ (P&O)")
    axes[1].set_ylabel("P [W]")
    axes[1].legend(loc="center right", ncol=2)
    axes[2].plot(df["t"], df["u_pv"], color=C["napelem"])
    axes[2].set(ylabel="$U_{PV}$ [V]", xlabel="t [s]")
    fig.tight_layout()
    return fig


def fig_charge(df: pd.DataFrame, source: str) -> Figure:
    """U, I, P, SOC idősor egy töltőre (source: 'dcdc' vagy 'mppt')."""
    i_col, p_col, st_col = f"i_{source}", f"p_{source}", f"{source}_stage"
    color = C["dcdc"] if source == "dcdc" else C["napelem"]
    fig, axes = _stack(4)
    t = df["t_h"]
    axes[0].plot(t, df["u_batt"], color=C["akku"])
    axes[0].axhline(14.4, color=C["ref"], ls=":", lw=1)
    axes[0].text(t.iloc[0], 14.42, "BMS túltöltés-határ 14,4 V", fontsize=7, color="#666666")
    axes[0].set(ylabel="$U_{akku}$ [V]", ylim=(12.6, 14.7))
    axes[1].plot(t, df[i_col], color=color)
    axes[1].set(ylabel="$I_{töltő}$ [A]", ylim=(0, None))
    axes[2].plot(t, df[p_col], color=color)
    if source == "mppt":
        axes[2].plot(t, df["p_pv_mpp"], color=C["ref"], ls="--", lw=1, label="$P_{MPP}$ elérhető")
        axes[2].legend(loc="upper right")
    axes[2].set(ylabel="$P_{töltő}$ [W]", ylim=(0, None))
    axes[3].plot(t, df["soc"], color=C["akku"])
    axes[3].set(ylabel="SOC [%]", xlabel="t [h]", ylim=(0, 105))
    stage_bands(axes, t, df[st_col])
    fig.tight_layout()
    return fig


def fig_fridge(df: pd.DataFrame) -> Figure:
    fig, axes = _stack(2, 1.8)
    t = df["t_h"]
    axes[0].plot(t, df["t_ref"], color=C["ref"], ls="--", lw=1, label="$T_{ref}$")
    axes[0].plot(t, df["t_fridge"], color=C["huto"], label="$T_{belső}$")
    axes[0].set_ylabel("T [°C]")
    axes[0].legend(loc="upper right")
    axes[1].step(t, df["p_fridge"], where="post", color=C["huto"], lw=1)
    axes[1].set(ylabel="$P_{hűtő}$ [W]", xlabel="t [h]", ylim=(0, None))
    fig.tight_layout()
    return fig


def fig_overview(df: pd.DataFrame) -> Figure:
    """48 órás forgatókönyv: teljesítmények, akkufeszültség, SOC, hűtő hőmérséklet."""
    fig, axes = _stack(4, 1.45)
    t = df["t_h"]
    axes[0].plot(t, df["p_mppt"], color=C["napelem"], label="Napelem (MPPT ki)")
    axes[0].plot(t, df["p_dcdc"], color=C["dcdc"], label="DC-DC")
    axes[0].plot(t, df["p_fridge"], color=C["huto"], lw=0.8, label="Hűtő")
    axes[0].set(ylabel="P [W]", ylim=(0, None))
    axes[0].legend(loc="upper right", ncol=3)
    axes[1].plot(t, df["u_batt"], color=C["akku"])
    axes[1].set_ylabel("$U_{akku}$ [V]")
    axes[2].plot(t, df["soc"], color=C["akku"])
    axes[2].set(ylabel="SOC [%]", ylim=(0, 105))
    axes[3].plot(t, df["t_fridge"], color=C["huto"])
    axes[3].set(ylabel="$T_{hűtő}$ [°C]", xlabel="t [h]")
    for ax in axes:
        ax.set_xticks(np.arange(0, t.iloc[-1] + 1, 6))
    fig.tight_layout()
    return fig


def fig_energy_bars(items: dict[str, float], colors: dict[str, str]) -> Figure:
    fig, ax = plt.subplots(figsize=(FIG_W, 2.0))
    names = list(items)
    vals = [items[k] for k in names]
    bars = ax.barh(names, vals, color=[colors[k] for k in names], height=0.6)
    for b, v in zip(bars, vals, strict=True):
        ax.text(
            v + max(vals) * 0.01,
            b.get_y() + b.get_height() / 2,
            f"{v:.0f} Wh",
            va="center",
            fontsize=8,
            color=TEXT,
        )
    ax.set_xlabel("Energia [Wh]")
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_axisbelow(True)
    ax.set_xlim(0, max(vals) * 1.15)
    fig.tight_layout()
    return fig


def fig_autonomy(df: pd.DataFrame) -> Figure:
    fig, axes = _stack(2, 1.7)
    d = df["t_h"] / 24.0
    axes[0].plot(d, df["soc"], color=C["akku"])
    axes[0].set(ylabel="SOC [%]", ylim=(0, 105))
    axes[1].plot(d, df["u_batt"], color=C["akku"])
    axes[1].set(ylabel="$U_{akku}$ [V]", xlabel="t [nap]")
    fig.tight_layout()
    return fig


def fig_fridge_sweep(sweep: pd.DataFrame) -> Figure:
    fig, ax = plt.subplots(figsize=(FIG_W, 2.3))
    shades = ["#9e8cf0", "#6a4ce2", "#3f2a9e"]
    for (t_amb, grp), col in zip(sweep.groupby("t_ambient"), shades, strict=False):
        ax.plot(grp["t_ref"], grp["wh_per_day"], "o-", ms=4, color=col, label=f"{t_amb:.0f} °C")
    ax.set(xlabel="$T_{ref}$ [°C]", ylabel="Napi fogyasztás [Wh/nap]", ylim=(0, None))
    ax.legend(title="Környezet", loc="upper right")
    fig.tight_layout()
    return fig
