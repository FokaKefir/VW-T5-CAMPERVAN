# Kidolgozási terv – VW T5 lakóbusz 12 V-os energiarendszere

**Szerző:** Babos Dávid – Számítógépes irányítási rendszerek, II. év
**Tantárgy:** Megújuló energiarendszerek (vezető tanár: dr. Kelemen András)
**Munkacím:** *Lakóbusz napelemes és generátoros töltésű LiFePO4 energiatároló rendszerének modellezése és szabályozása*

> Cél: egyszerű, de mérnökileg korrekt modell, amelyből egy első lakóautó-építő is megérti,
> hogyan működik a rendszer, és mire kell figyelnie. Nem bonyolítjuk túl.

---

## 1. A vizsgált rendszer

```
 [Napelem 200 W] ──► [Victron MPPT 75/15] ──┐
                                            │
 [Generátor 130 A]  ─► [Indító akku] ─► [Kapcsoló] ─► [VEVOR DC-DC 20 A] ──┼──► 12 V gyűjtősín ◄──► [LiFePO4 150 Ah + BMS]
                         D+ jel ─────────────┘   (bekapcsolás csak motor jár)    │
                                                                                 └──► [Kompresszoros hűtő 55 L]
```

| Elem | Típus | Fontos adatok (forrás: adatlap / fotó) |
|---|---|---|
| Akkumulátor | Humsienk 12 V 150 Ah Plus, LiFePO4, 150 A BMS | 12,8 V névl., 1920 Wh; töltés 14,6±0,2 V; BMS túltöltés >14,4 V, mélykisülés <9,2 V (visszakapcs. >10,8 V); töltés tiltva <0 °C és >65 °C; kisütés tiltva >70 °C; cellakiegyenlítés >14,1 V; önkisülés ≤3 %/hó; 6000 ciklus @80 % DOD |
| Napelem | 200 W monokristályos, 210M split cell | Vmp 21,06 V, Imp 9,51 A, Voc 24,78 V, Isc 10,0 A; jó napsütésben 150–170 W |
| MPPT | Victron BlueSolar 75/15 | max. 15 A kimenet, η ≤ 98–99 %, Bulk/Absorption/Float, LiFePO4 előbeállítás |
| DC-DC töltő | VEVOR 12 V 20 A, 250 W | lítium mód: SW5=OFF, *nincs float*; Type 2 feszültség 14,0–14,6 V |
| Generátor | VW T5 1.9 TDI, 130 A | D+ jel = motor jár |
| Fogyasztó | VEVOR 55 L kompresszoros hűtőláda | −20…+20 °C, 12/24 V DC, 3 fokozatú akkuvédelem (L/M/H) |

Egyszerűsítések: ideális kábelek (nincs feszültségesés), megfelelő biztosítékok (nem modellezzük),
az indító akkut és a generátort a motor járása alatt ideális 14 V-os forrásként kezeljük.

### Kulcs-megállapítás a méretezéshez („mire figyelj”)
Az akku adatlapja 14,6 V töltőfeszültséget ír, de a BMS **14,4 V felett lekapcsol**.
Ezért mindkét töltőt **14,2 V** abszorpciós feszültségre állítjuk (14,1 V felett még működik a
cellakiegyenlítés, de biztonságos távolság marad a BMS-határtól):
- DC-DC: SW5 = OFF (lítium), Type 2 tartomány, 14,2 V (SW1 = ON, SW2 = OFF – kézikönyv táblázata alapján, a gyakorlatban ellenőrizendő)
- MPPT: LiFePO4 előbeállítás (abszorpció 14,2 V, float 13,5 V)

---

## 2. Matematikai modellek

Minden modell egy közös, rögzített lépésközű (Δt = 1 s) szimulátorban fut, explicit Euler integrálással.
A 12 V-os gyűjtősín feszültsége = akkumulátor kapocsfeszültsége; minden töltő áramforrásként
táplál, a fogyasztók áramot vesznek fel:

$$ I_{akku} = I_{MPPT} + I_{DCDC} - I_{hűtő} \qquad (\text{+ = töltés}) $$

