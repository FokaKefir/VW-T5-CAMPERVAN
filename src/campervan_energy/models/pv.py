"""Napelem – egydiódás modell (De Soto), paraméterek az adatlapi pontokra illesztve.

I = I_ph - I_0 * [exp((U + I*R_s) / (n*N_s*U_T)) - 1] - (U + I*R_s) / R_sh
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pvlib

from campervan_energy.params import PVParams

EG_REF = 1.121  # Si tiltott sáv [eV]
DEG_DT = -0.0002677


@dataclass(frozen=True)
class OperatingPoint:
    g: float  # besugárzás [W/m²]
    t_cell: float  # cellahőmérséklet [°C]
    v_mp: float
    i_mp: float
    p_mp: float
    v_oc: float
    i_sc: float


class PVModule:
    def __init__(self, p: PVParams | None = None) -> None:
        self.p = p or PVParams()
        self.alpha_sc = self.p.alpha_sc_rel * self.p.i_sc
        beta_voc = self.p.beta_voc_rel * self.p.v_oc
        # a_ref, I_L_ref, I_o_ref, R_s, R_sh_ref
        self.ref = self._fit(beta_voc)
        self._mpp = lru_cache(maxsize=256)(self._mpp_uncached)

    def _fit(self, beta_voc: float) -> dict:
        """De Soto paraméterillesztés. Az alapértelmezett kezdőérték ezekre a panelekre nem
        konvergál, ezért több (n, R_s, R_sh) kezdőértéket próbálunk sorban."""
        last_err: Exception | None = None
        for n in (1.0, 1.1, 1.2, 1.3):
            for rs in (0.05, 0.1, 0.02, 0.2):
                for rsh in (200.0, 100.0, 500.0):
                    try:
                        fit = pvlib.ivtools.sdm.fit_desoto(
                            v_mp=self.p.v_mp,
                            i_mp=self.p.i_mp,
                            v_oc=self.p.v_oc,
                            i_sc=self.p.i_sc,
                            alpha_sc=self.alpha_sc,
                            beta_voc=beta_voc,
                            cells_in_series=self.p.cells_in_series,
                            EgRef=EG_REF,
                            dEgdT=DEG_DT,
                            init_guess={
                                "a_0": n * self.p.cells_in_series * 0.025693,
                                "Rs_0": rs,
                                "IL_0": self.p.i_sc,
                                "Io_0": 1e-9,
                                "Rsh_0": rsh,
                            },
                        )
                    except RuntimeError as err:
                        last_err = err
                        continue
                    ref = fit[0] if isinstance(fit, tuple) else fit
                    if ref["R_s"] > 0 and ref["R_sh_ref"] > 0:
                        return ref
        raise RuntimeError(f"A napelem paraméterillesztése nem konvergált: {last_err}")

    def _params(self, g: float, t_cell: float):
        r = self.ref
        return pvlib.pvsystem.calcparams_desoto(
            effective_irradiance=g,
            temp_cell=t_cell,
            alpha_sc=self.alpha_sc,
            a_ref=r["a_ref"],
            I_L_ref=r["I_L_ref"],
            I_o_ref=r["I_o_ref"],
            R_sh_ref=r["R_sh_ref"],
            R_s=r["R_s"],
            EgRef=EG_REF,
            dEgdT=DEG_DT,
        )

    def _mpp_uncached(self, g: float, t_cell: float) -> OperatingPoint:
        if g <= 0:
            return OperatingPoint(g, t_cell, 0.0, 0.0, 0.0, 0.0, 0.0)
        out = pvlib.pvsystem.singlediode(*self._params(g, t_cell))
        return OperatingPoint(
            g,
            t_cell,
            float(out["v_mp"]),
            float(out["i_mp"]),
            float(out["p_mp"]),
            float(out["v_oc"]),
            float(out["i_sc"]),
        )

    def mpp(self, g: float, t_cell: float = 25.0) -> OperatingPoint:
        """Maximális teljesítményű munkapont (cache-elve)."""
        return self._mpp(round(float(g), 3), round(float(t_cell), 3))

    def mpp_for_state(self, state: str) -> OperatingPoint:
        g, t = self.p.states[state]
        return self.mpp(g, t)

    def current(self, v: np.ndarray | float, g: float, t_cell: float = 25.0) -> np.ndarray:
        """Áram adott feszültségen (I–U görbe)."""
        if g <= 0:
            return np.zeros_like(np.asarray(v, dtype=float))
        i = pvlib.pvsystem.i_from_v(np.asarray(v, dtype=float), *self._params(g, t_cell))
        return np.clip(np.asarray(i, dtype=float), 0.0, None)

    def iv_curve(self, g: float, t_cell: float = 25.0, n: int = 200):
        """(U, I, P) tömbök 0..Voc között."""
        voc = self.mpp(g, t_cell).v_oc
        v = np.linspace(0.0, voc, n)
        i = self.current(v, g, t_cell)
        return v, i, v * i
