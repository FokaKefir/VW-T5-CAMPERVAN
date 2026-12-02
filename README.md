# VW T5 Campervan – megújuló energiarendszer szimuláció

Egyetemi (mesteri) projekt: egy VW T5 lakóbusz off-grid energiarendszerének
(napelem, akkumulátor, töltők, fogyasztók) modellezése és szimulációja Pythonban.

Részletes terv: [docs/TERV.md](docs/TERV.md)

## A modellezett rendszer

| Elem | Típus |
|---|---|
| Akkumulátor | Humsienk 12 V 150 Ah Plus LiFePO4, 150 A BMS |
| Napelem | 200 W monokristályos (Vmp 21,06 V, Imp 9,51 A; jó napsütésben 150–170 W) |
| Napelemes töltésvezérlő | Victron BlueSolar MPPT 75/15 |
| Generátoros töltő | VEVOR 12 V 20 A DC-DC (kapcsoló + D+ jel) |
| Fogyasztó | VEVOR 55 L kompresszoros hűtőláda |

Modellek: Rint akkumodell OCV–SOC táblázattal és BMS-sel, egydiódás napelemmodell,
P&O MPPT, háromszakaszos (Bulk / Absorption / Float) töltési állapotgép,
elsőrendű termikus hűtőmodell hiszterézises termosztáttal.

## Használat

```powershell
# Interaktív felület (élő görbék, SOC / hőmérséklet beállítása, időgyorsítás)
.venv\Scripts\python -m campervan_energy.ui.app

# A dolgozat összes szimulációja + ábrái (docs/latex/figures, results/)
.venv\Scripts\python scripts/run_simulations.py
```

## Könyvtárszerkezet

```
.
├── src/campervan_energy/   # a szimulációs Python csomag
│   ├── models/             # akku+BMS, napelem, MPPT, töltési állapotgép, hűtő
│   ├── bus.py, system.py   # 12 V-os gyűjtősín, teljes rendszer időlépése
│   ├── scenarios.py        # S1–S6 forgatókönyvek
│   ├── plots.py            # dolgozatábrák
│   └── ui/app.py           # interaktív felület
├── scripts/                # szimulációk futtatása
├── configs/                # rendszer- és forgatókönyv-konfigurációk (YAML)
├── data/
│   ├── raw/                # letöltött / mért nyers adatok (nincs verziókezelve)
│   └── processed/          # feldolgozott adatok (nincs verziókezelve)
├── notebooks/              # Jupyter elemzések, kísérletek
├── results/                # szimulációs kimenetek, ábrák (nincs verziókezelve)
├── tests/                  # pytest tesztek
└── docs/                   # dokumentáció, modellleírás
```

## Telepítés (Windows)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -e ".[dev,notebook]"
```

## Fő függőségek

| Csomag | Mire |
|---|---|
| numpy, pandas | numerikus számítás, idősorok |
| pvlib | napállás, sugárzási modellek, PVGIS adatletöltés |
| matplotlib | ábrák |
| scipy | napelem-paraméterek illesztése |
| PySide6, pyqtgraph | interaktív felület |
| pyyaml | konfigurációk |
| pytest, ruff | tesztelés, lint/formázás |
| jupyterlab, ipykernel | notebookok |

## Fejlesztés

```powershell
pytest          # tesztek
ruff check .    # lint
ruff format .   # formázás
```
