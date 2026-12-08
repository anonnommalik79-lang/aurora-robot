import math

from aurora_core.logic.safety_logic import (EMERGENCY_STOP, OK, PROTECTIVE_STOP, SENSOR_FAULT, WARNING,
                                            SafetyConfig, SafetyGate, Watchdog, corridor_distance,
                                            outline_clearance)

CFG = SafetyConfig()


def test_free_space_passes_command():
    gate = SafetyGate(CFG)
    d = gate.evaluate([(5.0, 2.0)], 0.5, 0.3)
    assert d.level == OK and d.linear == 0.5 and d.angular == 0.3


def test_warning_field_scales_speed():
    gate = SafetyGate(CFG)
    d = gate.evaluate([(CFG.front + 0.7, 0.0)], 0.7, 0.0)
    assert d.level == WARNING
    assert 0.0 < d.linear < 0.7
    assert math.isclose(d.linear, d.speed_limit)


def test_protective_stop_blocks_forward_but_allows_reverse():
    gate = SafetyGate(CFG)
    pts = [(CFG.front + 0.15, 0.05)]
    assert gate.evaluate(pts, 0.4, 0.0).linear == 0.0
    assert gate.evaluate(pts, 0.4, 0.0).level == PROTECTIVE_STOP
    back = gate.evaluate(pts, -0.2, 0.0)
    assert back.linear == -0.2


def test_hysteresis_keeps_stop_until_release_distance():
    gate = SafetyGate(CFG)
    gate.evaluate([(CFG.front + 0.2, 0.0)], 0.3, 0.0)
    mid = gate.evaluate([(CFG.front + 0.33, 0.0)], 0.3, 0.0)
    assert mid.level == PROTECTIVE_STOP
    clear = gate.evaluate([(CFG.front + 0.6, 0.0)], 0.3, 0.0)
    assert clear.level == WARNING and clear.linear > 0


def test_points_outside_corridor_are_ignored():
    assert corridor_distance([(1.0, 1.5)], CFG, True) == math.inf
    assert math.isclose(corridor_distance([(1.0, 0.1)], CFG, True), 1.0 - CFG.front)
    assert math.isclose(corridor_distance([(-1.0, 0.1)], CFG, False), 1.0 - CFG.rear)


def test_outline_clearance_side_point():
    d, bearing = outline_clearance([(0.0, CFG.half_width + 0.5)], CFG)
    assert math.isclose(d, 0.5) and math.isclose(bearing, math.pi / 2)


def test_faults_and_estop_force_zero():
    gate = SafetyGate(CFG)
    f = gate.evaluate([], 0.5, 0.5, faults=["lidar"])
    assert f.level == SENSOR_FAULT and f.linear == 0 and f.angular == 0
    e = gate.evaluate([], 0.5, 0.5, estop=True)
    assert e.level == EMERGENCY_STOP and e.linear == 0 and e.angular == 0


def test_command_is_clamped_to_limits():
    d = SafetyGate(CFG).evaluate([], 5.0, -9.0)
    assert d.linear == CFG.max_linear and d.angular == -CFG.max_angular


def test_watchdog_detects_silence_after_grace():
    wd = Watchdog({"lidar": 0.5, "odom": 0.5})
    wd.feed("lidar", 10.0)
    wd.feed("odom", 10.0)
    assert wd.faults(10.3) == []
    wd.feed("odom", 10.6)
    assert wd.faults(10.7) == ["lidar"]
    assert wd.faults(10.7, grace_until=20.0) == []
