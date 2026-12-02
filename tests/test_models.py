import numpy as np
import pytest

from campervan_energy.bus import Source, solve_bus
from campervan_energy.models.battery import BMS, Battery
from campervan_energy.models.charge_controller import ChargeController, ChargeStage
from campervan_energy.models.fridge import Fridge
from campervan_energy.models.pv import PVModule
from campervan_energy.params import BMSParams, default_dcdc, default_mppt


@pytest.fixture(scope="module")
def pv():
    return PVModule()


# --- Akkumulátor ---------------------------------------------------------------
def test_ocv_matches_table():
    b = Battery()
    assert b.ocv(0.5) == pytest.approx(13.05)
    assert b.ocv(1.0) == pytest.approx(13.6)
    assert b.ocv(0.2) == pytest.approx(12.8)


def test_coulomb_counting_one_hour_discharge():
    b = Battery(soc=0.5)
    for _ in range(3600):
        b.step(-15.0, 1.0)  # 15 A egy órán át = 10 % a 150 Ah-ból
    assert b.soc == pytest.approx(0.4, abs=1e-3)


def test_charge_resistance_rises_near_full():
    b = Battery()
    assert b.resistance(10.0, 0.5) == pytest.approx(b.p.r0_ohm, rel=0.01)
    assert b.resistance(10.0, 1.0) > 10 * b.p.r0_ohm
    assert b.resistance(-10.0, 1.0) == b.p.r0_ohm


def test_bms_overcharge_and_low_temperature():
    bms = BMS(BMSParams())
    bms.update(u_terminal=14.5, u_ocv=13.6, temp_c=25.0, soc=1.0)
    assert not bms.charge_enabled
    bms.update(u_terminal=13.4, u_ocv=13.4, temp_c=25.0, soc=0.9)
    assert bms.charge_enabled
    assert not bms.can_charge(temp_c=-5.0)
    assert bms.can_discharge(temp_c=-5.0)


# --- Napelem -------------------------------------------------------------------
def test_pv_reproduces_datasheet_stc(pv):
    op = pv.mpp(1000.0, 25.0)
    assert op.p_mp == pytest.approx(200.0, rel=0.01)
    assert op.v_oc == pytest.approx(24.78, rel=0.01)
    assert op.i_sc == pytest.approx(10.0, rel=0.01)


def test_pv_states(pv):
    assert pv.mpp_for_state("sotet").p_mp == 0.0
    assert 90 < pv.mpp_for_state("felhos").p_mp < 110
    assert 150 <= pv.mpp_for_state("napos").p_mp <= 170


def test_perturb_and_observe_tracks_mpp(pv):
    from campervan_energy.models.mppt import perturb_and_observe

    g = np.full(400, 1000.0)
    df = perturb_and_observe(pv, g)
    assert df["hatasfok"].iloc[-50:].mean() > 0.98


# --- Töltési állapotgép ----------------------------------------------------------
def test_stage_transitions_dcdc_has_no_float():
    c = ChargeController(default_dcdc())
    c.enable(True)
    assert c.stage == ChargeStage.BULK
    c.update(14.2, 20.0, voltage_limited=True, dt=1.0)
    assert c.stage == ChargeStage.ABSORPTION
    c.update(14.2, 2.0, voltage_limited=True, dt=1.0)
    assert c.stage == ChargeStage.DONE
    c.update(13.1, 0.0, voltage_limited=False, dt=1.0)
    assert c.stage == ChargeStage.BULK


def test_mppt_goes_to_float():
    c = ChargeController(default_mppt())
    c.enable(True)
    c.update(14.2, 10.0, True, 1.0)
    c.update(14.2, 1.0, True, 1.0)
    assert c.stage == ChargeStage.FLOAT
    assert c.u_set == pytest.approx(13.5)


# --- Gyűjtősín -----------------------------------------------------------------
def test_bus_current_balance():
    b = Battery(soc=0.5)
    sol = solve_bus(b, [Source(10.0, 14.2), Source(20.0, 14.2)], i_load=4.0)
    assert sol.i_batt == pytest.approx(26.0)
    assert sol.u < 14.2


def test_bus_cv_limits_voltage_near_full():
    b = Battery(soc=0.995)
    sol = solve_bus(b, [Source(20.0, 14.2)], i_load=0.0)
    assert sol.u == pytest.approx(14.2, abs=1e-6)
    assert 0 < sol.i_src[0] < 20.0
    assert sol.limited[0]


def test_bus_float_supplies_load():
    b = Battery(soc=0.9)  # OCV 13.4 < float 13.5
    sol = solve_bus(b, [Source(20.0, 13.5)], i_load=5.0)
    assert sol.u == pytest.approx(13.5, abs=1e-6)
    assert sol.limited[0]
    assert 5.0 < sol.i_src[0] < 20.0  # a terhelést is ő viszi, a többi az akkuba megy


# --- Hűtő ----------------------------------------------------------------------
def test_fridge_hysteresis_and_slow_warmup():
    f = Fridge(t_inside=4.0, t_ref=4.0)
    f.control(13.0)
    assert not f.compressor  # sávon belül: nem kapcsol
    f.set_t_inside(5.5)
    f.control(13.0)
    assert f.compressor
    assert f.power() == pytest.approx(f.p.p_compressor_w + f.p.p_standby_w)
    # kikapcsolva 1 óra alatt csak keveset melegszik
    f.on = False
    f.control(13.0)
    for _ in range(3600):
        f.step(25.0, 1.0)
    assert 5.5 < f.t_inside < 8.0


def test_fridge_battery_protection():
    f = Fridge(protection="M")
    f.set_t_inside(20.0)
    f.control(11.0)
    assert f.cut_off and f.power() == 0.0
    f.control(12.0)
    assert f.cut_off  # hiszterézis
    f.control(12.7)
    assert not f.cut_off


def test_bus_solar_has_priority_over_dcdc():
    b = Battery(soc=0.98)  # 14,2 V-on kb. 13 A-t vesz fel az akku
    sol = solve_bus(b, [Source(10.0, 14.2, priority=1), Source(20.0, 14.2, priority=0)], 0.0)
    assert sol.u == pytest.approx(14.2, abs=1e-6)
    assert sol.i_src[0] == pytest.approx(10.0)  # a napelem teljes áramon
    assert 0.0 < sol.i_src[1] < 20.0  # a DC-DC-t fogja vissza
