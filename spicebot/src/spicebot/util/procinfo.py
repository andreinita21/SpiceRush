"""CPU time and peak memory of this process and of the worker processes it has waited for."""

from __future__ import annotations

import sys

try:  # not available on Windows
    import resource
except ImportError:  # pragma: no cover
    resource = None  # type: ignore[assignment]

#: ``ru_maxrss`` is reported in bytes on macOS and in kilobytes on Linux.
_MAXRSS_UNITS_PER_MB = 1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0


def resource_usage(*, children: bool = False) -> dict[str, float] | None:
    """``{"cpu_s", "max_rss_mb"}`` so far, or ``None`` where the platform does not tell.

    With ``children=True``: the CPU time of all finished child processes together and the peak
    memory of the largest one.
    """
    if resource is None:
        return None
    usage = resource.getrusage(resource.RUSAGE_CHILDREN if children else resource.RUSAGE_SELF)
    return {
        "cpu_s": round(usage.ru_utime + usage.ru_stime, 2),
        "max_rss_mb": round(usage.ru_maxrss / _MAXRSS_UNITS_PER_MB, 1),
    }
