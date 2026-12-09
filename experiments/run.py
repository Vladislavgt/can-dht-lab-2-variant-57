from dataclasses import astuple
from pathlib import Path
import csv
import gzip
import json
from random import Random

from algorithms.can import CAN
from algorithms.ping_pong import PingPong
from simulator.churn import FailureEvent, failure_schedule
from simulator.engine import Request, ServiceMessage, heartbeat, lookup
from simulator.metrics import LOOKUP_FIELDS, active_integrals, dataclass_header, lookup_row, write_rows
from simulator.network import Network, key_point, value_for


def requests_for(network, keys, count, horizon, seed):
    rng = Random(seed)
    arrivals = sorted(rng.randrange(horizon) for _ in range(count))
    for index, at_ms in enumerate(arrivals):
        source = rng.randrange(len(network.nodes))
        while not network.nodes[source].active(at_ms):
            source = rng.randrange(len(network.nodes))
        yield Request(index, at_ms, source, rng.choice(keys))


def run_scenario(config, output: Path, scenario: str, seed: int):
    output.mkdir(parents=True, exist_ok=True)
    completion = output / "run.json"
    completion.unlink(missing_ok=True)
    horizon = 1000 * config["duration_s"]
    step = 1000 * config["sample_s"]
    boundaries = [*range(0, horizon, step), horizon]
    schedule = failure_schedule(config, scenario, seed * 101 + 1)
    network = Network.build(config, schedule.transitions, seed * 101 + 2)
    keys = [f"item-{index:06d}" for index in range(len(network.nodes) * config["keys_per_node"])]
    points = {key: key_point(key) for key in keys}
    values = {key: value_for(key) for key in keys}
    network.place(keys, config["columns"], config["rows"])
    write_rows(output / "failures.csv.gz", dataclass_header(FailureEvent),
               (astuple(event) for event in schedule.events))
    write_rows(output / "links.csv.gz", ("source", "destination", "delay_ms"),
               ((a, b, attrs["delay_ms"]) for a, b, attrs in network.graph.edges(data=True)))
    messages = [0] * (len(boundaries) - 1)
    with gzip.open(output / "service.csv.gz", "wt", encoding="utf-8",
                   newline="", compresslevel=2) as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(dataclass_header(ServiceMessage))
        batch = []

        def log_message(message):
            if message.send_ms < horizon:
                messages[message.send_ms // step] += 1
            batch.append((message.send_ms, message.end_ms, message.kind, message.source,
                          message.destination, int(message.delivered)))
            if len(batch) == 8192:
                writer.writerows(batch)
                batch.clear()

        heartbeat(network, horizon, config["heartbeat_period_ms"],
                  config["packet_timeout_ms"], log_message)
        writer.writerows(batch)
    write_rows(output / "windows.csv.gz",
               ("start_ms", "end_ms", "active_at_start", "active_node_seconds", "service_messages"),
               ((*row, messages[index]) for index, row in enumerate(
                   active_integrals(schedule.events, len(network.nodes), boundaries))))
    write_rows(output / "state.csv.gz", ("at_ms", "node_id", "usable_entries"),
               ((at, node.id, sum(route.known_up(at) for route in node.routes.values()))
                for at in boundaries[:-1] for node in network.nodes if node.active(at)))

    def lookup_rows():
        rng = Random(seed * 101 + 4)
        for request in requests_for(network, keys, config["requests"], horizon, seed * 101 + 3):
            for policy in (CAN(points[request.key]), PingPong(rng)):
                result = lookup(network, request, policy, config["lookup_timeout_ms"],
                                config["packet_timeout_ms"])
                if result.success and result.value != values[request.key]:
                    raise RuntimeError(f"Incorrect successful reply for {request}")
                yield lookup_row(request, policy.name, result)

    write_rows(output / "lookups.csv.gz", LOOKUP_FIELDS, lookup_rows())
    temporary = completion.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(
        {"scenario": scenario, "seed": seed, "nodes": len(network.nodes),
         "edges": network.graph.number_of_edges(), "keys": len(keys),
         "episodes_ms": schedule.episodes_ms, "config": config},
        ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(completion)
    print(f"{scenario} seed={seed}: {config['requests']} paired lookups", flush=True)
