from dataclasses import dataclass
from hashlib import sha256
from random import Random

import networkx as nx

from simulator.node import Node, Point, Route, Zone


def key_point(key: str) -> Point:
    digest = sha256(key.encode("utf-8")).digest()
    # Use 53 bits per coordinate to guarantee a float strictly below 1.
    scale = 2 ** 53
    return tuple(
        (int.from_bytes(digest[offset:offset + 8], "big") >> 11) / scale
        for offset in (0, 8)
    )


def torus_distance(first: Point, second: Point) -> float:
    x = abs(first[0] - second[0])
    y = abs(first[1] - second[1])
    return min(x, 1 - x) + min(y, 1 - y)


def value_for(key: str) -> str:
    return sha256(("value/" + key).encode("utf-8")).hexdigest()


@dataclass(slots=True)
class Network:
    graph: nx.Graph
    nodes: list[Node]

    @classmethod
    def build(cls, config, transitions, seed):
        width, height = config["columns"], config["rows"]
        if min(width, height) < 3:
            raise ValueError("Both torus dimensions must be at least three")
        grid = nx.grid_2d_graph(width, height, periodic=True)
        graph = nx.relabel_nodes(grid, {(x, y): y * width + x for x, y in grid})
        if len(transitions) != len(graph) or not nx.is_connected(graph):
            raise ValueError("The transition schedule must match a connected graph")
        nodes = [
            Node(y * width + x, Zone(x / width, y / height,
                                     (x + 1) / width, (y + 1) / height),
                 tuple(transitions[y * width + x]))
            for y in range(height) for x in range(width)
        ]
        rng = Random(seed)
        for left, right in sorted((min(a, b), max(a, b)) for a, b in graph.edges):
            delay = rng.randint(config["channel_min_ms"], config["channel_max_ms"])
            nodes[left].routes[right] = Route(right, nodes[right].zone, delay)
            nodes[right].routes[left] = Route(left, nodes[left].zone, delay)
            graph.edges[left, right]["delay_ms"] = delay
        return cls(graph, nodes)

    def place(self, keys, width, height):
        """Bootstrap only. Lookup policies receive local routes and never call this method."""
        for key in keys:
            x, y = key_point(key)
            owner = self.nodes[int(y * height) * width + int(x * width)]
            value = value_for(key)
            owner.data[key] = value
            for neighbor in owner.routes:
                self.nodes[neighbor].backups[key] = (owner.id, value)

    def delivered(self, source: int, dest: int, start: int, finish: int) -> bool:
        return (self.nodes[source].active_through(start, finish)
                and self.nodes[dest].active_through(start, finish))
