from dataclasses import dataclass
import json

import pandas as pd

from algorithms.can import CAN
from algorithms.ping_pong import PingPong
from simulator.metrics import descriptive


ALGORITHMS = (CAN.name, PingPong.name)
ROUTE_BYTES = {CAN.name: CAN.row_bytes, PingPong.name: PingPong.row_bytes}
LOOKUP_METRICS = ("hops", "latency_ms", "messages")


@dataclass(slots=True)
class Datasets:
    lookups: pd.DataFrame
    windows: pd.DataFrame
    state: pd.DataFrame
    recovery: pd.DataFrame


def window_mean(rows, start, end):
    return rows.loc[rows.start_ms.between(start, end, inclusive="left"), "success"]


def recovery_episodes(rows, episodes_ms, config):
    span = config["recovery_baseline_s"] * 1000
    step = config["sample_s"] * 1000
    horizon = config["duration_s"] * 1000
    tolerance = config["recovery_tolerance_pp"]
    consecutive = config["recovery_consecutive_windows"]
    for event, stop in zip(episodes_ms, [*episodes_ms[1:], horizon]):
        reference = window_mean(rows, max(0, event - span), event)
        baseline = 100 * reference.mean() if len(reference) else None
        threshold = max(0, baseline - tolerance) if baseline is not None else None
        first = window_mean(rows, event, min(event + step, stop))
        streak = 0
        recovered = None
        if threshold is not None:
            for start in range(event, stop - step + 1, step):
                after = window_mean(rows, start, start + step)
                streak = streak + 1 if len(after) and 100 * after.mean() >= threshold else 0
                if streak >= consecutive:
                    recovered = (start + step - event) / 1000
                    break
        yield {
            "event_s": event / 1000, "baseline_n": len(reference),
            "baseline_pct": baseline, "threshold_pct": threshold,
            "first_window_n": len(first),
            "first_window_pct": 100 * first.mean() if len(first) else None,
            "observation_s": (stop - event) / 1000,
            "recovered": recovered is not None, "recovery_s": recovered,
        }


