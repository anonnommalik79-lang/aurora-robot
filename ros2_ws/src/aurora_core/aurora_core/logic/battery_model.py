"""Energy model of the AURORA-01 13S Li-ion pack.

Consumption is derived from the robot's measured motion, so the state of
charge depends on what the robot actually does in the simulation.
`energy_scale` compresses operating hours into demo minutes and is
documented in the configuration; it multiplies charge and discharge alike.
"""
from dataclasses import dataclass

# open-circuit voltage of one Li-ion cell versus state of charge
_OCV = [(0.0, 3.00), (0.05, 3.30), (0.10, 3.45), (0.20, 3.56), (0.40, 3.66),
        (0.60, 3.80), (0.80, 3.95), (0.90, 4.05), (1.00, 4.18)]


@dataclass
class BatteryParams:
    capacity_ah: float = 40.0
    cells_series: int = 13
    internal_resistance: float = 0.06     # ohm, whole pack
    base_power: float = 46.0              # W: computer, sensors, LEDs
    rolling_power: float = 78.0           # W per m/s at nominal payload
    accel_power: float = 55.0             # W per m/s^2
    turn_power: float = 22.0              # W per rad/s
    charge_current: float = 32.0          # A, constant-current phase
    taper_soc: float = 0.85               # constant-voltage phase starts here
    energy_scale: float = 1.0
    drain_multiplier: float = 1.0


def open_circuit_voltage(soc: float, cells: int = 13) -> float:
    soc = min(1.0, max(0.0, soc))
    for (s0, v0), (s1, v1) in zip(_OCV[:-1], _OCV[1:]):
        if soc <= s1:
            return cells * (v0 + (v1 - v0) * (soc - s0) / (s1 - s0))
    return cells * _OCV[-1][1]


class BatteryModel:
    def __init__(self, params: BatteryParams, soc: float = 1.0):
        self.p = params
        self.soc = min(1.0, max(0.0, soc))
        self.current = 0.0          # A, positive = discharging
        self.voltage = open_circuit_voltage(self.soc, params.cells_series)
        self.power = 0.0
        self.energy_used_wh = 0.0

    def power_demand(self, v: float, w: float, accel: float) -> float:
        p = self.p
        return p.base_power + p.rolling_power * abs(v) + p.accel_power * max(0.0, accel) * (abs(v) > 0.01) \
            + p.turn_power * abs(w)

    def charge_current(self) -> float:
        p = self.p
        if self.soc >= 1.0:
            return 0.0
        if self.soc <= p.taper_soc:
            return p.charge_current
        frac = (1.0 - self.soc) / (1.0 - p.taper_soc)
        return max(0.08 * p.charge_current, p.charge_current * frac)

    def step(self, dt: float, power_w: float, charging: bool) -> None:
        p = self.p
        ocv = open_circuit_voltage(self.soc, p.cells_series)
        if charging:
            i_chg = self.charge_current()
            self.current = -i_chg
            self.voltage = ocv + i_chg * p.internal_resistance
            self.power = -self.voltage * i_chg
            self.soc += i_chg * dt * p.energy_scale / (p.capacity_ah * 3600.0)
        else:
            # P = I * (OCV - I R)  ->  I = (OCV - sqrt(OCV^2 - 4 R P)) / (2 R)
            r = p.internal_resistance
            disc = max(0.0, ocv * ocv - 4.0 * r * power_w)
            i = (ocv - disc ** 0.5) / (2.0 * r) if r > 0 else power_w / ocv
            self.current = i
            self.voltage = ocv - i * r
            self.power = power_w
            used = i * dt * p.energy_scale * p.drain_multiplier
            self.soc -= used / (p.capacity_ah * 3600.0)
            self.energy_used_wh += power_w * dt * p.energy_scale * p.drain_multiplier / 3600.0
        self.soc = min(1.0, max(0.0, self.soc))

    @property
    def percent(self) -> float:
        return 100.0 * self.soc
