from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from random import Random


SCENARIOS = ("stable", "churn", "mass")


@dataclass(frozen=True, slots=True)
class FailureEvent:
    at_ms: int
    node: int
    active: bool
    cause: str


@dataclass(slots=True)
class Schedule:
    transitions: list[list[int]]
    events: list[FailureEvent]
    episodes_ms: list[int]


def failure_count(size, fraction):
    return int((Decimal(size) * Decimal(str(fraction))).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    ))


def failure_schedule(config, scenario, seed):
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario}")
    size = config["columns"] * config["rows"]
    horizon = 1000 * config["duration_s"]
    down_count = failure_count(size, config["failure_fraction"])
    if not 0 <= down_count < size:
        raise ValueError("The failure fraction must leave active nodes")
    rng = Random(seed)
    schedule = Schedule([[] for _ in range(size)], [], [])

    def change(at_ms, node, active, cause):
        schedule.transitions[node].append(at_ms)
        schedule.events.append(FailureEvent(at_ms, node, active, cause))

    if scenario == "stable" or down_count == 0:
        return schedule

    if scenario == "mass":
        shock = config["mass_at_s"] * 1000
        start = config["mass_return_start_s"] * 1000
        spread = config["mass_return_spread_s"] * 1000
        if not 0 < shock < start or spread < 0:
            raise ValueError("Mass failure and rejoin times are inconsistent")
        if shock < horizon:
            schedule.episodes_ms.append(shock)
            for node in rng.sample(range(size), down_count):
                change(shock, node, False, "mass")
                rejoin = start + rng.randrange(spread + 1)
                if rejoin < horizon:
                    change(rejoin, node, True, "mass_return")
    else:
        inactive = rng.sample(range(size), down_count)
        initially_down = set(inactive)
        active = [node for node in range(size) if node not in initially_down]
        for node in inactive:
            change(0, node, False, "initial")

        def swap(at_ms, count, cause):
            old_down_slots = rng.sample(range(len(inactive)), count)
            old_up_slots = rng.sample(range(len(active)), count)
            for down, up in zip(old_down_slots, old_up_slots):
                change(at_ms, inactive[down], True, cause)
                change(at_ms, active[up], False, cause)
                inactive[down], active[up] = active[up], inactive[down]

        groups = sorted({t * 1000 for t in config["churn_groups_s"] if 0 < t * 1000 < horizon})
        group_size = min(config["churn_group_size"], len(active), len(inactive))
        schedule.episodes_ms.extend(groups if group_size else [])
        rate = len(active) / (1000 * config["churn_mean_up_s"])

        def next_swap(after):
            return after + max(1, round(rng.expovariate(rate)))

        upcoming = next_swap(0)
        for group in [*schedule.episodes_ms, horizon]:
            while upcoming < group:
                swap(upcoming, 1, "churn")
                upcoming = next_swap(upcoming)
            if group < horizon:
                swap(group, group_size, "churn_group")
                if upcoming == group:
                    upcoming = next_swap(upcoming)
    schedule.events.sort(key=lambda event: event.at_ms)
    return schedule
