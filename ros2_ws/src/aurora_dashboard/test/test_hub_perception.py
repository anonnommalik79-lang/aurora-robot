import json

from aurora_dashboard.hub import EventHub
from aurora_dashboard.perception import ObstacleExtractor


def _decode(raw: bytes):
    head, data = raw.decode().strip().split("\n")
    return head.split(": ")[1], json.loads(data.split(": ", 1)[1])


def test_hub_replays_latest_state_and_history():
    hub = EventHub(history_streams=("event",))
    hub.publish("status", {"v": 1})
    hub.publish("status", {"v": 2})
    hub.publish("event", {"code": "A"})
    hub.publish("event", {"code": "B"})
    q = hub.add_client()
    got = [_decode(q.get_nowait()) for _ in range(q.qsize())]
    assert ("event", {"code": "A"}) in got and ("event", {"code": "B"}) in got
    assert ("status", {"v": 2}) in got and ("status", {"v": 1}) not in got


def test_hub_throttles_but_keeps_latest():
    hub = EventHub()
    q = hub.add_client()
    assert hub.publish("scan", {"n": 1}, min_interval=10.0)
    assert not hub.publish("scan", {"n": 2}, min_interval=10.0)
    assert q.qsize() == 1
    assert hub.latest("scan") == {"n": 2}


def test_obstacles_only_on_free_space():
    w, h = 40, 40
    data = [0] * (w * h)
    for r in range(h):            # a wall along column 0
        data[r * w] = 100
    ex = ObstacleExtractor(margin_cells=2, cluster_size=0.3, min_points=2)
    ex.set_map(w, h, 0.1, 0.0, 0.0, data)
    wall_hits = [(0.02, 1.0), (0.05, 1.2)]
    cart = [(2.0, 2.0), (2.1, 2.05), (2.2, 2.1)]
    obs = ex.extract(wall_hits + cart)
    assert len(obs) == 1
    assert abs(obs[0]["x"] - 2.1) < 0.05 and obs[0]["n"] == 3