def analyze(root, jobs, config):
    pooled_lookups = []
    pooled_windows = []
    pooled_state = []
    episode_rows = []
    paired_rows = []
    run_rows = []
    step = config["sample_s"] * 1000
    recovery_columns = [
        "scenario", "seed", "algorithm", "event_s", "baseline_n", "baseline_pct",
        "threshold_pct", "first_window_n", "first_window_pct", "observation_s",
        "recovered", "recovery_s",
    ]
    for scenario, seed in jobs:
        path = root / "raw" / scenario / str(seed)
        spec = json.loads((path / "run.json").read_text(encoding="utf-8"))
        if spec["config"] != config or spec["seed"] != seed or spec["scenario"] != scenario:
            raise ValueError(f"Run metadata does not match the experiment selection: {path}")
        lookups = pd.read_csv(path / "lookups.csv.gz")
        can = lookups.loc[lookups.algorithm == CAN.name].reset_index(drop=True)
        ping = lookups.loc[lookups.algorithm == PingPong.name].reset_index(drop=True)
        workload = ["request_id", "start_ms", "source", "key"]
        if len(lookups) != 2 * config["requests"] or not can[workload].equals(ping[workload]):
            raise ValueError(f"Incomplete or unpaired workload: {path}")
        paired_rows.append(dict(
            scenario=scenario, seed=seed, n=len(can),
            both_ok=int(((can.success == 1) & (ping.success == 1)).sum()),
            can_only=int(((can.success == 1) & (ping.success == 0)).sum()),
            ping_only=int(((can.success == 0) & (ping.success == 1)).sum()),
            neither=int(((can.success == 0) & (ping.success == 0)).sum()),
        ))

        intervals = pd.read_csv(path / "windows.csv.gz")
        intervals["maintenance"] = intervals.service_messages / intervals.active_node_seconds
        links = pd.read_csv(path / "links.csv.gz")
        degree = pd.concat([links.source, links.destination]).value_counts()
        states = pd.read_csv(path / "state.csv.gz")
        states["stored_entries"] = states.node_id.map(degree)
        if states.stored_entries.isna().any():
            raise ValueError(f"Unknown node in state log: {path}")

        for algorithm, rows in zip(ALGORITHMS, (can, ping)):
            identifiers = dict(scenario=scenario, seed=seed, algorithm=algorithm)
            successful = rows.loc[rows.success == 1]
            time_bins = rows.assign(start_bin_ms=rows.start_ms // step * step).groupby("start_bin_ms")
            by_time = time_bins.success.agg(requests="size", successes="sum")
            by_time["success_pct"] = 100 * by_time.successes / by_time.requests
            successful_bins = successful.groupby(successful.start_ms // step * step)
            by_time = by_time.join(successful_bins[list(LOOKUP_METRICS)].mean())
            states_for_alg = states.assign(**identifiers,
                                           stored_bytes=states.stored_entries * ROUTE_BYTES[algorithm])
            state_mean = states_for_alg.groupby("at_ms")[["usable_entries", "stored_entries"]].mean()
            time = intervals.join(by_time, on="start_ms").join(state_mean, on="start_ms")
            pooled_windows.append(time.assign(**identifiers))
            pooled_state.append(states_for_alg)
            pooled_lookups.append(rows.assign(**identifiers))
            run_rows.append(dict(
                **identifiers, requests=len(rows), successes=len(successful),
                success_pct=100 * len(successful) / len(rows),
                mean_hops=successful.hops.mean(),
                mean_latency_ms=successful.latency_ms.mean(),
                mean_messages=successful.messages.mean(),
                deadline=int((rows.status == "deadline").sum()),
                service_messages=int(intervals.service_messages.sum()),
                active_node_seconds=intervals.active_node_seconds.sum(),
                maintenance=intervals.service_messages.sum() / intervals.active_node_seconds.sum(),
            ))
            for episode in recovery_episodes(rows, spec["episodes_ms"], config):
                episode_rows.append({**identifiers, **episode})

    data = Datasets(pd.concat(pooled_lookups, ignore_index=True),
                    pd.concat(pooled_windows, ignore_index=True),
                    pd.concat(pooled_state, ignore_index=True),
                    pd.DataFrame(episode_rows, columns=recovery_columns))
    out = root / "summary"
    out.mkdir(parents=True, exist_ok=True)
    data.windows.to_csv(out / "timeseries.csv", index=False)
    data.recovery.to_csv(out / "recovery.csv", index=False)
    pd.DataFrame(run_rows).to_csv(out / "runs.csv", index=False)
    pd.DataFrame(paired_rows).to_csv(out / "paired_success.csv", index=False)

    summaries = []
    for (scenario, algorithm), rows in data.lookups.groupby(["scenario", "algorithm"]):
        select = lambda frame: frame.loc[(frame.scenario == scenario)
                                         & (frame.algorithm == algorithm)]
        windows = select(data.windows)
        state = select(data.state)
        recovery = select(data.recovery)
        for metric, samples, scope in (
            *((key, rows.loc[rows.success == 1, key], "successful_lookups") for key in LOOKUP_METRICS),
            *((key, rows[key], "all_attempts") for key in LOOKUP_METRICS),
            ("stored_entries", state.stored_entries, "active_node_snapshots"),
            ("stored_bytes", state.stored_bytes, "active_node_snapshots"),
            ("usable_entries", state.usable_entries, "active_node_snapshots"),
            ("success_pct", windows.success_pct, "time_windows"),
            ("maintenance", windows.maintenance, "time_windows"),
            ("recovery_s", recovery.recovery_s, "observed_episodes"),
        ):
            summaries.append(dict(scenario=scenario, algorithm=algorithm, scope=scope, metric=metric,
                                  **descriptive(samples.dropna())))
    pd.DataFrame(summaries).to_csv(out / "descriptive.csv", index=False)
    return data
