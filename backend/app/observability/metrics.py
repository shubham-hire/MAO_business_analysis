"""Minimal Prometheus-text metrics registry (no extra runtime dependency)."""

from __future__ import annotations

import re
import threading
from collections import defaultdict

_LABEL_KEY = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _label_string(labels: dict[str, str]) -> str:
    if not labels:
        return ""
    parts = []
    for key, value in sorted(labels.items()):
        if not _LABEL_KEY.match(key):
            continue
        escaped = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        parts.append(f'{key}="{escaped}"')
    return "{" + ",".join(parts) + "}" if parts else ""


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple], float] = defaultdict(float)
        self._gauges: dict[tuple[str, tuple], float] = {}
        self._histograms: dict[tuple[str, tuple], list[float]] = defaultdict(list)
        self._help: dict[str, str] = {}

    def help(self, name: str, text: str) -> None:
        with self._lock:
            self._help[name] = text

    def inc(self, name: str, amount: float = 1.0, **labels: str) -> None:
        with self._lock:
            self._counters[(name, tuple(sorted(labels.items())))] += amount

    def gauge(self, name: str, value: float, **labels: str) -> None:
        with self._lock:
            self._gauges[(name, tuple(sorted(labels.items())))] = value

    def observe(self, name: str, value: float, **labels: str) -> None:
        with self._lock:
            self._histograms[(name, tuple(sorted(labels.items())))].append(value)

    def render(self) -> str:
        lines: list[str] = []
        with self._lock:
            for (name, label_items), value in sorted(self._counters.items()):
                lines.append(f"# TYPE {name} counter")
                lines.append(f"{name}{_label_string(dict(label_items))} {value:g}")
            for (name, label_items), value in sorted(self._gauges.items()):
                lines.append(f"# TYPE {name} gauge")
                lines.append(f"{name}{_label_string(dict(label_items))} {value:g}")
            for (name, label_items), values in sorted(self._histograms.items()):
                lines.append(f"# TYPE {name} summary")
                label_str = _label_string(dict(label_items))
                count = len(values)
                total = sum(values)
                lines.append(f"{name}_count{label_str} {count}")
                lines.append(f"{name}_sum{label_str} {total:g}")
        return "\n".join(lines) + "\n"


metrics = MetricsRegistry()
metrics.help("runs_total", "Completed research runs by status")
metrics.help("run_duration_seconds", "Observed research run duration in seconds")
metrics.help("stage_failures_total", "Failed or partial pipeline stages")
metrics.help("rate_limit_rejections_total", "Rate limit rejections by bucket")
metrics.help("audit_events_total", "Audit events emitted")
metrics.help("worker_heartbeat_age_seconds", "Seconds since last heartbeat from each Redis worker")

__all__ = ["MetricsRegistry", "metrics"]
