"""Kompresszoros hűtőláda – elsőrendű termikus modell, hiszterézises (kétállású) szabályozás.

C_th * dT/dt = (T_kornyezet - T) / R_th - u * Q_hutes        u ∈ {0, 1}
u = 1, ha T > T_ref + Δ;   u = 0, ha T < T_ref - Δ
P_el = u * P_kompresszor + P_keszenlet
"""

from __future__ import annotations

from campervan_energy.params import FridgeParams


class Fridge:
    def __init__(
        self,
        p: FridgeParams | None = None,
        t_inside: float = 25.0,
        t_ref: float = 4.0,
        on: bool = True,
        protection: str = "L",
    ) -> None:
        self.p = p or FridgeParams()
        self.t_inside = t_inside
        self.t_ref = t_ref
        self.on = on
        self.protection = protection
        self.compressor = False
        self.cut_off = False  # akkuvédelem miatt lekapcsolva

    def set_t_ref(self, t: float) -> None:
        self.t_ref = min(max(t, self.p.t_ref_min), self.p.t_ref_max)

    def set_t_inside(self, t: float) -> None:
        """Teszteléshez: belső hőmérséklet azonnali beállítása."""
        self.t_inside = float(t)

    @property
    def tau_h(self) -> float:
        """Termikus időállandó órában."""
        return self.p.r_th_k_per_w * self.p.c_th_j_per_k / 3600.0

    def control(self, u_bus: float, powered: bool = True) -> None:
        """Termosztát + akkuvédelem: eldönti, jár-e a kompresszor."""
        u_off, u_on = self.p.protection[self.protection]
        if u_bus < u_off:
            self.cut_off = True
        elif self.cut_off and u_bus > u_on:
            self.cut_off = False

        if not (self.on and powered) or self.cut_off:
            self.compressor = False
            return
        h = self.p.hysteresis_k
        if self.t_inside > self.t_ref + h:
            self.compressor = True
        elif self.t_inside < self.t_ref - h:
            self.compressor = False

    def power(self) -> float:
        """Elektromos teljesítményfelvétel [W]."""
        if not self.on or self.cut_off:
            return 0.0
        return self.p.p_standby_w + (self.p.p_compressor_w if self.compressor else 0.0)

    def step(self, t_ambient: float, dt: float) -> None:
        p = self.p
        q_leak = (t_ambient - self.t_inside) / p.r_th_k_per_w
        q_cool = p.q_cool_w if self.compressor else 0.0
        self.t_inside += (q_leak - q_cool) * dt / p.c_th_j_per_k
