from simulator.network import torus_distance
from simulator.node import Node, Point


class CAN:
    name = "can"
    row_bytes = 36  # uint32 neighbor, four float64 bounds

    def __init__(self, point: Point):
        self.point = point

    def neighbors(self, node: Node, now: int):
        # Greedy when a closer zone is available. The engine tries the remaining
        # local choices (including non-improving steps) and can backtrack.
        candidates = [
            route for route in node.routes.values() if route.known_up(now)
        ]
        return iter(sorted(candidates, key=lambda route: (
            not route.zone.contains(self.point),
            torus_distance(route.zone.center, self.point),
            route.neighbor,
        )))

    def authoritative(self, node: Node) -> bool:
        return node.zone.contains(self.point)
