from dataclasses import dataclass

from simulator.network import Network


@dataclass(frozen=True, slots=True)
class Request:
    id: int
    start_ms: int
    source: int
    key: str


@dataclass(frozen=True, slots=True)
class Lookup:
    end_ms: int
    status: str
    responder: int | None
    value: str | None
    hops: int
    messages: int
    timeouts: int
    backtracks: int
    reply_hops: int

    @property
    def success(self):
        return self.status == "ok"


@dataclass(frozen=True, slots=True)
class ServiceMessage:
    send_ms: int
    end_ms: int
    kind: str
    source: int
    destination: int
    delivered: bool


def heartbeat(network: Network, horizon_ms: int, period_ms: int, timeout_ms: int,
              log_message):
    """Prepare causal neighbor histories from actual probe and ACK transmissions."""
    if period_ms <= timeout_ms:
        raise ValueError("The heartbeat period must exceed the packet timeout")
    nodes = network.nodes
    offsets = [(node.id * period_ms // len(nodes), node) for node in nodes]
    for cycle in range(0, horizon_ms, period_ms):
        for offset, node in offsets:
            sent = cycle + offset
            if sent >= horizon_ms:
                break
            if not node.active(sent):
                continue
            for other, route in node.routes.items():
                arrived = sent + route.delay_ms
                delivered = network.delivered(node.id, other, sent, arrived)
                log_message(ServiceMessage(sent, arrived if delivered else sent + timeout_ms,
                                           "heartbeat", node.id, other, delivered))
                observed_up = False
                if delivered:
                    acknowledged = arrived + route.delay_ms
                    observed_up = network.delivered(other, node.id, arrived, acknowledged)
                    log_message(ServiceMessage(arrived,
                                               acknowledged if observed_up else arrived + timeout_ms,
                                               "heartbeat_ack", other, node.id, observed_up))
                observed_at = sent + (2 * route.delay_ms if observed_up else timeout_ms)
                route.observe(observed_at, observed_up)


def lookup(network: Network, request: Request, policy, budget_ms: int, timeout_ms: int):
    nodes = network.nodes
    now = request.start_ms
    deadline = now + budget_ms
    origin = nodes[request.source]
    hops = messages = timeouts = backtracks = reply_hops = 0

    def result(status, responder=None, value=None):
        return Lookup(now, status, responder, value, hops, messages, timeouts,
                      backtracks, reply_hops)

    def transmit(source, dest, delay):
        nonlocal now, messages, timeouts
        if now >= deadline or not nodes[source].active(now):
            return False
        messages += 1
        finish = now + delay
        if finish > deadline:
            now = deadline
            return False
        if network.delivered(source, dest, now, finish):
            now = finish
            return True
        timeouts += 1
        now = min(deadline, now + timeout_ms)
        return False

    if not origin.active(now):
        return result("source_down")

    visited = {origin.id}
    trail = [origin.id]
    candidates = [policy.neighbors(origin, now)]
    current = origin
    while now < deadline:
        if not current.active(now):
            return result("relay_down")
        found = current.value(request.key, now)
        if found is not None or policy.authoritative(current):
            responder = current.id
            for index in range(len(trail) - 1, 0, -1):
                source, dest = trail[index], trail[index - 1]
                if not transmit(source, dest, nodes[source].routes[dest].delay_ms):
                    return result("deadline" if now == deadline else "reply_lost", responder)
                reply_hops += 1
            if found is None:
                return result("not_found", responder)
            return result("ok", responder, found)

        route = next(candidates[-1], None)
        if route is None:
            if len(trail) == 1:
                return result("exhausted")
            parent = trail[-2]
            if not transmit(current.id, parent, current.routes[parent].delay_ms):
                return result("deadline" if now == deadline else "backtrack_lost")
            hops += 1
            backtracks += 1
            trail.pop()
            candidates.pop()
            current = nodes[parent]
        elif route.neighbor not in visited:
            if route.known_up(now) and transmit(current.id, route.neighbor, route.delay_ms):
                hops += 1
                current = nodes[route.neighbor]
                visited.add(current.id)
                trail.append(current.id)
                candidates.append(policy.neighbors(current, now))
    return result("deadline")
