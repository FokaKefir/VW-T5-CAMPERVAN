# VW T5 Campervan – megújuló energiarendszer szimuláció

Egyetemi (mesteri) projekt: egy VW T5 lakóbusz off-grid energiarendszerének
(napelem, akkumulátor, töltők, fogyasztók) modellezése és szimulációja Pythonban.

> Állapot: a projekt váza kész, a modell tervezése folyamatban.

## Könyvtárszerkezet

```
.
├── src/campervan_energy/   # a szimulációs Python csomag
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
| pyyaml | konfigurációk |
| pytest, ruff | tesztelés, lint/formázás |
| jupyterlab, ipykernel | notebookok |

## Fejlesztés

```powershell
pytest          # tesztek
ruff check .    # lint
ruff format .   # formázás
```