### 2.1 LiFePO4 akkumulátor – belső ellenállásos (Rint) modell
- Töltöttség (coulomb-számlálás): $\dfrac{dSOC}{dt} = \dfrac{\eta \, I_{akku}}{3600 \, Q_n}$, $Q_n = 150$ Ah
- Kapocsfeszültség: $U_k = U_{OCV}(SOC) + R_0 \, I_{akku}$
- $U_{OCV}(SOC)$: táblázatos interpoláció a megadott LiFePO4 feszültség-táblázatból (0 % → 10,0 V … 90 % → 13,4 V, 100 % nyugalmi → 13,6 V), a 100 % közelében a töltési görbe „térdével” (→ 14,4–14,6 V), így a CV fázisban az áram természetesen lecseng.
- $R_0 \approx 10$ mΩ (feltételezés, irodalom alapján; dokumentáljuk).
- **BMS** logika: töltés tiltása $U_k > 14{,}4$ V vagy $T < 0$ °C esetén, kisütés tiltása $U_k < 9{,}2$ V esetén (visszakapcsolás 10,8 V felett), túláram 150 A.
- Megjelenítés: SOC % és Ah-ban/Wh-ban, kapocsfeszültség, áram, teljesítmény.
- Teszt: beviteli mező, amellyel a SOC 0–100 % közötti értékre azonnal átállítható.

### 2.2 Töltési szakaszok (közös állapotgép mindkét töltőre)
A lítium akku töltése 3 állapotú – ez a dolgozat egyik központi szabályozási része:

| Állapot | Szabályozott mennyiség | Átmenet |
|---|---|---|
| **Bulk (CC)** | állandó max. áram (MPPT: ami a panelből elérhető, max 15 A; DC-DC: 20 A) | $U_k \ge U_{abs}$ → Absorption |
| **Absorption (CV)** | $U_k = U_{abs} = 14{,}2$ V, az áram csökken | $I < I_{farok}$ (pl. 0,02 C = 3 A) vagy időkorlát → Float / Ki |
| **Float** | MPPT: $U_{float} = 13{,}5$ V; DC-DC lítium módban: **kikapcsol** | $U_k <$ újratöltési küszöb (~13,2 V) → Bulk |

CV fázisban az áram: $I = \min\!\left(I_{max}, \dfrac{U_{abs} - U_{OCV}}{R_0}\right)$ – egyszerű, jól ábrázolható.

### 2.3 Napelem – egydiódás modell
$$ I = I_{ph} - I_0\left[\exp\!\left(\frac{U + I R_s}{n N_s U_T}\right) - 1\right] - \frac{U + I R_s}{R_{sh}} $$
- Paraméterek illesztése az adatlapi Voc, Isc, Vmp, Imp értékekre (pvlib `fit_desoto` / `singlediode`).
- **3 + 1 üzemállapot** (a felhasználó választja):

| Állapot | Besugárzás G | Várható P_MPP |
|---|---|---|
| Kikapcsolva | – | 0 W |
| Sötét | 0 W/m² | 0 W |
| Felhős / árnyék | 520 W/m², cella 35 °C | ~100 W |
| Napos | 900 W/m², cella 50 °C | ~165 W (mért: 150–170 W) |

- Ábrák: I–U és P–U görbék a három állapotban, MPP pont jelölve.

### 2.4 MPPT (Victron 75/15)
- Két szint:
  1. **Algoritmus-demonstráció** (külön szimuláció): Perturb & Observe a P–U görbén, besugárzás-ugrásnál (napos → felhős) mutatja a munkapont követését. Ez illeszkedik a tantárgyi témákhoz („maximális teljesítményű munkapontot követő eljárások”).
  2. **Rendszerszimulációban**: ideális MPP-követés × η (98 %), plusz a 2.2 szerinti töltési állapotgép, amely CV/Float fázisban a munkapontot elviszi az MPP-ből (teljesítménykorlátozás).
- Kimenő áram: $I_{MPPT} = \dfrac{\eta \, P_{PV}}{U_k}$, korlátozva 15 A-re.

### 2.5 DC-DC töltő (VEVOR 20 A) + generátor
- Be/Ki állapot: **kapcsoló ÉS D+ jel** (motor jár). UI-n: „Motor jár” gomb + „Kapcsoló” gomb.
- Bemenet: indító akku/generátor, ideális 14 V. Kimenet: 2.2-es állapotgép, max 20 A, η ≈ 90 % (feltételezés).
- Méretezés: 20 A × 14,2 V ≈ 285 W kimenet → ~22 A bemenő áram, jóval a 130 A-es generátor alatt.
- Lítium módban nincs float: teli akkunál a töltő leáll.

