from aurora_core.logic.battery_model import BatteryModel, BatteryParams, open_circuit_voltage


def test_ocv_monotonic_and_in_pack_range():
    vals = [open_circuit_voltage(s / 20.0) for s in range(21)]
    assert all(b >= a for a, b in zip(vals, vals[1:]))
    assert 38.0 < vals[0] < 40.0 and 54.0 < vals[-1] < 55.0


def test_idle_drain_matches_energy_balance():
    m = BatteryModel(BatteryParams(energy_scale=1.0), soc=1.0)
    for _ in range(3600):
        m.step(1.0, m.power_demand(0, 0, 0), charging=False)
    # 46 W for one hour from a ~2 kWh pack is roughly 2.3 % of capacity
    assert 1.5 < 100.0 - m.percent < 3.5


def test_driving_costs_more_than_idling():
    a = BatteryModel(BatteryParams(), soc=0.8)
    b = BatteryModel(BatteryParams(), soc=0.8)
    for _ in range(600):
        a.step(0.1, a.power_demand(0.0, 0.0, 0.0), False)
        b.step(0.1, b.power_demand(0.7, 0.4, 0.2), False)
    assert b.soc < a.soc
    assert b.current > a.current > 0


def test_drain_multiplier_scales_consumption():
    a = BatteryModel(BatteryParams(drain_multiplier=1.0), soc=0.9)
    b = BatteryModel(BatteryParams(drain_multiplier=5.0), soc=0.9)
    for _ in range(100):
        a.step(1.0, 100.0, False)
        b.step(1.0, 100.0, False)
    # the deeper discharge also lowers the voltage, so the ratio is slightly above 5
    assert 4.95 < (0.9 - b.soc) / (0.9 - a.soc) < 5.3


def test_charging_tapers_and_saturates():
    m = BatteryModel(BatteryParams(energy_scale=100.0), soc=0.5)
    assert m.charge_current() == m.p.charge_current
    for _ in range(2000):
        m.step(1.0, 0.0, charging=True)
    assert m.soc == 1.0
    assert m.charge_current() == 0.0
    m.soc = 0.95
    assert 0 < m.charge_current() < m.p.charge_current


def test_voltage_sags_under_load():
    m = BatteryModel(BatteryParams(), soc=0.7)
    m.step(0.1, 0.0, False)
    v_idle = m.voltage
    m.step(0.1, 900.0, False)
    assert m.voltage < v_idle
