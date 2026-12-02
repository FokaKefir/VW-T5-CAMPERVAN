import numpy as np

from campervan_energy.ui import app as ui


def test_minmax_decimate_keeps_peaks_and_order():
    x = np.arange(100_000, dtype=float)
    y = np.zeros_like(x)
    y[12_345] = 55.0  # rövid csúcs (pl. kompresszor-impulzus)
    y[77_777] = -3.0
    xd, yd = ui.minmax_decimate(x, y, 2_000)
    assert len(xd) <= 2_000 + 100  # + a maradék pontok
    assert yd.max() == 55.0 and yd.min() == -3.0
    assert np.all(np.diff(xd) > 0)  # időrend megmarad
    assert xd[-1] == x[-1]  # a legfrissebb pont mindig látszik


def test_minmax_decimate_passthrough_when_small():
    x = np.arange(10.0)
    xd, yd = ui.minmax_decimate(x, x * 2, 2_000)
    assert xd is x and np.array_equal(yd, x * 2)


def _rec(k: int) -> dict:
    return {"t": float(k), "u_batt": 13.0, "stage": "Bulk" if k % 2 else "Float", "on": True}


def test_recorder_roundtrip_and_text_columns():
    r = ui.Recorder()
    for k in range(5):
        r.add(_rec(k))
    df = r.to_frame()
    assert list(df.columns) == ["t", "u_batt", "stage", "on"]
    assert list(df["stage"]) == ["Float", "Bulk", "Float", "Bulk", "Float"]
    assert np.array_equal(r.get("t"), np.arange(5.0))


def test_recorder_decimates_when_full(monkeypatch):
    monkeypatch.setattr(ui, "MAX_POINTS", 100)
    r = ui.Recorder()
    for k in range(250):
        r.add(_rec(k))
    t = r.get("t")
    assert r.n <= 100
    assert t[0] == 0.0 and t[-1] >= 240  # a teljes futás lefedve, a vége friss
    assert np.all(np.diff(t) > 0)
