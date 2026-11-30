"""12 V-os gyűjtősín megoldása egy időlépésben.

Minden töltő feszültségkorlátos áramforrás: max. I_max áramot ad, amíg a sínfeszültség
el nem éri a saját U_set alapjelét (CC), utána annyit, amennyi U_set tartásához kell (CV).
A fogyasztók áramot vesznek fel, a különbség az akkumulátoron folyik:

    I_akku = Σ I_töltő - I_fogyasztó,     U = U_OCV + R * I_akku

A megoldás pontos (nem iteratív közelítés): a legkisebb alapjelű, még aktív töltőtől
indulva megnézzük, hogy az képes-e a saját alapjelére szabályozni. Azonos alapjelnél
a kisebb prioritású töltő (DC-DC) áramát csökkentjük először, így a napenergia elsőbbséget kap.
"""

from __future__ import annotations

from dataclasses import dataclass

from campervan_energy.models.battery import Battery


@dataclass
class Source:
    i_max: float
    u_set: float
    priority: int = 0  # azonos alapjelnél a kisebb prioritású töltőt fogja vissza először


@dataclass
class BusSolution:
    u: float  # sínfeszültség = akku kapocsfeszültség [V]
    i_batt: float  # akkuáram (+ töltés) [A]
    i_src: list[float]  # töltők kimenő árama [A]
    limited: list[bool]  # adott töltő CV (feszültségkorlátos) üzemben van-e
    i_load: float  # ténylegesen ellátott fogyasztói áram [A]


def solve_bus(
    battery: Battery,
    sources: list[Source],
    i_load: float,
    can_charge: bool = True,
    can_discharge: bool = True,
) -> BusSolution:
    n = len(sources)
    i_src = [s.i_max if s.i_max > 0 else 0.0 for s in sources]
    limited = [False] * n
    active = [s.i_max > 0 for s in sources]

    def batt_voltage(i_b: float) -> float:
        return battery.terminal_voltage(i_b)

    fixed = [False] * n
    for _ in range(n + 1):
        i_b = sum(i_src[k] for k in range(n) if active[k]) - i_load
        u = batt_voltage(i_b)
        # a legkisebb alapjelű, még nem rögzített töltő, amelynek alapjelét túllépnénk
        over = [k for k in range(n) if active[k] and not fixed[k] and u > sources[k].u_set]
        if not over:
            break
        j = min(over, key=lambda k: (sources[k].u_set, sources[k].priority))
        fixed[j] = limited[j] = True
        i_b_needed = battery.current_at_voltage(sources[j].u_set)
        others = sum(i_src[k] for k in range(n) if active[k] and k != j)
        i_j = i_b_needed + i_load - others
        if i_j <= 0:
            i_src[j], active[j] = 0.0, False
        else:
            i_src[j] = min(i_j, sources[j].i_max)
    i_src = [i_src[k] if active[k] else 0.0 for k in range(n)]
    i_b = sum(i_src) - i_load

    # BMS korlátok: töltés / kisütés tiltva
    supplied_load = i_load
    if not can_charge and i_b > 0:
        # a töltők csak a fogyasztót táplálhatják
        scale = i_load / sum(i_src) if sum(i_src) > 0 else 0.0
        i_src = [i * scale for i in i_src]
        i_b = 0.0
    if not can_discharge and i_b < 0:
        # az akku le van választva: a fogyasztó csak a töltőkből kap
        supplied_load = sum(i_src)
        i_b = 0.0
    u = batt_voltage(i_b)
    return BusSolution(u=u, i_batt=i_b, i_src=i_src, limited=limited, i_load=supplied_load)
