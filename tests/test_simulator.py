from pathlib import Path
import csv
import gzip
import json
from random import Random

import pandas as pd
import pytest

from algorithms.can import CAN
from algorithms.ping_pong import PingPong
from analysis.statistics import recovery_episodes
from experiments.run import run_scenario
from simulator.churn import FailureEvent, failure_count, failure_schedule
from simulator.engine import Request, heartbeat, lookup
from simulator.metrics import active_integrals, descriptive
from simulator.network import Network, key_point, torus_distance, value_for

CONFIG = json.loads((Path(__file__).parents[1] / "configs/variant_57.json").read_text())
SMALL = dict(CONFIG, columns=5, rows=4, channel_min_ms=5, channel_max_ms=5)


def small_net(transitions=None):
    net = Network.build(SMALL, transitions or [[] for _ in range(20)], 42)
    net.place(["ключ"], 5, 4)
    return net, next(node for node in net.nodes if "ключ" in node.data)


def test_hash_zones_and_wrap():
    net, owner = small_net()
    expected = (0x1DE36A32AF798DA0 >> 11, 0xC1AC9297603A320E >> 11)
    assert key_point("ключ") == tuple(component / 2**53 for component in expected)
    assert key_point("ключ") != key_point("ключ1")
    assert [node.id for node in net.nodes if node.zone.contains(key_point("ключ"))] == [owner.id]
    assert len(net.graph.edges) == 40
    assert {1, 4, 5, 15} == net.nodes[0].routes.keys()
    assert torus_distance((0.99, 0.5), (0.01, 0.5)) == pytest.approx(0.02)


def test_can_is_shortest_on_small_stable_torus():
    import networkx as nx

    net, owner = small_net()
    for source in net.graph:
        found = lookup(net, Request(source, 0, source, "ключ"), CAN(key_point("ключ")), 2500, 32)
        assert found.success and found.responder == owner.id
        assert found.hops == nx.shortest_path_length(net.graph, source, owner.id)
        assert found.messages == 2 * found.hops
        assert found.end_ms == 5 * found.messages
        assert found.value == value_for("ключ")


def test_ping_pong_success_and_absent_key_no_false_positive():
    net, _ = small_net()
    found = lookup(net, Request(0, 0, 0, "ключ"), PingPong(Random(42)), 2500, 32)
    assert found.success and found.value == value_for("ключ")
    for policy, expected in ((CAN(key_point("missing")), "not_found"),
                             (PingPong(Random(42)), "exhausted")):
        result = lookup(net, Request(0, 0, 0, "missing"), policy, 2500, 32)
        assert not result.success and result.value is None and result.status == expected


def test_timeout_and_reply_break():
    net, owner = small_net()
    source = next(iter(owner.routes))
    result = lookup(net, Request(0, 0, source, "ключ"), CAN(key_point("ключ")), 7, 32)
    assert (result.status, result.end_ms, result.messages, result.reply_hops) == ("deadline", 7, 2, 0)
    net.nodes[source].transitions = (8,)
    lost = lookup(net, Request(0, 0, source, "ключ"), CAN(key_point("ключ")), 100, 32)
    assert (lost.status, lost.end_ms, lost.timeouts, lost.value) == ("reply_lost", 37, 1, None)


def test_unreachable_greedy_neighbor_uses_detour():
    net, owner = small_net()
    source = next(node.id for node in net.nodes
                  if node.id != owner.id and owner.id not in node.routes)
    policy = CAN(key_point("ключ"))
    first_choice = next(policy.neighbors(net.nodes[source], 0)).neighbor
    net.nodes[first_choice].transitions = (0,)
    result = lookup(net, Request(0, 0, source, "ключ"), policy, 2500, 32)
    assert result.success and result.responder == owner.id and result.timeouts >= 1


def test_detection_replica_activation_and_rejoin():
    net, owner = small_net()
    owner.transitions = (100, 700)
    neighbor = next(iter(owner.routes))
    replica = net.nodes[neighbor]
    messages = []
    heartbeat(net, 1600, 200, 32, messages.append)
    route = replica.routes[owner.id]
    down, up = route.changes
    assert 100 < down < 332 and 700 <= up <= 910
    assert replica.value("ключ", down - 1) is None
    assert replica.value("ключ", down) == value_for("ключ")
    assert replica.value("ключ", up) is None
    for policy in (CAN(key_point("ключ")), PingPong(Random(42))):
        result = lookup(net, Request(0, down, neighbor, "ключ"), policy, 250, 32)
        assert result.success and result.hops == 0 and result.responder == neighbor
    assert any(msg.kind == "heartbeat" and not msg.delivered for msg in messages)
    assert any(msg.kind == "heartbeat_ack" and msg.delivered for msg in messages)


def test_failure_schedules_and_active_denominator():
    assert failure_count(1450, 0.05) == 73
    mass = failure_schedule(CONFIG, "mass", 42)
    assert sum(not event.active and event.at_ms == 900000 for event in mass.events) == 73
    assert len(mass.events) == 146
    churn = failure_schedule(CONFIG, "churn", 42)
    for at in churn.episodes_ms:
        assert sum(event.at_ms == at and not event.active for event in churn.events) == 18
    assert list(active_integrals([FailureEvent(500, 0, False, "test"),
                                  FailureEvent(1250, 0, True, "test")],
                                 2, [0, 1000, 2000])) == [
        (0, 1000, 2, 1.5), (1000, 2000, 1, 1.75)
    ]
    assert descriptive([1, 2, 3]) == dict(n=3, mean=2.0, sd=1.0, median=2.0,
                                        min=1.0, max=3.0, p95=2.9)
    assert descriptive([])["mean"] is None


def test_small_end_to_end_has_shared_workload_and_real_packets(tmp_path):
    cfg = dict(SMALL, duration_s=2, requests=12, sample_s=1, heartbeat_period_ms=200)
    run_scenario(cfg, tmp_path, "stable", 42)
    with gzip.open(tmp_path / "lookups.csv.gz", "rt") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 24
    for first, second in zip(rows[::2], rows[1::2]):
        assert first["algorithm"] == "can" and second["algorithm"] == "ping_pong"
        assert all(first[key] == second[key] for key in ("request_id", "start_ms", "source", "key"))
        assert first["success"] == second["success"] == "1"
    with gzip.open(tmp_path / "service.csv.gz", "rt") as file:
        log = list(csv.DictReader(file))
    assert len(log) == 1600
    assert {row["kind"] for row in log} == {"heartbeat", "heartbeat_ack"}


def test_recovery_requires_consecutive_windows_and_marks_censoring():
    rows = pd.DataFrame({
        "start_ms": [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000],
        "success": [1, 1, 1, 0, 1, 1, 1, 0],
    })
    config = dict(SMALL, duration_s=8, sample_s=1, recovery_baseline_s=2)
    recovered, censored = recovery_episodes(rows, [2000, 6000], config)
    assert recovered["recovered"] and recovered["recovery_s"] == 4
    assert not censored["recovered"] and censored["recovery_s"] is None
