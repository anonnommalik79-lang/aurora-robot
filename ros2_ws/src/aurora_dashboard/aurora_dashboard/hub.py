"""Fan-out of JSON events to Server-Sent-Event clients (no ROS imports)."""
import json
import queue
import threading
import time


class EventHub:
    """Thread-safe broadcaster with per-topic throttling and a replay cache.

    `latest` keeps the last payload of every stream so a client that connects
    late immediately receives the current state, `history` keeps the last N
    events of streams that are logs (operator events)."""

    def __init__(self, history_streams=("event",), history_len=120, client_queue=400):
        self._clients = []
        self._lock = threading.Lock()
        self._latest = {}
        self._history = {s: [] for s in history_streams}
        self._history_len = history_len
        self._last_sent = {}
        self._client_queue = client_queue

    def add_client(self):
        q = queue.Queue(maxsize=self._client_queue)
        with self._lock:
            self._clients.append(q)
            for name, items in self._history.items():
                for item in items:
                    q.put_nowait(self._encode(name, item))
            for name, payload in self._latest.items():
                if name not in self._history:
                    q.put_nowait(self._encode(name, payload))
        return q

    def remove_client(self, q):
        with self._lock:
            if q in self._clients:
                self._clients.remove(q)

    @property
    def client_count(self):
        with self._lock:
            return len(self._clients)

    def publish(self, stream: str, payload, min_interval: float = 0.0):
        now = time.monotonic()
        if min_interval > 0.0 and now - self._last_sent.get(stream, 0.0) < min_interval:
            with self._lock:
                self._latest[stream] = payload
            return False
        self._last_sent[stream] = now
        data = self._encode(stream, payload)
        with self._lock:
            if stream in self._history:
                h = self._history[stream]
                h.append(payload)
                del h[:-self._history_len]
            else:
                self._latest[stream] = payload
            clients = list(self._clients)
        for q in clients:
            try:
                q.put_nowait(data)
            except queue.Full:          # slow client: drop the oldest frame
                try:
                    q.get_nowait()
                    q.put_nowait(data)
                except (queue.Empty, queue.Full):
                    pass
        return True

    def latest(self, stream):
        with self._lock:
            return self._latest.get(stream)

    @staticmethod
    def _encode(stream, payload) -> bytes:
        return f"event: {stream}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n".encode()
