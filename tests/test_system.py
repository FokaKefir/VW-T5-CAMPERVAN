import pytest

from campervan_energy.scenarios import S1_DCDC, Scenario, energy_wh, run_scenario
from campervan_energy.system import CamperSystem


def test_dcdc_charge_goes_through_all_stages():
    df = run_scenario(S1_DCDC)
    stages = list(dict.fromkeys(df["dcdc_stage"]))
    assert stages == ["Bulk", "Absorption", "Kész"]
    assert df["u_batt"].max() <= 14.2 + 1e-6  # a BMS 14,4 V-os határa alatt marad
    assert df["soc"].iloc[-1] > 99.0
    assert (df["bms"] == "OK").all()


def test_dcdc_off_without_engine_or_switch():
    s = CamperSystem(soc=0.5)
    s.inputs.pv_state = "ki"
    s.inputs.engine_running = True
    s.inputs.dcdc_switch = False
    assert s.step()["i_dcdc"] == 0.0
    s.inputs.dcdc_switch = True
    s.inputs.engine_running = False
    assert s.step()["i_dcdc"] == 0.0


def test_energy_balance():
    sc = Scenario(
        "t",
        "t",
        6.0,
        events=[(0.0, {"pv_state": "napos", "fridge_on": True})],
        soc0=40.0,
        record_every=1,
    )
    df = run_scenario(sc)
    e_in = energy_wh(df, "p_mppt") + energy_wh(df, "p_dcdc")
    e_out = energy_wh(df, "p_fridge")
    e_batt = energy_wh(df, "p_batt")
    assert e_in - e_out == pytest.approx(e_batt, rel=1e-6)


def test_bms_blocks_charging_below_zero_celsius():
    s = CamperSystem(soc=0.5)
    s.inputs.engine_running = True
    s.inputs.t_ambient = -5.0
    s.inputs.fridge_on = False
    r = s.step()
    assert r["i_batt"] == 0.0


def test_wrong_charge_voltage_trips_bms():
    """14,6 V-os töltőfeszültség (adatlap szerinti) -> a BMS 14,4 V-nál leold."""
    from dataclasses import replace

    from campervan_energy.params import SystemParams

    p = SystemParams()
    p = replace(p, dcdc=replace(p.dcdc, u_abs=14.6))
    s = CamperSystem(p, soc=0.97)
    s.inputs.pv_state = "ki"
    s.inputs.engine_running = True
    s.inputs.fridge_on = False
    tripped = False
    for _ in range(3 * 3600):
        r = s.step(1.0)
        if "túltöltés" in r["bms"]:
            tripped = True
            break
    assert tripped
