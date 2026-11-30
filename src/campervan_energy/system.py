"""A teljes lakóbusz-energiarendszer: komponensek összekapcsolása és időlépéses szimuláció.

Egy lépés (Δt):
  1. bemenetek (napelem állapot, motor, kapcsoló, hűtő beállítások)
  2. hűtő termosztát + akkuvédelem   -> fogyasztói áram
  3. töltők elérhető árama (MPPT: P_mpp-ből, DC-DC: ha kapcsoló ÉS D+)
  4. gyűjtősín megoldása             -> U, I_akku, töltőáramok
  5. állapotok frissítése: SOC, hűtő hőmérséklet, töltési szakaszok, BMS
"""

from __future__ import annotations

from dataclasses import dataclass

from campervan_energy.bus import Source, solve_bus
from campervan_energy.models.battery import BMS, Battery
from campervan_energy.models.charge_controller import ChargeController, ChargeStage
from campervan_energy.models.fridge import Fridge
from campervan_energy.models.pv import PVModule
from campervan_energy.params import SystemParams


@dataclass
class Inputs:
    """Felhasználó / forgatókönyv által állított bemenetek."""

    pv_state: str = "napos"  # ki | sotet | felhos | napos
    engine_running: bool = False  # D+ jel
    dcdc_switch: bool = True  # kézi kapcsoló a generátor és a DC-DC között
    fridge_on: bool = True
    t_ambient: float = 25.0  # környezeti (és akku) hőmérséklet [°C]


class CamperSystem:
    def __init__(
        self,
        params: SystemParams | None = None,
        soc: float = 0.5,
        t_fridge: float = 25.0,
        t_ref: float = 4.0,
    ) -> None:
        self.params = params or SystemParams()
        p = self.params
        self.battery = Battery(p.battery, soc)
        self.bms = BMS(p.bms)
        self.pv = PVModule(p.pv)
        self.mppt = ChargeController(p.mppt)
        self.dcdc = ChargeController(p.dcdc)
        self.fridge = Fridge(p.fridge, t_inside=t_fridge, t_ref=t_ref)
        self.inputs = Inputs()
        self.t = 0.0
        self.u_bus = self.battery.ocv()
        self.last: dict[str, float | str | bool] = {}

    # --- kényelmi beállítók (UI / forgatókönyv) ---------------------------------
    def set_soc(self, soc_percent: float) -> None:
        self.battery.set_soc(soc_percent / 100.0)
        self.u_bus = self.battery.ocv()

    @property
    def dcdc_enabled(self) -> bool:
        return self.inputs.engine_running and self.inputs.dcdc_switch

    # --- szimulációs lépés -------------------------------------------------------
    def step(self, dt: float = 1.0) -> dict[str, float | str | bool]:
        inp, p = self.inputs, self.params
        t_amb = inp.t_ambient

        # 1) Napelem munkapont (MPP)
        pv_on = inp.pv_state not in ("ki", "sotet")
        op = self.pv.mpp_for_state(inp.pv_state) if pv_on else None
        p_mpp = op.p_mp if op else 0.0
        self.mppt.enable(p_mpp > 0.5)
        self.dcdc.enable(self.dcdc_enabled)

        # 2) Hűtő
        self.fridge.on = inp.fridge_on
        self.fridge.control(
            self.u_bus,
            powered=self.bms.can_discharge(t_amb) or self.mppt.active or self.dcdc.active,
        )
        p_fridge = self.fridge.power()
        i_load = p_fridge / max(self.u_bus, 1.0)

        # 3) Töltők mint feszültségkorlátos áramforrások
        u_prev = max(self.u_bus, 1.0)
        i_mppt_max = (
            min(p.mppt.i_max, p.mppt.efficiency * p_mpp / u_prev) if self.mppt.active else 0.0
        )
        i_dcdc_max = p.dcdc.i_max if self.dcdc.active else 0.0
        sources = [
            Source(i_mppt_max, self.mppt.u_set, priority=1),  # napenergia: elsőbbség
            Source(i_dcdc_max, self.dcdc.u_set, priority=0),
        ]

        # 4) Gyűjtősín
        sol = solve_bus(
            self.battery,
            sources,
            i_load,
            can_charge=self.bms.can_charge(t_amb),
            can_discharge=self.bms.can_discharge(t_amb),
        )
        self.u_bus = sol.u
        i_mppt, i_dcdc = sol.i_src

        # 5) Állapotfrissítés
        self.battery.step(sol.i_batt, dt)
        self.fridge.step(t_amb, dt)
        self.mppt.update(sol.u, i_mppt, sol.limited[0], dt)
        self.dcdc.update(sol.u, i_dcdc, sol.limited[1], dt)
        self.bms.update(sol.u, self.battery.ocv(), t_amb, self.battery.soc)
        if sol.i_load < i_load - 1e-9:  # a hűtő nem kapott áramot
            self.fridge.compressor = False
        self.t += dt

        p_pv = i_mppt * sol.u / p.mppt.efficiency if i_mppt > 0 else 0.0
        self.last = {
            "t": self.t,
            "soc": self.battery.soc * 100.0,
            "ah": self.battery.charge_ah,
            "u_batt": sol.u,
            "u_ocv": self.battery.ocv(),
            "i_batt": sol.i_batt,
            "p_batt": sol.u * sol.i_batt,
            "p_pv_mpp": p_mpp,
            "p_pv": p_pv,
            "i_mppt": i_mppt,
            "p_mppt": i_mppt * sol.u,
            "mppt_stage": self.mppt.stage.value,
            "i_dcdc": i_dcdc,
            "p_dcdc": i_dcdc * sol.u,
            "p_dcdc_in": i_dcdc * sol.u / p.dcdc.efficiency if i_dcdc > 0 else 0.0,
            "i_alt_dcdc": (
                i_dcdc * sol.u / p.dcdc.efficiency / p.alternator.u_out if i_dcdc > 0 else 0.0
            ),
            "dcdc_stage": self.dcdc.stage.value,
            "i_fridge": sol.i_load,
            "p_fridge": sol.i_load * sol.u,
            "t_fridge": self.fridge.t_inside,
            "t_ref": self.fridge.t_ref,
            "compressor": self.fridge.compressor,
            "fridge_cutoff": self.fridge.cut_off,
            "bms": self.bms.fault or "OK",
            "engine": inp.engine_running,
            "pv_state": inp.pv_state,
        }
        return self.last


STAGE_ORDER = [s.value for s in ChargeStage]
