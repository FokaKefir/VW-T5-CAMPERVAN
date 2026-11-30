"""LiFePO4 akkumulátor – belső ellenállásos (Rint) modell és BMS.

Előjel: I > 0 töltés, I < 0 kisütés.

    dSOC/dt = eta * I / (3600 * Q_n)                                    (coulomb-számlálás)
    U_k     = U_OCV(SOC) + R(SOC, I) * I                                (kapocsfeszültség)
    R       = R0                                  ha I <= 0
    R       = R0 * (1 + k * exp((SOC - 1) / s))   ha I > 0  (töltés végi polarizáció)

A töltés végi tag miatt CV (állandó feszültségű) töltésnél az áram 100 % közelében
természetesen lecseng – ez adja az Absorption szakasz jellegzetes görbéjét.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from campervan_energy.params import BatteryParams, BMSParams

SECONDS_PER_MONTH = 30 * 24 * 3600.0


class Battery:
    def __init__(self, p: BatteryParams | None = None, soc: float = 0.8) -> None:
        self.p = p or BatteryParams()
        self._soc_pts = np.asarray(self.p.soc_points)
        self._ocv_pts = np.asarray(self.p.ocv_points)
        self.soc = float(np.clip(soc, 0.0, 1.0))

    # --- állapot -------------------------------------------------------------
    @property
    def capacity_wh(self) -> float:
        return self.p.capacity_ah * self.p.nominal_voltage

    @property
    def charge_ah(self) -> float:
        return self.soc * self.p.capacity_ah

    def set_soc(self, soc: float) -> None:
        """Teszteléshez: SOC azonnali beállítása (0..1)."""
        self.soc = float(np.clip(soc, 0.0, 1.0))

    # --- modell --------------------------------------------------------------
    def ocv(self, soc: float | None = None) -> float:
        """Nyugalmi (üresjárási) feszültség a táblázatból, lineáris interpolációval."""
        s = self.soc if soc is None else soc
        return float(np.interp(s, self._soc_pts, self._ocv_pts))

    def resistance(self, current: float, soc: float | None = None) -> float:
        s = self.soc if soc is None else soc
        if current <= 0:
            return self.p.r0_ohm
        return self.p.r0_ohm * (1.0 + self.p.knee_k * np.exp((s - 1.0) / self.p.knee_s))

    def terminal_voltage(self, current: float) -> float:
        return self.ocv() + self.resistance(current) * current

    def current_at_voltage(self, u: float) -> float:
        """Az az áram, amely mellett a kapocsfeszültség éppen u (CV szabályozáshoz)."""
        du = u - self.ocv()
        return du / self.resistance(1.0 if du > 0 else -1.0)

    def step(self, current: float, dt: float) -> None:
        """SOC frissítése explicit Euler lépéssel."""
        eta = self.p.coulomb_eff if current > 0 else 1.0
        leak = self.p.self_discharge_per_month * dt / SECONDS_PER_MONTH
        self.soc += eta * current * dt / (3600.0 * self.p.capacity_ah) - leak * self.soc
        self.soc = float(np.clip(self.soc, 0.0, 1.0))


@dataclass
class BMS:
    """Akkuvédelem: feszültség-, hőmérséklet- és áramhatárok, hiszterézissel."""

    p: BMSParams
    charge_enabled: bool = True
    discharge_enabled: bool = True
    fault: str = ""

    def update(self, u_terminal: float, u_ocv: float, temp_c: float, soc: float) -> None:
        p = self.p
        reasons = []
        # Töltés
        if u_terminal > p.u_overcharge:
            self.charge_enabled = False
            reasons.append("túltöltés")
        elif not self.charge_enabled and u_ocv < p.u_charge_reconnect:
            self.charge_enabled = True
        if not p.t_charge_min <= temp_c <= p.t_charge_max:
            reasons.append("töltés: hőmérséklet")
        # Kisütés
        if u_terminal < p.u_overdischarge or soc <= 0.0:
            self.discharge_enabled = False
            reasons.append("mélykisülés")
        elif not self.discharge_enabled and u_terminal > p.u_discharge_reconnect and soc > 0:
            self.discharge_enabled = True
        if not p.t_discharge_min <= temp_c <= p.t_discharge_max:
            reasons.append("kisütés: hőmérséklet")
        if not self.charge_enabled and "túltöltés" not in reasons:
            reasons.append("töltés tiltva")
        if not self.discharge_enabled and "mélykisülés" not in reasons:
            reasons.append("kisütés tiltva")
        self.fault = ", ".join(reasons)

    def can_charge(self, temp_c: float) -> bool:
        return self.charge_enabled and self.p.t_charge_min <= temp_c <= self.p.t_charge_max

    def can_discharge(self, temp_c: float) -> bool:
        return self.discharge_enabled and self.p.t_discharge_min <= temp_c <= self.p.t_discharge_max
