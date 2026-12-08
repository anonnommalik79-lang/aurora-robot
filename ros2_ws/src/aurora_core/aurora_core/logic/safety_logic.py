"""Velocity gate of the safety monitor (pure logic, unit tested).

The robot outline is a rectangle in base_link. Obstacles are points in
base_link. A corridor as wide as the robot is projected in the direction of
travel; its free length decides between OK, WARNING (speed scaled down) and
PROTECTIVE_STOP. Sensor faults and the latched emergency stop force zero.
"""
import math
from dataclasses import dataclass, field

OK, WARNING, PROTECTIVE_STOP, SENSOR_FAULT, EMERGENCY_STOP = range(5)
LEVEL_NAMES = ["OK", "WARNING", "PROTECTIVE_STOP", "SENSOR_FAULT", "EMERGENCY_STOP"]


@dataclass
class SafetyConfig:
    front: float = 0.39            # base_link -> front bumper
    rear: float = 0.39             # base_link -> rear bumper
    half_width: float = 0.29
    corridor_margin: float = 0.06
    stop_distance: float = 0.28
    release_distance: float = 0.40
    slow_distance: float = 1.2
    min_scale: float = 0.25
    max_linear: float = 0.7
    max_angular: float = 1.2
    rotate_clearance: float = 0.08


@dataclass
class Decision:
    level: int = OK
    reason: str = ""
    speed_limit: float = 0.0
    min_distance: float = math.inf
    bearing: float = 0.0
    linear: float = 0.0
    angular: float = 0.0
    extra: dict = field(default_factory=dict)

    @property
    def level_name(self) -> str:
        return LEVEL_NAMES[self.level]


def corridor_distance(points, cfg: SafetyConfig, forward: bool) -> float:
    """Free distance from the bumper along the direction of travel."""
    half = cfg.half_width + cfg.corridor_margin
    best = math.inf
    for x, y in points:
        if abs(y) > half:
            continue
        d = (x - cfg.front) if forward else (-x - cfg.rear)
        if d >= -0.05:
            best = min(best, max(0.0, d))
    return best


def outline_clearance(points, cfg: SafetyConfig):
    """Smallest distance from the robot rectangle to any point and its bearing."""
    best, bearing = math.inf, 0.0
    for x, y in points:
        dx = max(0.0, x - cfg.front, -cfg.rear - x)
        dy = max(0.0, abs(y) - cfg.half_width)
        d = math.hypot(dx, dy)
        if d < best:
            best, bearing = d, math.atan2(y, x)
    return best, bearing


class SafetyGate:
    def __init__(self, cfg: SafetyConfig):
        self.cfg = cfg
        self._stopped_fwd = False
        self._stopped_rev = False

    def evaluate(self, points, cmd_v: float, cmd_w: float, faults=(), estop=False) -> Decision:
        cfg = self.cfg
        dec = Decision(speed_limit=cfg.max_linear)
        dec.min_distance, dec.bearing = outline_clearance(points, cfg)
        if estop:
            dec.level, dec.reason, dec.speed_limit = EMERGENCY_STOP, "emergency stop latched", 0.0
            return dec
        if faults:
            dec.level, dec.speed_limit = SENSOR_FAULT, 0.0
            dec.reason = "sensor fault: " + ", ".join(faults)
            return dec

        v = max(-cfg.max_linear, min(cfg.max_linear, cmd_v))
        w = max(-cfg.max_angular, min(cfg.max_angular, cmd_w))
        fwd = corridor_distance(points, cfg, True)
        rev = corridor_distance(points, cfg, False)

        # hysteresis on the protective field
        if fwd < cfg.stop_distance:
            self._stopped_fwd = True
        elif fwd > cfg.release_distance:
            self._stopped_fwd = False
        if rev < cfg.stop_distance:
            self._stopped_rev = True
        elif rev > cfg.release_distance:
            self._stopped_rev = False

        moving_fwd, moving_rev = v > 0.01, v < -0.01
        d = fwd if moving_fwd else rev if moving_rev else math.inf
        blocked = (moving_fwd and self._stopped_fwd) or (moving_rev and self._stopped_rev)
        if blocked:
            dec.level = PROTECTIVE_STOP
            dec.reason = f"obstacle {d:.2f} m {'ahead' if moving_fwd else 'behind'}"
            dec.speed_limit = 0.0
            v = 0.0
        elif d < cfg.slow_distance:
            span = cfg.slow_distance - cfg.stop_distance
            scale = cfg.min_scale + (1.0 - cfg.min_scale) * max(0.0, d - cfg.stop_distance) / span
            dec.level = WARNING
            dec.reason = f"obstacle {d:.2f} m, speed limited"
            dec.speed_limit = cfg.max_linear * scale
            v = math.copysign(min(abs(v), dec.speed_limit), v)
        if dec.min_distance < cfg.rotate_clearance and abs(w) > 0.0:
            w = 0.0
            if dec.level < PROTECTIVE_STOP:
                dec.level, dec.reason = PROTECTIVE_STOP, f"obstacle {dec.min_distance:.2f} m from the body"
        dec.linear, dec.angular = v, w
        return dec


class Watchdog:
    """Tracks the age of each sensor stream against its timeout."""

    def __init__(self, timeouts: dict):
        self.timeouts = dict(timeouts)
        self.last = {k: None for k in timeouts}

    def feed(self, name: str, now: float) -> None:
        self.last[name] = now

    def age(self, name: str, now: float) -> float:
        t = self.last.get(name)
        return math.inf if t is None else max(0.0, now - t)

    def faults(self, now: float, grace_until: float = 0.0):
        if now < grace_until:
            return []
        return [k for k, limit in self.timeouts.items() if self.age(k, now) > limit]
