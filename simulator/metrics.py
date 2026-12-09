from dataclasses import fields
import csv
import gzip

import numpy as np


LOOKUP_FIELDS = (
    "request_id", "start_ms", "source", "key", "algorithm", "status", "success",
    "end_ms", "latency_ms", "hops", "messages", "timeouts", "backtracks",
    "reply_hops", "responder", "value",
)


def lookup_row(request, algorithm, result):
    return (
        request.id, request.start_ms, request.source, request.key, algorithm,
        result.status, int(result.success), result.end_ms, result.end_ms - request.start_ms,
        result.hops, result.messages, result.timeouts, result.backtracks,
        result.reply_hops, result.responder, result.value,
    )


def write_rows(path, header, rows):
    with gzip.open(path, "wt", encoding="utf-8", newline="", compresslevel=3) as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def dataclass_header(kind):
    return [field.name for field in fields(kind)]


def active_integrals(events, initial_size, boundaries):
    """Integrate the exact active-node timeline in each half-open interval."""
    active = initial_size
    event_index = 0
    for start, end in zip(boundaries, boundaries[1:]):
        while event_index < len(events) and events[event_index].at_ms <= start:
            active += 1 if events[event_index].active else -1
            event_index += 1
        start_count = active
        node_ms = 0
        last = start
        while event_index < len(events) and events[event_index].at_ms < end:
            event = events[event_index]
            node_ms += active * (event.at_ms - last)
            active += 1 if event.active else -1
            last = event.at_ms
            event_index += 1
        node_ms += active * (end - last)
        yield start, end, start_count, node_ms / 1000


def descriptive(values):
    samples = np.asarray(list(values), dtype=float)
    if not len(samples):
        return dict(n=0, mean=None, sd=None, median=None, min=None, max=None, p95=None)
    return dict(n=len(samples), mean=float(samples.mean()),
                sd=float(samples.std(ddof=1)) if len(samples) > 1 else None,
                median=float(np.median(samples)), min=float(samples.min()),
                max=float(samples.max()), p95=float(np.percentile(samples, 95)))
