"""Task queue and decision rules of the mission manager (no ROS imports)."""
import itertools
import time
from dataclasses import dataclass, field
from enum import IntEnum


class Mode(IntEnum):
    IDLE = 0
    NAVIGATING = 1
    PAUSED = 2
    RETURNING = 3
    CHARGING = 4
    EMERGENCY_STOP = 5
    SAFE_STOP = 6
    ERROR = 7


class TaskState(IntEnum):
    QUEUED = 0
    ACTIVE = 1
    SUCCEEDED = 2
    FAILED = 3
    CANCELED = 4


@dataclass
class Task:
    task_id: str
    stops: list
    return_home: bool = False
    priority: int = 0
    source: str = "service"
    created: float = field(default_factory=time.time)
    stop_index: int = 0
    state: TaskState = TaskState.QUEUED
    distance: float = 0.0
    started: float = 0.0
    error_code: str = ""
    message: str = ""

    @property
    def current_stop(self):
        return self.stops[self.stop_index] if self.stop_index < len(self.stops) else None

    @property
    def done(self) -> bool:
        return self.stop_index >= len(self.stops)


class TaskQueue:
    """Priority queue, FIFO inside one priority level."""

    def __init__(self):
        self._items = []
        self._seq = itertools.count()

    def push(self, task: Task, front: bool = False) -> None:
        order = -1 if front else next(self._seq)
        self._items.append((-task.priority, order, task))
        self._items.sort(key=lambda e: (e[0], e[1]))

    def pop(self):
        return self._items.pop(0)[2] if self._items else None

    def peek(self):
        return self._items[0][2] if self._items else None

    def remove(self, task_id: str):
        for i, (_, _, t) in enumerate(self._items):
            if t.task_id == task_id:
                return self._items.pop(i)[2]
        return None

    def clear(self):
        out = [t for _, _, t in self._items]
        self._items.clear()
        return out

    def __len__(self):
        return len(self._items)

    def __iter__(self):
        return iter([t for _, _, t in self._items])


class TaskIdFactory:
    def __init__(self, prefix: str = "T"):
        self.prefix = prefix
        self._n = itertools.count(1)

    def __call__(self) -> str:
        return f"{self.prefix}-{next(self._n):04d}"


def validate_stops(stops, stations: dict, restricted=()):
    if not stops:
        return False, "task has no stops"
    unknown = [s for s in stops if s not in stations]
    if unknown:
        return False, "unknown station(s): " + ", ".join(unknown)
    return True, ""


def task_progress(stop_index: int, total: int, leg_fraction: float) -> float:
    if total <= 0:
        return 0.0
    leg_fraction = min(1.0, max(0.0, leg_fraction))
    return min(1.0, (stop_index + leg_fraction) / total)


def leg_fraction(initial: float, remaining: float) -> float:
    if initial <= 0.05:
        return 1.0 if remaining <= 0.05 else 0.0
    return min(1.0, max(0.0, 1.0 - remaining / initial))


@dataclass
class BatteryPolicy:
    low: float = 20.0          # percent: abort work and go charge
    critical: float = 8.0      # percent: reported as critical
    resume: float = 80.0       # percent: leave the charger again
    min_to_start: float = 30.0  # percent: needed to start a new task

    def needs_charge(self, percent: float, charging: bool) -> bool:
        return not charging and percent < self.low

    def can_start(self, percent: float) -> bool:
        return percent >= self.min_to_start

    def charged(self, percent: float) -> bool:
        return percent >= self.resume
