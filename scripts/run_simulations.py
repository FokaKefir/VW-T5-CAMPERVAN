"""Az összes dolgozatbeli szimuláció futtatása és az ábrák elkészítése.

Futtatás:  python scripts/run_simulations.py   (aktivált .venv-vel)
Kimenet:   docs/latex/figures/*.pdf  (a dolgozathoz)
           results/figures/*.png      (gyors megtekintéshez)
           results/osszefoglalo.json  (számszerű eredmények a szöveghez)
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from campervan_energy import plots
from campervan_energy.models.fridge import Fridge
from campervan_energy.models.mppt import perturb_and_observe
from campervan_energy.models.pv import PVModule
from campervan_energy.params import SystemParams
from campervan_energy.scenarios import (
    S1_DCDC,
    S3_SOLAR_DAY,
    S4_FRIDGE,
    S5_TWO_DAYS,
    S6_AUTONOMY,
    energy_wh,
    run_scenario,
)

ROOT = Path(__file__).resolve().parents[1]
# A dolgozat csak a PDF-eket használja; PNG csak a gyors megtekintéshez kell
DIRS = [
    (ROOT / "docs" / "latex" / "figures", ("pdf",)),
    (ROOT / "results" / "figures", ("png",)),
]


def first_time(df: pd.DataFrame, col: str, value: str) -> float | None:
    hit = df.loc[df[col] == value, "t_h"]
    return float(hit.iloc[0]) if len(hit) else None


def fridge_sweep(params: SystemParams) -> pd.DataFrame:
    """Hűtő napi fogyasztása T_ref és környezeti hőmérséklet függvényében (állandósult állapot)."""
    rows = []
    dt = 5.0
    for t_amb in (20.0, 25.0, 30.0):
        for t_ref in (-18, -12, -6, 0, 4, 8):
            f = Fridge(params.fridge, t_inside=t_ref, t_ref=t_ref)
            e = 0.0
            for k in range(int(48 * 3600 / dt)):
                f.control(13.2)
                if k >= 24 * 3600 / dt:  # első nap: beállás
                    e += f.power() * dt / 3600.0
                f.step(t_amb, dt)
            rows.append({"t_ambient": t_amb, "t_ref": t_ref, "wh_per_day": e})
    return pd.DataFrame(rows)


def main() -> None:
    plots.use_style()
    params = SystemParams()
    out: dict[str, dict] = {}

    # S2 – napelem jelleggörbék és P&O MPPT
    pv = PVModule(params.pv)
    plots.save(plots.fig_pv_curves(pv), "pv_iu_pu", DIRS)
    g_sun = params.pv.states["napos"][0]
    g_cloud = params.pv.states["felhos"][0]
    g = np.concatenate([np.full(200, g_sun), np.full(200, g_cloud), np.full(200, g_sun)])
    po = perturb_and_observe(pv, g, t_cell=45.0, dt=0.05, dv=0.2, v_start=12.0)
    plots.save(plots.fig_mppt_po(po), "mppt_po", DIRS)
    out["S2"] = {
        "p_mpp_napos": pv.mpp_for_state("napos").p_mp,
        "p_mpp_felhos": pv.mpp_for_state("felhos").p_mp,
        "po_hatasfok_allandosult": float(po["hatasfok"].iloc[150:200].mean()),
        "pv_param": {k: float(v) for k, v in pv.ref.items() if np.isscalar(v)},
    }

    # S1 – DC-DC töltés
    s1 = run_scenario(S1_DCDC, params)
    plots.save(plots.fig_charge(s1, "dcdc"), "s1_dcdc", DIRS)
    out["S1"] = {
        "absorption_kezdete_h": first_time(s1, "dcdc_stage", "Absorption"),
        "kesz_h": first_time(s1, "dcdc_stage", "Kész"),
        "soc_vege": float(s1["soc"].iloc[-1]),
        "u_max": float(s1["u_batt"].max()),
        "energia_akkuba_wh": energy_wh(s1, "p_batt"),
        "generator_aram_a": float(s1["i_alt_dcdc"].max()),
    }

    # S3 – napelemes nap
    s3 = run_scenario(S3_SOLAR_DAY, params)
    plots.save(plots.fig_charge(s3, "mppt"), "s3_napelem", DIRS)
    out["S3"] = {
        "e_pv_elerheto_wh": energy_wh(s3, "p_pv_mpp"),
        "e_mppt_wh": energy_wh(s3, "p_mppt"),
        "soc_kezdet": float(s3["soc"].iloc[0]),
        "soc_vege": float(s3["soc"].iloc[-1]),
        "absorption_kezdete_h": first_time(s3, "mppt_stage", "Absorption"),
        "float_kezdete_h": first_time(s3, "mppt_stage", "Float"),
    }

    # S4 – hűtő
    s4 = run_scenario(S4_FRIDGE, params)
    plots.save(plots.fig_fridge(s4), "s4_huto", DIRS)
    cooled = s4.loc[s4["t_fridge"] <= 5.0, "t_h"]
    out["S4"] = {
        "lehutes_5C_ig_h": float(cooled.iloc[0]) if len(cooled) else None,
        "t_belso_vege": float(s4["t_fridge"].iloc[-1]),
        "e_huto_16h_wh": energy_wh(s4[s4["t_h"] < 16], "p_fridge"),
        "tau_h": params.fridge.r_th_k_per_w * params.fridge.c_th_j_per_k / 3600,
    }
    sweep = fridge_sweep(params)
    plots.save(plots.fig_fridge_sweep(sweep), "huto_napi_fogyasztas", DIRS)
    out["huto_sweep"] = sweep.to_dict(orient="records")

    # S5 – 48 óra
    s5 = run_scenario(S5_TWO_DAYS, params)
    plots.save(plots.fig_overview(s5), "s5_48h", DIRS)
    e5 = {
        "Napelem (elérhető)": energy_wh(s5, "p_pv_mpp"),
        "Napelem (betáplált)": energy_wh(s5, "p_mppt"),
        "DC-DC": energy_wh(s5, "p_dcdc"),
        "Hűtő": energy_wh(s5, "p_fridge"),
    }
    colors = {
        "Napelem (elérhető)": "#f9b48f",
        "Napelem (betáplált)": plots.C["napelem"],
        "DC-DC": plots.C["dcdc"],
        "Hűtő": plots.C["huto"],
    }
    plots.save(plots.fig_energy_bars(e5, colors), "s5_energia", DIRS)
    out["S5"] = {
        **{k + "_wh": v for k, v in e5.items()},
        "soc_kezdet": float(s5["soc"].iloc[0]),
        "soc_min": float(s5["soc"].min()),
        "soc_vege": float(s5["soc"].iloc[-1]),
    }

    # S6 – autonómia
    s6 = run_scenario(S6_AUTONOMY, params)
    plots.save(plots.fig_autonomy(s6), "s6_autonomia", DIRS)
    cut = s6.loc[s6["fridge_cutoff"] | (s6["soc"] <= 0.5), "t_h"]
    out["S6"] = {
        "lekapcsolas_nap": float(cut.iloc[0] / 24) if len(cut) else None,
        "atlag_huto_w": float(s6.loc[s6["p_fridge"] > 0, "p_fridge"].mean()),
        "soc_vege": float(s6["soc"].iloc[-1]),
    }

    (ROOT / "results").mkdir(exist_ok=True)
    path = ROOT / "results" / "osszefoglalo.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {k: v for k, v in out.items() if k != "huto_sweep"}, indent=2, ensure_ascii=False
        )
    )
    print(sweep.pivot(index="t_ref", columns="t_ambient", values="wh_per_day").round(0))


if __name__ == "__main__":
    main()
