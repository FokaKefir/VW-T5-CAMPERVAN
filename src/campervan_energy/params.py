"""A rendszer összes paramétere egy helyen.

Az alapértékek az adatlapokból származnak; ahol nincs adat, ott jelölt feltételezés (FELT.).
Igény esetén YAML-fájlból felülírhatók: `load_params("sajat_parameterek.yaml")`.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass, replace
from pathlib import Path
from typing import Any

import yaml


@dataclass
class BatteryParams:
    """Humsienk 12 V 150 Ah Plus LiFePO4, 150 A BMS."""

    capacity_ah: float = 150.0
    nominal_voltage: float = 12.8
    r0_ohm: float = 0.010  # FELT. belső ellenállás
    # Töltés végi polarizáció (empirikus): R_ch = R0 * (1 + k * exp((SOC-1)/s))
    knee_k: float = 30.0
    knee_s: float = 0.01
    coulomb_eff: float = 0.99  # töltési coulomb-hatásfok
    self_discharge_per_month: float = 0.03
    # Nyugalmi feszültség (OCV) – SOC táblázat (LiFePO4, 12 V)
    soc_points: tuple[float, ...] = (
        0.0,
        0.10,
        0.20,
        0.30,
        0.40,
        0.50,
        0.60,
        0.70,
        0.80,
        0.90,
        0.95,
        1.00,
    )
    ocv_points: tuple[float, ...] = (
        10.0,
        12.0,
        12.8,
        12.9,
        13.0,
        13.05,
        13.1,
        13.2,
        13.3,
        13.4,
        13.5,
        13.6,
    )


@dataclass
class BMSParams:
    """BMS védelmi határok (adatlap)."""

    u_overcharge: float = 14.4  # felette töltés tiltva
    u_charge_reconnect: float = 13.6  # FELT. töltés újraengedélyezése (OCV) alatta
    u_overdischarge: float = 9.2  # alatta kisütés tiltva
    u_discharge_reconnect: float = 10.8
    t_charge_min: float = 0.0  # °C
    t_charge_max: float = 65.0
    t_discharge_min: float = -20.0
    t_discharge_max: float = 70.0
    i_max: float = 150.0  # A, túláramvédelem


@dataclass
class PVParams:
    """200 W monokristályos panel, 210M split cell (STC értékek)."""

    p_mp: float = 200.0
    v_mp: float = 21.06
    i_mp: float = 9.51
    v_oc: float = 24.78
    i_sc: float = 10.00
    cells_in_series: int = 36  # FELT. (Voc / ~0,69 V)
    alpha_sc_rel: float = 0.0005  # FELT. Isc hőfoktényező [1/K]
    beta_voc_rel: float = -0.0029  # FELT. Voc hőfoktényező [1/K]
    # Üzemállapotok: (besugárzás W/m², cellahőmérséklet °C)
    states: dict[str, tuple[float, float]] = field(
        default_factory=lambda: {
            "ki": (0.0, 25.0),
            "sotet": (0.0, 25.0),
            # felhős / árnyék: szórt fény, mérsékelten meleg cella -> ~100 W
            "felhos": (520.0, 35.0),
            # nyári dél, laposan a tetőn: ~900 W/m², a cella ~50 °C-os -> ~165 W (mért: 150-170 W)
            "napos": (900.0, 50.0),
        }
    )


@dataclass
class ChargerParams:
    """3 szakaszos (Bulk / Absorption / Float) töltő paraméterei."""

    name: str = "toltő"
    i_max: float = 15.0
    u_abs: float = 14.2  # abszorpciós (CV) feszültség
    u_float: float | None = 13.5  # None = nincs float (lítium mód: kikapcsol)
    u_rebulk: float = 13.2  # ez alatt újra Bulk
    i_tail: float = 3.0  # abszorpció vége, ha I < i_tail (0,02 C)
    t_abs_max_s: float = 2 * 3600.0  # abszorpció max. ideje
    efficiency: float = 0.98


def default_mppt() -> ChargerParams:
    """Victron BlueSolar MPPT 75/15, LiFePO4 előbeállítás."""
    return ChargerParams(name="MPPT", i_max=15.0, u_abs=14.2, u_float=13.5, efficiency=0.98)


def default_dcdc() -> ChargerParams:
    """VEVOR 12 V 20 A DC-DC, lítium mód (SW5=OFF, Type 2, 14,2 V): nincs float."""
    return ChargerParams(
        name="DC-DC", i_max=20.0, u_abs=14.2, u_float=None, efficiency=0.90
    )  # FELT. hatásfok


@dataclass
class AlternatorParams:
    """VW T5 1.9 TDI generátor (ideális forrásként, motor járása alatt)."""

    i_rated: float = 130.0
    u_out: float = 14.0


@dataclass
class FridgeParams:
    """VEVOR 55 L kompresszoros hűtőláda – elsőrendű termikus modell."""

    p_compressor_w: float = 55.0  # FELT. elektromos teljesítmény járó kompresszorral
    p_standby_w: float = 1.0  # FELT. vezérlő fogyasztása
    q_cool_w: float = 60.0  # FELT. hűtőteljesítmény (COP ≈ 1,1)
    r_th_k_per_w: float = 1.33  # FELT. hőellenállás (UA ≈ 0,75 W/K)
    c_th_j_per_k: float = 30_000.0  # FELT. hőkapacitás (doboz + ~5 kg tartalom)
    hysteresis_k: float = 1.0  # termosztát ± sáv
    t_ref_min: float = -20.0
    t_ref_max: float = 20.0
    # Akkuvédelem (lekapcsol, visszakapcsol) [V] – FELT. tipikus 12 V-os értékek
    protection: dict[str, tuple[float, float]] = field(
        default_factory=lambda: {
            "L": (10.1, 11.1),
            "M": (11.4, 12.6),
            "H": (11.8, 12.9),
        }
    )


@dataclass
class SystemParams:
    battery: BatteryParams = field(default_factory=BatteryParams)
    bms: BMSParams = field(default_factory=BMSParams)
    pv: PVParams = field(default_factory=PVParams)
    mppt: ChargerParams = field(default_factory=default_mppt)
    dcdc: ChargerParams = field(default_factory=default_dcdc)
    alternator: AlternatorParams = field(default_factory=AlternatorParams)
    fridge: FridgeParams = field(default_factory=FridgeParams)


def _merge(obj: Any, overrides: dict[str, Any]) -> Any:
    changes = {}
    names = {f.name for f in fields(obj)}
    for key, val in overrides.items():
        if key not in names:
            raise KeyError(f"Ismeretlen paraméter: {type(obj).__name__}.{key}")
        cur = getattr(obj, key)
        if is_dataclass(cur) and isinstance(val, dict):
            changes[key] = _merge(cur, val)
        elif isinstance(cur, tuple):
            changes[key] = tuple(val)
        elif isinstance(cur, dict) and isinstance(val, dict):
            changes[key] = {
                **cur,
                **{k: tuple(v) if isinstance(v, list) else v for k, v in val.items()},
            }
        else:
            changes[key] = val
    return replace(obj, **changes)


def load_params(path: str | Path | None = None) -> SystemParams:
    """Alapértékek, opcionálisan YAML-ből felülírva."""
    params = SystemParams()
    if path is None:
        return params
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return _merge(params, data)
