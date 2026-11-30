"""Perturb & Observe (P&O) MPPT algoritmus – önálló demonstrációs szimuláció.

A konverter a panel munkaponti feszültségét (U_pv) állítja. Minden mintavételkor:
    ha P(k) > P(k-1): ugyanabba az irányba lép tovább
    különben:         irányt vált
    U_pv(k+1) = U_pv(k) + irány * ΔU
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from campervan_energy.models.pv import PVModule


def perturb_and_observe(
    pv: PVModule,
    irradiance: np.ndarray,
    t_cell: float = 25.0,
    dt: float = 0.05,
    dv: float = 0.2,
    v_start: float = 15.0,
) -> pd.DataFrame:
    """P&O futtatása egy besugárzás-idősorra. Visszaadja U, I, P és az elméleti P_mpp idősorát."""
    n = len(irradiance)
    v = v_start
    p_prev = 0.0
    direction = 1.0
    rows = np.zeros((n, 5))
    for k in range(n):
        g = float(irradiance[k])
        i = float(pv.current(v, g, t_cell))
        p = v * i
        if p < p_prev:
            direction = -direction
        p_prev = p
        rows[k] = (k * dt, v, i, p, pv.mpp(g, t_cell).p_mp)
        v = float(np.clip(v + direction * dv, 0.0, pv.p.v_oc * 1.1))
    df = pd.DataFrame(rows, columns=["t", "u_pv", "i_pv", "p_pv", "p_mpp"])
    df["g"] = irradiance
    df["hatasfok"] = np.where(df["p_mpp"] > 0, df["p_pv"] / df["p_mpp"], np.nan)
    return df
