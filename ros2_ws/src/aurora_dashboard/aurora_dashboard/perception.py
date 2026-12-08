"""Separates lidar hits on known structure from new (dynamic) obstacles.

A scan point that lands on a free cell of the static map, away from any
mapped structure, belongs to something that is not on the map: a forklift,
a pallet cart, a closed door. Those points are clustered for the dashboard.
"""
import math


class ObstacleExtractor:
    def __init__(self, margin_cells: int = 4, cluster_size: float = 0.45, min_points: int = 2):
        self.margin = margin_cells
        self.cluster = cluster_size
        self.min_points = min_points
        self.static = None
        self.w = self.h = 0
        self.res = 0.05
        self.ox = self.oy = 0.0

    def set_map(self, width, height, resolution, ox, oy, data):
        self.w, self.h, self.res, self.ox, self.oy = width, height, resolution, ox, oy
        occ = [v > 50 or v < 0 for v in data]
        # dilate the occupied/unknown cells by `margin` (separable max filter)
        m = self.margin
        rows = [occ[r * width:(r + 1) * width] for r in range(height)]
        horiz = []
        for row in rows:
            out = [False] * width
            idx = [i for i, v in enumerate(row) if v]
            for i in idx:
                for j in range(max(0, i - m), min(width, i + m + 1)):
                    out[j] = True
            horiz.append(out)
        static = [[False] * width for _ in range(height)]
        for c in range(width):
            col = [horiz[r][c] for r in range(height)]
            for r, v in enumerate(col):
                if v:
                    for k in range(max(0, r - m), min(height, r + m + 1)):
                        static[k][c] = True
        self.static = static

    def is_static(self, x, y) -> bool:
        if self.static is None:
            return True
        c = int((x - self.ox) / self.res)
        r = int((y - self.oy) / self.res)
        if not (0 <= c < self.w and 0 <= r < self.h):
            return True
        return self.static[r][c]

    def extract(self, points):
        if self.static is None:
            return []
        buckets = {}
        for x, y in points:
            if self.is_static(x, y):
                continue
            key = (math.floor(x / self.cluster), math.floor(y / self.cluster))
            buckets.setdefault(key, []).append((x, y))
        # merge neighbouring buckets into clusters
        seen, clusters = set(), []
        for key in buckets:
            if key in seen:
                continue
            stack, members = [key], []
            seen.add(key)
            while stack:
                k = stack.pop()
                members += buckets[k]
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        n = (k[0] + dx, k[1] + dy)
                        if n in buckets and n not in seen:
                            seen.add(n)
                            stack.append(n)
            if len(members) < self.min_points:
                continue
            xs, ys = [p[0] for p in members], [p[1] for p in members]
            clusters.append({"x": round(sum(xs) / len(xs), 2), "y": round(sum(ys) / len(ys), 2),
                             "w": round(max(xs) - min(xs) + 0.1, 2), "h": round(max(ys) - min(ys) + 0.1, 2),
                             "n": len(members)})
        return clusters