### 2.6 Kompresszoros hűtő – elsőrendű termikus modell + kétállású (hiszterézises) szabályozás
$$ C_{th}\,\frac{dT_b}{dt} = \frac{T_{környezet} - T_b}{R_{th}} - u(t)\,\dot Q_{hűtés}, \qquad u \in \{0,1\} $$
- Termosztát: $u = 1$, ha $T_b > T_{ref} + \Delta$; $u = 0$, ha $T_b < T_{ref} - \Delta$ (Δ ≈ 1 °C).
- Elektromos teljesítmény: $P_{hűtő} = u \cdot P_{komp}$ (~45–60 W, **adatcímkéről ellenőrizendő**) + kis készenléti fogyasztás.
- $R_{th}C_{th}$ időállandó: több óra → kikapcsolt állapotban nagyon lassan melegszik (ahogy a valóságban).
- Akkuvédelem (L/M/H lekapcsolási feszültség) – szimuláció alapján: L (10,1 V) szinte teljesen lemeríti az akkut, H visszakapcsolása (12,9 V) csak ~30 % SOC-nál történik → LiFePO4-hez az **M** ajánlott.
- UI: Be/Ki, referencia −20…+20 °C, belső hőmérséklet azonnali beírása tesztként, környezeti hőmérséklet.

---

## 3. Szimulációk (a dolgozat eredményfejezetéhez)

| # | Szimuláció | Mit mutat | Ábrák |
|---|---|---|---|
| S1 | DC-DC töltés 20 % → 100 % (motor jár) | Bulk → Absorption → leállás | U, I, P, SOC – idő |
| S2 | Napelem jelleggörbék + P&O MPPT | munkapont követése besugárzás-ugrásnál | I–U, P–U, P(t), U(t) |
| S3 | Napelemes töltés egy napon (sötét → felhős → napos → sötét) | Bulk/Abs/Float napelemmel | U, I, P, SOC – idő |
| S4 | Hűtő lehűtése 25 °C-ról +4 / −18 °C-ra, majd ciklizálás; kikapcsolás utáni melegedés | termosztát működése, napi fogyasztás | T(t), P(t), napi Wh vs. T_ref |
| S5 | 48 órás valós forgatókönyv (éjszaka hűtő, reggel 1 óra vezetés, nappal nap/felhő) | teljes energiamérleg | SOC, áramok, energiamérleg oszlopdiagram |
| S6 | Méretezés / autonómia | hány napig bírja nap és vezetés nélkül | táblázat + SOC-görbe |

Gyors méretezési becslés (ellenőrizzük a szimulációval):
- Hasznos akkukapacitás ≈ 1920 Wh × 0,9 ≈ 1700 Wh
- Hűtő napi fogyasztás ≈ 300–500 Wh (beállítástól és hőmérséklettől függően)
- Napelem napi termelés nyáron ≈ 200 W × ~5 csúcsóra × 0,8 ≈ 800 Wh; felhős napon ennek töredéke
- DC-DC: 1 óra vezetés ≈ 280 Wh

---

## 4. Vizuális felület (UI)

**Javasolt technológia:** PySide6 + pyqtgraph asztali alkalmazás (folyamatos, valós idejű görbékhez gyors és stabil).
A szimulátor magja UI-független, így ugyanazt használja a UI, a szkriptek és a tesztek.

Elrendezés:
```
┌───────────────────────── Vezérlés ─────────────────────────┐  ┌──────── Élő görbék ────────┐
│ AKKU     SOC: 76,4 %  | 114,6 Ah | 13,28 V | +8,2 A        │  │ Akku U(t), I(t)            │
│          [ SOC beállítása: ___ % ] [Beállít]  Állapot: BMS OK│ │ SOC(t)                     │
│ NAPELEM  ( ) Ki ( ) Sötét ( ) Felhős (•) Napos  → 152 W    │  │ P_PV, P_DCDC, P_hűtő (t)   │
│ MPPT     Bulk / Absorption / Float   I=10,4 A              │  │ Hűtő T_belső, T_ref (t)    │
│ DC-DC    [Kapcsoló] [Motor jár (D+)]  → Bulk, 20 A         │  │                            │
│ HŰTŐ     [Be/Ki]  T_ref [___ °C]  T_belső [___ °C][Beállít]│  └────────────────────────────┘
│          T_környezet [25 °C]   Akkuvédelem: L/M/H          │
│ IDŐ      [Start] [Szünet] [Reset]  Gyorsítás: 1× 10× 60× 600× │
└─────────────────────────────────────────────────────────────┘
```
- Időgyorsítás nélkül egy teljes töltés órákig tartana, ezért kell a 60×/600× gyorsítás.
- Export: a futás adatai CSV-be, a görbék PNG-be (a dolgozat ábráihoz is).

