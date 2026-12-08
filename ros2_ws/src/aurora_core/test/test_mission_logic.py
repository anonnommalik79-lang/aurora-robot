from aurora_core.logic.mission_logic import (BatteryPolicy, Task, TaskIdFactory, TaskQueue, leg_fraction,
                                             task_progress, validate_stops)

STATIONS = {"HOME_DOCK": {}, "RACK_A": {}, "DISPATCH_1": {}}


def test_queue_orders_by_priority_then_fifo():
    q = TaskQueue()
    q.push(Task("a", ["RACK_A"], priority=0))
    q.push(Task("b", ["RACK_A"], priority=2))
    q.push(Task("c", ["RACK_A"], priority=0))
    q.push(Task("d", ["RACK_A"], priority=2))
    assert [q.pop().task_id for _ in range(4)] == ["b", "d", "a", "c"]
    assert q.pop() is None


def test_deferred_task_goes_to_front():
    q = TaskQueue()
    q.push(Task("a", ["RACK_A"]))
    q.push(Task("b", ["RACK_A"]), front=True)
    assert q.peek().task_id == "b"


def test_remove_and_clear():
    q = TaskQueue()
    for n in "xyz":
        q.push(Task(n, ["RACK_A"]))
    assert q.remove("y").task_id == "y"
    assert q.remove("nope") is None
    assert len(q.clear()) == 2 and len(q) == 0


def test_validate_stops():
    assert validate_stops(["RACK_A", "DISPATCH_1"], STATIONS)[0]
    ok, msg = validate_stops(["RACK_A", "MOON"], STATIONS)
    assert not ok and "MOON" in msg
    assert not validate_stops([], STATIONS)[0]


def test_progress_and_leg_fraction():
    assert task_progress(0, 2, 0.0) == 0.0
    assert task_progress(1, 2, 0.5) == 0.75
    assert task_progress(2, 2, 0.0) == 1.0
    assert leg_fraction(10.0, 2.5) == 0.75
    assert leg_fraction(0.0, 0.0) == 1.0


def test_task_stop_cursor():
    t = Task("t", ["RACK_A", "DISPATCH_1"])
    assert t.current_stop == "RACK_A" and not t.done
    t.stop_index = 2
    assert t.current_stop is None and t.done


def test_ids_are_unique_and_formatted():
    f = TaskIdFactory("T")
    assert [f(), f()] == ["T-0001", "T-0002"]


def test_battery_policy():
    p = BatteryPolicy(low=20, resume=80, min_to_start=30)
    assert p.needs_charge(19, charging=False)
    assert not p.needs_charge(19, charging=True)
    assert not p.can_start(25) and p.can_start(35)
    assert p.charged(80) and not p.charged(79)
