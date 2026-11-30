"""Eseményvezérelt forgatókönyvek (S1–S6) a dolgozat szimulációihoz.

Egy esemény: (idő [h], {beállítás: érték}). Beállítások:
    pv_state, engine_running, dcdc_switch, fridge_on, t_ambient  -> Inputs mezők
    soc (%), t_ref (°C), t_fridge (°C), protection ("L"/"M"/"H")  -> közvetlen állapot
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from campervan_energy.params import SystemParams
from campervan_energy.system import CamperSystem

Event = tuple[float, dict[str, Any]]


def apply(system: CamperSystem, settings: dict[str, Any]) -> None:
    for key, val in settings.items():
        if hasattr(system.inputs, key):
            setattr(system.inputs, key, val)
        elif key == "soc":
            system.set_soc(val)
        elif key == "t_ref":
            system.fridge.set_t_ref(val)
        elif key == "t_fridge":
            system.fridge.set_t_inside(val)
        elif key == "protection":
            system.fridge.protection = val
        else:
            raise KeyError(f"Ismeretlen beállítás: {key}")


@dataclass
class Scenario:
    name: str
    title: str
    duration_h: float
    events: list[Event] = field(default_factory=list)
    soc0: float = 50.0  # %
    t_fridge0: float = 25.0
    t_ref: float = 4.0
    dt: float = 1.0
    record_every: int = 10


def run_scenario(sc: Scenario, params: SystemParams | None = None) -> pd.DataFrame:
    system = CamperSystem(params, soc=sc.soc0 / 100.0, t_fridge=sc.t_fridge0, t_ref=sc.t_ref)
    events = sorted(sc.events, key=lambda e: e[0])
    n_steps = int(round(sc.duration_h * 3600 / sc.dt))
    rows = []
    ei = 0
    for k in range(n_steps):
        t_h = k * sc.dt / 3600.0
        while ei < len(events) and events[ei][0] <= t_h + 1e-9:
            apply(system, events[ei][1])
            ei += 1
        rec = system.step(sc.dt)
        if k % sc.record_every == 0 or k == n_steps - 1:
            rows.append(rec)
    df = pd.DataFrame(rows)
    df["t_h"] = df["t"] / 3600.0
    df.attrs["scenario"] = sc.name
    df.attrs["title"] = sc.title
    df.attrs["dt"] = sc.dt * sc.record_every
    return df


def energy_wh(df: pd.DataFrame, col: str) -> float:
    """Teljesítmény-oszlop integrálja Wh-ban (téglalap-szabály)."""
    return float(df[col].sum() * df.attrs.get("dt", 1.0) / 3600.0)


# --- A dolgozat forgatókönyvei --------------------------------------------------

S1_DCDC = Scenario(
    "s1_dcdc",
    "S1 – Töltés generátorról DC-DC töltővel (20 % → teli)",
    8.0,
    events=[(0.0, {"pv_state": "ki", "engine_running": True, "fridge_on": False})],
    soc0=20.0,
)

S3_SOLAR_DAY = Scenario(
    "s3_napelem",
    "S3 – Napelemes töltés egy nap alatt (hűtő kikapcsolva)",
    24.0,
    events=[
        (0.0, {"pv_state": "sotet", "fridge_on": False}),
        (6.0, {"pv_state": "felhos"}),
        (9.0, {"pv_state": "napos"}),
        (15.0, {"pv_state": "felhos"}),
        (18.0, {"pv_state": "sotet"}),
    ],
    soc0=60.0,
)

S4_FRIDGE = Scenario(
    "s4_huto",
    "S4 – Hűtő: lehűtés, termosztát, kikapcsolás utáni melegedés",
    24.0,
    events=[
        (0.0, {"pv_state": "ki", "fridge_on": True, "t_ref": 4.0}),
        (16.0, {"fridge_on": False}),
    ],
    soc0=90.0,
    t_fridge0=25.0,
)

S5_TWO_DAYS = Scenario(
    "s5_48h",
    "S5 – 48 órás valós használat (hűtő +4 °C, napi 1 óra vezetés)",
    48.0,
    events=[
        (0.0, {"pv_state": "sotet", "fridge_on": True, "t_ambient": 22.0}),
        (6.0, {"pv_state": "felhos"}),
        (9.0, {"pv_state": "napos", "engine_running": True, "t_ambient": 28.0}),
        (10.0, {"engine_running": False}),
        (16.0, {"pv_state": "felhos"}),
        (19.5, {"pv_state": "sotet", "t_ambient": 20.0}),
        # 2. nap: felhős, nincs vezetés
        (30.0, {"pv_state": "felhos", "t_ambient": 22.0}),
        (43.5, {"pv_state": "sotet", "t_ambient": 18.0}),
    ],
    soc0=70.0,
    t_fridge0=6.0,
)

S6_AUTONOMY = Scenario(
    "s6_autonomia",
    "S6 – Autonómia: csak hűtő (−18 °C), se nap, se vezetés",
    24.0 * 7,
    events=[(0.0, {"pv_state": "sotet", "fridge_on": True, "t_ambient": 25.0, "protection": "L"})],
    soc0=100.0,
    t_fridge0=-18.0,
    t_ref=-18.0,
    dt=5.0,
    record_every=12,
)

ALL = [S1_DCDC, S3_SOLAR_DAY, S4_FRIDGE, S5_TWO_DAYS, S6_AUTONOMY]
