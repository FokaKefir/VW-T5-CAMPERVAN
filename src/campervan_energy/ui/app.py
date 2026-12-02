"""Valós idejű, interaktív szimulátor-felület.

Indítás:  python -m campervan_energy.ui.app   (aktivált .venv-vel)
          (vagy telepítés után: campervan-ui)

Bal oldalon a vezérlők és az élő számértékek, jobb oldalon az idősor-görbék
(akkufeszültség, áramok, teljesítmények, SOC, hűtő hőmérséklet).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from campervan_energy.system import CamperSystem

TICK_MS = 50  # szimulációs ütem (a számkijelzők is ennyi időnként frissülnek)
PLOT_MS = 200  # a görbék ritkábban frissülnek: a rajzolás a drága rész
SPEEDS = [1, 10, 60, 300, 600, 1800, 3600]
WINDOWS_H = {"10 perc": 1 / 6, "1 óra": 1, "6 óra": 6, "24 óra": 24, "Teljes": None}
MAX_POINTS = 100_000  # tárolt minták; ha megtelik, ritkítunk (minden második marad)
MAX_PLOT_POINTS = 2_000  # görbénként ennyi pontot rajzolunk (~ képernyőszélesség kétszerese)

COL = {
    "akku": "#257de0",
    "napelem": "#f47230",
    "dcdc": "#00b894",
    "huto": "#6a4ce2",
    "ref": "#888888",
}


class Recorder:
    """A szimuláció összes kimenetének tárolása egyetlen előre lefoglalt numpy-tömbben.

    A szöveges oszlopok (töltési szakasz, BMS állapot, napelem állapot) kis egész kódként
    tárolódnak, így nincs soronkénti Python-objektum: a memória állandó, és nincsenek
    szemétgyűjtési megakadások. Ha a puffer megtelik, minden második mintát megtartjuk,
    és ezután csak minden második lépést rögzítjük (a teljes futás mindig áttekinthető marad).
    """

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.columns: list[str] = []
        self.col: dict[str, int] = {}
        self.text_cols: dict[str, list[str]] = {}  # oszlop -> kategóriák (kód = index)
        self.buf: np.ndarray | None = None
        self.n = 0
        self.every = 1
        self._count = 0

    def _init_columns(self, rec: dict) -> None:
        self.columns = list(rec)
        self.col = {k: i for i, k in enumerate(self.columns)}
        self.text_cols = {k: [] for k, v in rec.items() if isinstance(v, str)}
        self.buf = np.empty((MAX_POINTS, len(self.columns)))

    def _code(self, key: str, value: str) -> float:
        cats = self.text_cols[key]
        try:
            return float(cats.index(value))
        except ValueError:
            cats.append(value)
            return float(len(cats) - 1)

    def add(self, rec: dict) -> None:
        if self.buf is None:
            self._init_columns(rec)
        self._count += 1
        if self._count % self.every:
            return
        if self.n >= MAX_POINTS:
            half = MAX_POINTS // 2
            self.buf[:half] = self.buf[::2]
            self.n = half
            self.every *= 2
        self.buf[self.n] = [
            self._code(k, v) if k in self.text_cols else float(v) for k, v in rec.items()
        ]
        self.n += 1

    def get(self, key: str) -> np.ndarray:
        if self.buf is None:
            return np.empty(0)
        return self.buf[: self.n, self.col[key]]

    def to_frame(self) -> pd.DataFrame:
        """Export: a kódolt szöveges oszlopok visszaalakítva."""
        if self.buf is None:
            return pd.DataFrame()
        df = pd.DataFrame(self.buf[: self.n], columns=self.columns)
        for k, cats in self.text_cols.items():
            df[k] = np.asarray(cats, dtype=object)[df[k].to_numpy(dtype=int)]
        return df


def minmax_decimate(x: np.ndarray, y: np.ndarray, max_points: int):
    """Min/max ritkítás: vödrönként a minimum és a maximum marad meg (időrendben),
    így a rövid csúcsok (pl. kompresszor-impulzusok) a ritkítás után is látszanak."""
    n = len(x)
    if n <= max_points:
        return x, y
    buckets = max_points // 2
    size = n // buckets
    m = buckets * size
    yb = y[:m].reshape(buckets, size)
    base = np.arange(buckets) * size
    i_min = base + yb.argmin(axis=1)
    i_max = base + yb.argmax(axis=1)
    # a maradék és a legutolsó (legfrissebb) pont mindig benne van;
    # np.unique rendez és kiszűri a duplikátumot, ha egy vödörben min = max
    idx = np.unique(np.concatenate([i_min, i_max, np.arange(m, n), [n - 1]]))
    return x[idx], y[idx]


def big_label(text: str = "–", size: int = 20) -> QtWidgets.QLabel:
    lbl = QtWidgets.QLabel(text)
    f = lbl.font()
    f.setPointSize(size)
    f.setBold(True)
    lbl.setFont(f)
    return lbl


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("VW T5 lakóbusz – energiarendszer szimulátor")
        self.resize(1500, 900)
        self.system = CamperSystem(soc=0.5)
        self.rec = Recorder()
        self.running = False
        self._acc = 0.0
        self._last_plot = 0.0

        central = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(central)
        layout.addWidget(self._build_controls(), 0)
        layout.addWidget(self._build_plots(), 1)
        self.setCentralWidget(central)
        # ablakváltáskor szünetben is azonnal rajzoljon újra
        self.cmb_window.currentIndexChanged.connect(lambda *_: self._refresh_plots())

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(TICK_MS)
        self._apply_inputs()
        self._step_once()

    # --- vezérlők ------------------------------------------------------------------
    def _build_controls(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(panel)

        # Akku
        g = QtWidgets.QGroupBox("LiFePO4 akku – Humsienk 12 V 150 Ah")
        f = QtWidgets.QGridLayout(g)
        self.lbl_soc = big_label("–", 26)
        self.lbl_ah = big_label("–", 14)
        self.lbl_batt = QtWidgets.QLabel()
        self.lbl_bms = QtWidgets.QLabel()
        self.soc_bar = QtWidgets.QProgressBar()
        self.soc_bar.setRange(0, 1000)
        self.soc_bar.setTextVisible(False)
        self.spin_soc = QtWidgets.QDoubleSpinBox()
        self.spin_soc.setRange(0, 100)
        self.spin_soc.setDecimals(1)
        self.spin_soc.setSuffix(" %")
        self.spin_soc.setValue(50)
        btn_soc = QtWidgets.QPushButton("SOC beállítása")
        btn_soc.clicked.connect(lambda: self._set_soc(self.spin_soc.value()))
        self.spin_soc.editingFinished.connect(lambda: self._set_soc(self.spin_soc.value()))
        f.addWidget(self.lbl_soc, 0, 0)
        f.addWidget(self.lbl_ah, 0, 1)
        f.addWidget(self.soc_bar, 1, 0, 1, 2)
        f.addWidget(self.lbl_batt, 2, 0, 1, 2)
        f.addWidget(self.lbl_bms, 3, 0, 1, 2)
        f.addWidget(self.spin_soc, 4, 0)
        f.addWidget(btn_soc, 4, 1)
        v.addWidget(g)

        # Napelem + MPPT
        g = QtWidgets.QGroupBox("Napelem 200 W + Victron MPPT 75/15")
        f = QtWidgets.QGridLayout(g)
        self.pv_group = QtWidgets.QButtonGroup(self)
        for col, (key, text) in enumerate(
            [("ki", "Ki"), ("sotet", "Sötét"), ("felhos", "Felhős"), ("napos", "Napos")]
        ):
            rb = QtWidgets.QRadioButton(text)
            rb.setProperty("state", key)
            self.pv_group.addButton(rb)
            f.addWidget(rb, 0, col)
            if key == "napos":
                rb.setChecked(True)
        self.pv_group.buttonToggled.connect(lambda *_: self._apply_inputs())
        self.lbl_mppt = QtWidgets.QLabel()
        f.addWidget(self.lbl_mppt, 1, 0, 1, 4)
        v.addWidget(g)

        # DC-DC
        g = QtWidgets.QGroupBox("Generátor → VEVOR DC-DC 20 A")
        f = QtWidgets.QGridLayout(g)
        self.chk_switch = QtWidgets.QCheckBox("Kapcsoló BE")
        self.chk_switch.setChecked(True)
        self.btn_engine = QtWidgets.QPushButton("Motor jár (D+)")
        self.btn_engine.setCheckable(True)
        self.chk_switch.toggled.connect(lambda *_: self._apply_inputs())
        self.btn_engine.toggled.connect(lambda *_: self._apply_inputs())
        self.lbl_dcdc = QtWidgets.QLabel()
        f.addWidget(self.chk_switch, 0, 0)
        f.addWidget(self.btn_engine, 0, 1)
        f.addWidget(self.lbl_dcdc, 1, 0, 1, 2)
        v.addWidget(g)

        # Hűtő
        g = QtWidgets.QGroupBox("Kompresszoros hűtőláda – VEVOR 55 L")
        f = QtWidgets.QGridLayout(g)
        self.chk_fridge = QtWidgets.QCheckBox("Hűtő BE")
        self.chk_fridge.setChecked(True)
        self.chk_fridge.toggled.connect(lambda *_: self._apply_inputs())
        self.spin_tref = QtWidgets.QDoubleSpinBox()
        self.spin_tref.setRange(-20, 20)
        self.spin_tref.setSuffix(" °C")
        self.spin_tref.setValue(4)
        self.spin_tref.valueChanged.connect(lambda val: self.system.fridge.set_t_ref(val))
        self.spin_tin = QtWidgets.QDoubleSpinBox()
        self.spin_tin.setRange(-30, 60)
        self.spin_tin.setSuffix(" °C")
        self.spin_tin.setValue(25)
        btn_tin = QtWidgets.QPushButton("Belső hőm. beállítása")
        btn_tin.clicked.connect(lambda: self.system.fridge.set_t_inside(self.spin_tin.value()))
        self.cmb_prot = QtWidgets.QComboBox()
        self.cmb_prot.addItems(["L", "M", "H"])
        self.cmb_prot.currentTextChanged.connect(self._set_protection)
        self.lbl_fridge = big_label("–", 14)
        self.lbl_fridge2 = QtWidgets.QLabel()
        f.addWidget(self.chk_fridge, 0, 0)
        f.addWidget(QtWidgets.QLabel("Akkuvédelem:"), 0, 1)
        f.addWidget(self.cmb_prot, 0, 2)
        f.addWidget(QtWidgets.QLabel("Referencia:"), 1, 0)
        f.addWidget(self.spin_tref, 1, 1, 1, 2)
        f.addWidget(self.spin_tin, 2, 0)
        f.addWidget(btn_tin, 2, 1, 1, 2)
        f.addWidget(self.lbl_fridge, 3, 0, 1, 3)
        f.addWidget(self.lbl_fridge2, 4, 0, 1, 3)
        v.addWidget(g)

        # Környezet
        g = QtWidgets.QGroupBox("Környezet")
        f = QtWidgets.QHBoxLayout(g)
        self.spin_amb = QtWidgets.QDoubleSpinBox()
        self.spin_amb.setRange(-25, 50)
        self.spin_amb.setSuffix(" °C")
        self.spin_amb.setValue(25)
        self.spin_amb.valueChanged.connect(lambda *_: self._apply_inputs())
        f.addWidget(QtWidgets.QLabel("Hőmérséklet (akku is):"))
        f.addWidget(self.spin_amb)
        v.addWidget(g)

        # Szimuláció
        g = QtWidgets.QGroupBox("Szimuláció")
        f = QtWidgets.QGridLayout(g)
        self.btn_run = QtWidgets.QPushButton("▶ Start")
        self.btn_run.clicked.connect(self._toggle_run)
        btn_reset = QtWidgets.QPushButton("↺ Reset")
        btn_reset.clicked.connect(self._reset)
        self.cmb_speed = QtWidgets.QComboBox()
        self.cmb_speed.addItems([f"{s}×" for s in SPEEDS])
        self.cmb_speed.setCurrentIndex(3)
        self.cmb_window = QtWidgets.QComboBox()
        self.cmb_window.addItems(list(WINDOWS_H))
        self.cmb_window.setCurrentIndex(2)
        self.lbl_time = big_label("0:00:00", 14)
        btn_csv = QtWidgets.QPushButton("Export CSV")
        btn_csv.clicked.connect(self._export_csv)
        btn_png = QtWidgets.QPushButton("Export PNG")
        btn_png.clicked.connect(self._export_png)
        f.addWidget(self.btn_run, 0, 0)
        f.addWidget(btn_reset, 0, 1)
        f.addWidget(QtWidgets.QLabel("Gyorsítás:"), 1, 0)
        f.addWidget(self.cmb_speed, 1, 1)
        f.addWidget(QtWidgets.QLabel("Ablak:"), 2, 0)
        f.addWidget(self.cmb_window, 2, 1)
        f.addWidget(QtWidgets.QLabel("Szimulált idő:"), 3, 0)
        f.addWidget(self.lbl_time, 3, 1)
        f.addWidget(btn_csv, 4, 0)
        f.addWidget(btn_png, 4, 1)
        v.addWidget(g)
        v.addStretch(1)

        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(430)
        return scroll

    # --- görbék --------------------------------------------------------------------
    def _build_plots(self) -> QtWidgets.QWidget:
        # Élsimítás nélkül a vonalrajzolás jóval gyorsabb; élő görbéknél nem látszik a különbség.
        pg.setConfigOptions(antialias=False, background="w", foreground="#333333")
        self.glw = pg.GraphicsLayoutWidget()
        specs = [
            ("Akkufeszültség", "U [V]"),
            ("Áramok", "I [A]"),
            ("Teljesítmények", "P [W]"),
            ("Töltöttség", "SOC [%]"),
            ("Hűtő hőmérséklet", "T [°C]"),
        ]
        self.plots = []
        for row, (title, ylab) in enumerate(specs):
            p = self.glw.addPlot(row=row, col=0, title=title)
            p.setLabel("left", ylab)
            p.showGrid(x=True, y=True, alpha=0.25)
            # Rácsvonal csak a fő osztásokon: a sűrű, áttetsző finom rács volt
            # a kirajzolás legdrágább része (~22 ms / frissítés)
            for ax in ("left", "bottom"):
                p.getAxis(ax).setStyle(maxTickLevel=0)
            # A ritkítást és a látható ablakra vágást mi végezzük (_refresh_plots)
            p.addLegend(offset=(-10, 5), labelTextSize="8pt")
            if row > 0:
                p.setXLink(self.plots[0])
            self.plots.append(p)
        self.plots[-1].setLabel("bottom", "t [h]")
        self.plots[3].setYRange(0, 100)

        def pen(c, w=2, style=QtCore.Qt.SolidLine):
            return pg.mkPen(c, width=w, style=style)

        dash = QtCore.Qt.DashLine
        self.curves = {
            "u_batt": self.plots[0].plot(pen=pen(COL["akku"]), name="U akku"),
            "i_batt": self.plots[1].plot(pen=pen(COL["akku"]), name="I akku (+ töltés)"),
            "i_mppt": self.plots[1].plot(pen=pen(COL["napelem"]), name="I MPPT"),
            "i_dcdc": self.plots[1].plot(pen=pen(COL["dcdc"]), name="I DC-DC"),
            "i_fridge": self.plots[1].plot(pen=pen(COL["huto"], 1), name="I hűtő"),
            "p_pv_mpp": self.plots[2].plot(pen=pen(COL["ref"], 1, dash), name="P MPP elérhető"),
            "p_mppt": self.plots[2].plot(pen=pen(COL["napelem"]), name="P MPPT"),
            "p_dcdc": self.plots[2].plot(pen=pen(COL["dcdc"]), name="P DC-DC"),
            "p_fridge": self.plots[2].plot(pen=pen(COL["huto"], 1), name="P hűtő"),
            "soc": self.plots[3].plot(pen=pen(COL["akku"]), name="SOC"),
            "t_ref": self.plots[4].plot(pen=pen(COL["ref"], 1, dash), name="T ref"),
            "t_fridge": self.plots[4].plot(pen=pen(COL["huto"]), name="T belső"),
        }
        return self.glw

    # --- működés --------------------------------------------------------------------
    def _apply_inputs(self) -> None:
        inp = self.system.inputs
        btn = self.pv_group.checkedButton()
        inp.pv_state = btn.property("state") if btn else "ki"
        inp.engine_running = self.btn_engine.isChecked()
        inp.dcdc_switch = self.chk_switch.isChecked()
        inp.fridge_on = self.chk_fridge.isChecked()
        inp.t_ambient = self.spin_amb.value()
        self.btn_engine.setText("Motor JÁR (D+ aktív)" if inp.engine_running else "Motor áll")

    def _set_soc(self, value: float) -> None:
        self.system.set_soc(value)
        self._step_once()

    def _set_protection(self, level: str) -> None:
        self.system.fridge.protection = level

    def _toggle_run(self) -> None:
        self.running = not self.running
        self.btn_run.setText("⏸ Szünet" if self.running else "▶ Start")

    def _reset(self) -> None:
        self.system = CamperSystem(
            soc=self.spin_soc.value() / 100.0,
            t_fridge=self.spin_tin.value(),
            t_ref=self.spin_tref.value(),
        )
        self.system.fridge.protection = self.cmb_prot.currentText()
        self.rec.reset()
        self._apply_inputs()
        self._step_once()

    def _step_once(self) -> None:
        self.rec.add(self.system.step(1.0))
        self._refresh()

    def _tick(self) -> None:
        if not self.running:
            return
        speed = SPEEDS[self.cmb_speed.currentIndex()]
        self._acc += speed * TICK_MS / 1000.0
        n = int(self._acc)
        self._acc -= n
        for _ in range(n):
            self.rec.add(self.system.step(1.0))
        if n:
            # számkijelzők minden tickben, görbék csak PLOT_MS időnként
            now = time.monotonic()
            plots = now - self._last_plot >= PLOT_MS / 1000.0
            self._refresh(plots=plots)

    def _refresh(self, plots: bool = True) -> None:
        r = self.system.last
        if not r:
            return
        b = self.system.battery
        self.lbl_soc.setText(f"{r['soc']:.1f} %")
        self.lbl_ah.setText(f"{r['ah']:.1f} Ah\n{b.soc * b.capacity_wh:.0f} Wh")
        self.soc_bar.setValue(int(r["soc"] * 10))
        sign = (
            "töltés" if r["i_batt"] > 0.05 else ("kisütés" if r["i_batt"] < -0.05 else "nyugalom")
        )
        self.lbl_batt.setText(
            f"U = {r['u_batt']:.3f} V   (OCV {r['u_ocv']:.2f} V)\n"
            f"I = {r['i_batt']:+.2f} A   P = {r['p_batt']:+.1f} W   ({sign})"
        )
        bms = r["bms"]
        self.lbl_bms.setText(f"BMS: {bms}")
        self.lbl_bms.setStyleSheet("color: #b00020; font-weight: bold;" if bms != "OK" else "")
        self.lbl_mppt.setText(
            f"Szakasz: <b>{r['mppt_stage']}</b>   P<sub>MPP</sub> = {r['p_pv_mpp']:.0f} W<br>"
            f"P<sub>PV</sub> = {r['p_pv']:.1f} W   I<sub>ki</sub> = {r['i_mppt']:.2f} A"
        )
        self.lbl_dcdc.setText(
            f"Szakasz: <b>{r['dcdc_stage']}</b>   I<sub>ki</sub> = {r['i_dcdc']:.2f} A"
            f"   P = {r['p_dcdc']:.0f} W<br>Generátor terhelése: {r['i_alt_dcdc']:.1f} A"
        )
        comp = "JÁR" if r["compressor"] else "áll"
        cut = "  – AKKUVÉDELEM LEKAPCSOLT" if r["fridge_cutoff"] else ""
        self.lbl_fridge.setText(f"{r['t_fridge']:.1f} °C  (ref {r['t_ref']:.0f} °C)")
        self.lbl_fridge2.setText(f"Kompresszor: {comp}   P = {r['p_fridge']:.0f} W{cut}")
        t = int(r["t"])
        self.lbl_time.setText(f"{t // 3600}:{t // 60 % 60:02d}:{t % 60:02d}")

        if plots:
            self._refresh_plots()

    def _refresh_plots(self) -> None:
        """Csak a látható időablakot rajzoljuk, görbénként legfeljebb MAX_PLOT_POINTS ponttal,
        így a rajzolás ideje nem nő a futás hosszával."""
        self._last_plot = time.monotonic()
        th = self.rec.get("t") / 3600.0
        if not len(th):
            return
        win = WINDOWS_H[self.cmb_window.currentText()]
        t_end = th[-1]
        t0 = max(0.0, t_end - win) if win else 0.0
        i0 = max(int(np.searchsorted(th, t0)) - 1, 0)  # egy ponttal az ablak elé is
        x = th[i0:]
        for key, curve in self.curves.items():
            xd, yd = minmax_decimate(x, self.rec.get(key)[i0:], MAX_PLOT_POINTS)
            curve.setData(xd, yd, skipFiniteCheck=True)
        self.plots[0].setXRange(t0, max(t_end, t0 + (win or 1 / 60)), padding=0.01)

    def _export_csv(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "CSV mentése", "szimulacio.csv", "CSV (*.csv)"
        )
        if path:
            self.rec.to_frame().to_csv(path, index=False)

    def _export_png(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "PNG mentése", "szimulacio.png", "PNG (*.png)"
        )
        if path:
            self.glw.grab().save(path)


def main() -> None:
    app = QtWidgets.QApplication(sys.argv)
    app.setFont(QtGui.QFont("Segoe UI", 9))
    w = MainWindow()
    w.show()
    if "--screenshot" in sys.argv:  # dokumentációhoz: automatikus képernyőkép
        out = Path(sys.argv[sys.argv.index("--screenshot") + 1])
        w.cmb_speed.setCurrentIndex(len(SPEEDS) - 1)
        w.btn_engine.setChecked(True)
        w._toggle_run()

        def shot() -> None:
            out.parent.mkdir(parents=True, exist_ok=True)
            w.grab().save(str(out))
            app.quit()

        QtCore.QTimer.singleShot(6000, shot)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
