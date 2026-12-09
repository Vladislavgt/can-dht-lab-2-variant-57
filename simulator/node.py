from bisect import bisect_right
from dataclasses import dataclass, field

Point = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Zone:
    left: float
    bottom: float
    right: float
    top: float

    @property
    def center(self) -> Point:
        return (self.left + self.right) / 2, (self.bottom + self.top) / 2

    def contains(self, point: Point) -> bool:
        x, y = point
        return self.left <= x < self.right and self.bottom <= y < self.top


@dataclass(slots=True)
class Route:
    neighbor: int
    zone: Zone
    delay_ms: int
    changes: list[int] = field(default_factory=list)

    def known_up(self, at_ms: int) -> bool:
        return not (bisect_right(self.changes, at_ms) % 2)

    def observe(self, at_ms: int, is_up: bool) -> None:
        if is_up != (len(self.changes) % 2 == 0):
            self.changes.append(at_ms)


@dataclass(slots=True)
class Node:
    id: int
    zone: Zone
    transitions: tuple[int, ...]
    routes: dict[int, Route] = field(default_factory=dict)
    data: dict[str, str] = field(default_factory=dict)
    backups: dict[str, tuple[int, str]] = field(default_factory=dict)

    def active(self, at_ms: int) -> bool:
        return not self.transitions or not (bisect_right(self.transitions, at_ms) % 2)

    def active_through(self, start: int, finish: int) -> bool:
        if not self.transitions:
            return True
        index = bisect_right(self.transitions, start)
        return not (index % 2) and (
            index == len(self.transitions) or self.transitions[index] > finish
        )

    def value(self, key: str, at_ms: int) -> str | None:
        if key in self.data:
            return self.data[key]
        backup = self.backups.get(key)
        if backup is not None:
            owner, value = backup
            if not self.routes[owner].known_up(at_ms):
                return value
        return None