---

## 5. Projektstruktúra

```
src/campervan_energy/
  params.py      az összes paraméter (akku, panel, töltők, hűtő) egy helyen
  models/        battery.py (+ BMS), pv.py, mppt.py (P&O), charge_controller.py, fridge.py
  bus.py         12 V-os gyűjtősín megoldása
  system.py      a teljes rendszer egy szimulációs lépése (step)
  scenarios.py   S1–S6 előre definiált forgatókönyvek
  plots.py       egységes stílusú matplotlib ábrák (PDF a LaTeX-hez)
  ui/app.py      PySide6 + pyqtgraph UI
scripts/         szimulációk futtatása → docs/latex/figures/ (PDF), results/ (PNG, JSON)
tests/           pytest: SOC-mérleg, állapotgép-átmenetek, BMS-határok, hűtő hiszterézis
docs/latex/      main.tex, chapters/*.tex, figures/, references.bib
```
Új függőségek: `scipy` (napelem-paraméterillesztés), `PySide6`, `pyqtgraph`.

---

## 6. Dokumentáció (LaTeX, 15–20 oldal)

Formai követelmények: Times New Roman 12 pt (`newtx`), 1-es sorköz, számozott képletek és
ábrák feliratokkal, IEEE hivatkozási stílus (`biblatex`, `style=ieee`), egységes jelölések.

| Fejezet | Tartalom | ~oldal |
|---|---|---|
| Címlap, tartalomjegyzék | | 2 |
| Összefoglaló | 200–250 szó + kulcsszavak | 0,5 |
| 1. Bevezető, szakirodalom | lakóbusz-energetika, LiFePO4, MPPT, DC-DC töltés | 1,5 |
| 2. Jelölések listája | | 1 |
| 3. A rendszer felépítése | tömbvázlat, elemek, adatok | 1,5 |
| 4. Matematikai modellek | akku + BMS, napelem, MPPT, DC-DC, hűtő | 4 |
| 5. Méretezési megfontolások | energiamérleg, töltőfeszültség-választás (14,2 V), biztosítékok, generátor-terhelés | 1,5 |
| 6. Szabályozási struktúrák | CC-CV-Float állapotgép, P&O MPPT, hiszterézises termosztát – tömbvázlatokkal | 2 |
| 7. Szimulációs eredmények és kiértékelés | S1–S6 | 4 |
| 8. Következtetések + „útmutató első építőknek” | gyakorlati tanácsok | 1 |
| Irodalomjegyzék | IEEE | 1 |
| Függelék | Python modell felépítése (a Simulink-modell helyett), UI képernyőképek | +2–3 |

Fordítás: a gépen nincs LaTeX → **MiKTeX** telepítése (vagy Overleaf).

---

## 7. Ütemezés (mérföldkövek, mindegyik külön commit)

1. **Modellek** + egységtesztek (akku/BMS, napelem, töltési állapotgép, DC-DC, hűtő)
2. **Rendszer-szimulátor** + S1–S6 forgatókönyvek + ábrák
3. **UI** (élő görbék, beviteli mezők, időgyorsítás)
4. **LaTeX dolgozat** váza, majd fejezetenként kitöltve az eredményekkel
5. Átnézés: jelölések egységessége, oldalszám, hivatkozások

---

## 8. Nyitott kérdések / ellenőrizendők

- [ ] Python a Simulink helyett – **a tanárral egyeztetni** (a követelmény Simulink-modellt ír a függelékbe).
- [ ] Tanév: a követelménylap 2026/2027-et ír, a megadott adat 2025/2026 – melyik kerüljön a címlapra?
- [ ] Generátor tényleges áramerőssége (90/120/140 A – a címkéről).
- [ ] Hűtő névleges teljesítménye (adatcímke), akkuvédelmi küszöbök a kézikönyvből.
- [ ] DC-DC DIP-kapcsoló állás pontosítása a kézikönyv alapján (14,2 V).
