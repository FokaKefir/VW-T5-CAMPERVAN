# VW T5 Campervan – megújuló energiarendszer szimuláció

Egyetemi (mesteri) projekt: egy VW T5 lakóbusz 12 V-os, szigetüzemű energiarendszerének
(napelem, LiFePO4 akkumulátor, töltők, fogyasztó) modellezése és szimulációja Pythonban,
interaktív grafikus felülettel. Windows-on és Ubuntun is futtatható.

Részletes terv: [docs/TERV.md](docs/TERV.md) · Dolgozat: [docs/latex/main.pdf](docs/latex/main.pdf)

## A modellezett rendszer

| Elem | Típus |
|---|---|
| Akkumulátor | Humsienk 12 V 150 Ah Plus LiFePO4, 150 A BMS |
| Napelem | 200 W monokristályos (Vmp 21,06 V, Imp 9,51 A; jó napsütésben 150–170 W) |
| Napelemes töltésvezérlő | Victron BlueSolar MPPT 75/15 |
| Generátoros töltő | VEVOR 12 V 20 A DC-DC (kapcsoló + D+ jel), 130 A-es generátorról |
| Fogyasztó | VEVOR 55 L kompresszoros hűtőláda |

Modellek: Rint akkumodell OCV–SOC táblázattal és BMS-sel, egydiódás napelemmodell,
P&O MPPT, háromszakaszos (Bulk / Absorption / Float) töltési állapotgép,
elsőrendű termikus hűtőmodell hiszterézises termosztáttal.

---

## Telepítés

Szükséges: **Python 3.11 vagy újabb** (3.12 ajánlott) és **git**.

### Windows

1. Python és git telepítése (ha még nincs), PowerShellben:
   ```powershell
   winget install Python.Python.3.12
   winget install Git.Git
   ```
2. A projekt letöltése és a virtuális környezet létrehozása:
   ```powershell
   git clone <repo-url> VW-T5-CAMPERVAN
   cd VW-T5-CAMPERVAN
   py -3.12 -m venv .venv
   ```
3. A környezet aktiválása – a használt termináltól függően:
   ```powershell
   .venv\Scripts\Activate.ps1      # PowerShell
   .venv\Scripts\activate.bat      # Parancssor (cmd)
   source .venv/Scripts/activate   # Git Bash
   ```
   > Ha PowerShell a parancsfájl futtatását letiltja („running scripts is disabled”), egyszer futtasd:
   > `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
4. A csomag és a függőségek telepítése:
   ```powershell
   python -m pip install --upgrade pip
   pip install -e ".[dev]"
   ```

### Ubuntu

1. Rendszercsomagok (a `libxcb-cursor0` a grafikus felülethez kell):
   ```bash
   sudo apt update
   sudo apt install git python3-venv python3-pip libxcb-cursor0
   ```
2. **Python-verzió:** Ubuntu 24.04-en a gyári Python 3.12 megfelelő. Ubuntu 22.04-en a
   gyári Python 3.10 túl régi, ott előbb telepíts újabbat:
   ```bash
   sudo add-apt-repository ppa:deadsnakes/ppa
   sudo apt install python3.12 python3.12-venv
   ```
3. A projekt letöltése, a környezet létrehozása és aktiválása:
   ```bash
   git clone <repo-url> VW-T5-CAMPERVAN
   cd VW-T5-CAMPERVAN
   python3 -m venv .venv          # Ubuntu 22.04-en: python3.12 -m venv .venv
   source .venv/bin/activate
   ```
4. A csomag és a függőségek telepítése:
   ```bash
   python -m pip install --upgrade pip
   pip install -e ".[dev]"
   ```

> Jupyter notebookokhoz opcionálisan: `pip install -e ".[dev,notebook]"`

---

## Használat

Az alábbi parancsok **aktivált környezetben** (a sor elején `(.venv)` látszik) Windows-on
és Ubuntun is ugyanígy működnek, a projekt gyökérkönyvtárából.

```bash
# Interaktív felület (élő görbék, SOC / hőmérséklet beállítása, időgyorsítás)
campervan-ui
# vagy:  python -m campervan_energy.ui.app

