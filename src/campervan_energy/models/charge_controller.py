"""Háromszakaszos lítium töltési állapotgép (MPPT és DC-DC töltő közös logikája).

BULK (CC)        – max. áram, amíg a kapocsfeszültség el nem éri U_abs-t
ABSORPTION (CV)  – U = U_abs, az áram lecseng; vége: I < I_tail vagy t > t_abs_max
FLOAT            – U = U_float (MPPT); DC-DC lítium módban nincs float -> DONE (kikapcsol)
DONE / FLOAT     – ha U < U_rebulk -> újra BULK
"""

from __future__ import annotations

from enum import StrEnum

from campervan_energy.params import ChargerParams


class ChargeStage(StrEnum):
    OFF = "Ki"
    BULK = "Bulk"
    ABSORPTION = "Absorption"
    FLOAT = "Float"
    DONE = "Kész"


class ChargeController:
    def __init__(self, p: ChargerParams) -> None:
        self.p = p
        self.stage = ChargeStage.OFF
        self.t_abs = 0.0

    def enable(self, on: bool) -> None:
        """Bekapcsoláskor mindig Bulk-kal indul (mint a valós töltők)."""
        if on and self.stage == ChargeStage.OFF:
            self.stage, self.t_abs = ChargeStage.BULK, 0.0
        elif not on:
            self.stage, self.t_abs = ChargeStage.OFF, 0.0

    @property
    def active(self) -> bool:
        return self.stage not in (ChargeStage.OFF, ChargeStage.DONE)

    @property
    def u_set(self) -> float:
        """Az aktuális szakasz feszültség-alapjele."""
        if self.stage == ChargeStage.FLOAT and self.p.u_float is not None:
            return self.p.u_float
        return self.p.u_abs

    def update(self, u_bus: float, i_out: float, voltage_limited: bool, dt: float) -> None:
        """Szakaszváltás a szimulációs lépés után."""
        p = self.p
        if self.stage == ChargeStage.BULK and voltage_limited and u_bus >= p.u_abs - 1e-3:
            self.stage, self.t_abs = ChargeStage.ABSORPTION, 0.0
        elif self.stage == ChargeStage.ABSORPTION:
            self.t_abs += dt
            if (voltage_limited and i_out < p.i_tail) or self.t_abs >= p.t_abs_max_s:
                self.stage = ChargeStage.FLOAT if p.u_float is not None else ChargeStage.DONE
        elif self.stage in (ChargeStage.FLOAT, ChargeStage.DONE) and u_bus < p.u_rebulk:
            self.stage, self.t_abs = ChargeStage.BULK, 0.0
