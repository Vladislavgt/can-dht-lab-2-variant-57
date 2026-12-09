from random import Random

from simulator.node import Node


class PingPong:
    name = "ping_pong"
    row_bytes = 4  # uint32 neighbor

    def __init__(self, rng: Random):
        self.rng = rng

    def neighbors(self, node: Node, now: int):
        routes = [route for route in node.routes.values() if route.known_up(now)]
        self.rng.shuffle(routes)
        return iter(routes)

    def authoritative(self, node: Node) -> bool:
        return False