# A dolgozat összes szimulációja és ábrája (docs/latex/figures, results/)
python scripts/run_simulations.py

# Automatikus tesztek
pytest
```

### A felület használata

1. **▶ Start** – elindítja a szimulációt.
2. **Gyorsítás** – 300× vagy 600× ajánlott, különben a folyamatok valós időben, lassan látszanak.
3. Kipróbálható:
   - **Motor jár (D+)** – a DC-DC töltő 20 A-rel tölt (ha a kapcsoló is BE van);
   - **Napelem** – Ki / Sötét / Felhős (~100 W) / Napos (~165 W);
   - **SOC beállítása** – például 95 % beírásával jól látszik a Bulk → Absorption → Float átmenet;
   - **Hűtő** – referencia −20…+20 °C, a belső hőmérséklet is átírható, akkuvédelmi fokozat L/M/H.
4. **Ablak** – mekkora időtartam látszódjon a görbéken. **Export CSV / PNG** – adatok és képek mentése.

---

## A dolgozat fordítása (LaTeX)

A forrás a [docs/latex](docs/latex) mappában van, a kész PDF: [docs/latex/main.pdf](docs/latex/main.pdf).

| Rendszer | LaTeX telepítése |
|---|---|
| Windows | `winget install MiKTeX.MiKTeX` (az első fordításkor a hiányzó csomagokat automatikusan letölti) |
| Ubuntu | `sudo apt install texlive-latex-extra texlive-fonts-extra texlive-lang-european texlive-science texlive-publishers texlive-pictures` |

Fordítás a `docs/latex` mappában:

```bash
pdflatex main
bibtex main
pdflatex main
pdflatex main
```

---

## Hibaelhárítás

| Jelenség | Megoldás |
|---|---|
| Ubuntu: `Could not load the Qt platform plugin "xcb"` | `sudo apt install libxcb-cursor0` |
| WSL-ben nem nyílik meg az ablak | Grafikus felülethez Windows 11 + WSLg kell; Windows 10 alatt futtasd inkább natívan Windows-on |
| `requires a different Python: 3.10` | Túl régi Python – lásd a Python-verzióról szóló lépést (Ubuntu 22.04) |
| PowerShell: „running scripts is disabled” | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| Linuxon az ábrák betűtípusa kicsit más | Nem hiba: Times New Roman hiányában hasonló talpas betűtípussal készülnek |

---

## Könyvtárszerkezet

```
.
├── src/campervan_energy/   # a szimulációs Python csomag
│   ├── models/             # akku+BMS, napelem, MPPT, töltési állapotgép, hűtő
│   ├── bus.py, system.py   # 12 V-os gyűjtősín, teljes rendszer időlépése
│   ├── params.py           # az összes paraméter egy helyen
│   ├── scenarios.py        # S1–S6 forgatókönyvek
│   ├── plots.py            # dolgozatábrák
│   └── ui/app.py           # interaktív felület
├── scripts/                # szimulációk futtatása
├── configs/                # rendszer- és forgatókönyv-konfigurációk (YAML)
├── data/                   # nyers / feldolgozott adatok (nincs verziókezelve)
├── notebooks/              # Jupyter elemzések, kísérletek
├── results/                # szimulációs kimenetek (nincs verziókezelve)
├── tests/                  # pytest tesztek
└── docs/                   # terv és a LaTeX dolgozat
```

## Fő függőségek

| Csomag | Mire |
|---|---|
| numpy, pandas | numerikus számítás, idősorok |
| pvlib, scipy | napelemmodell és paraméterillesztés |
| matplotlib | dolgozatábrák |
| PySide6, pyqtgraph | interaktív felület |
| pyyaml | konfigurációk |
| pytest, ruff | tesztelés, lint/formázás |

## Fejlesztés

```bash
pytest          # tesztek
ruff check .    # lint
ruff format .   # formázás
```
