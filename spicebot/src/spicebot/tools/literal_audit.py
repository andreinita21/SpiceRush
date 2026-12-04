"""Audit of numbers written in the code the live bot runs (docs/HARDCODING_AUDIT.md).

Every numeric literal in those modules must be one of:

* 0 or 1: counting and identity;
* a named constant: a module-level ``NAME = value`` with a comment saying what it is;
* of a recognised kind: a unit conversion, an HTTP status in the client, the bound of a validated
  setting, the precision of a logged number, an index, a square;
* listed in :data:`REVIEWED` with the reason why it is not a setting.

``tests/unit/test_hardcoding_audit.py`` fails on anything else, and on a justification that no
longer matches any code. Print the current picture with::

    uv run python -m spicebot.tools.literal_audit
"""

from __future__ import annotations

import ast
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
#: What the live bot runs. Left out on purpose: ``sim`` (the simulator and the opponents: their
#: numbers describe test conditions and other teams' strategies) and ``tools`` (this audit and the
#: helper that drives the organizers' local server in experiments).
SCOPE = ("api", "core", "rules", "runtime", "strategy", "util", "config.py", "logging_setup.py", "cli.py")

TRIVIAL = (0, 1)
UNIT_FACTORS = (1000, 100, 60)  # ms per s, percent, seconds per minute
SETTING_DECLARATIONS = ("_f", "setting")
HTTP_STATUSES = range(100, 600)

UNIT, SQUARE, PRECISION, BOUND, STATUS, INDEX, NAMED, JUSTIFIED = (
    "unit conversion",
    "square",
    "precision of a logged number",
    "accepted range of a setting",
    "HTTP status",
    "index or cut",
    "named constant",
    "justified below",
)

#: (file, function, value) -> why this number is neither a setting nor worth a name.
REVIEWED: dict[tuple[str, str, float], str] = {
    ("cli.py", "_cmd_run", 3): "process exit code: another instance holds the lock",
    ("cli.py", "main", 2): "process exit code: configuration error",
    ("cli.py", "main", 130): "process exit code: interrupted (128 + SIGINT)",
    ("cli.py", "_git_state.git", 10): "seconds allowed to a local `git` call that only labels results",
    ("cli.py", "_cmd_check_config", 2): "JSON indentation of printed output",
    ("cli.py", "_cmd_smoke", 2): "JSON indentation of printed output",
    ("cli.py", "_cmd_simulate", 2): "JSON indentation; columns 1 and 2 of the table are left-aligned",
    ("cli.py", "_cmd_benchmark", 20): "progress is printed about twenty times per tournament",
    ("cli.py", "build_parser", 10): "default of an optional flag of the read-only check",
    ("config.py", "read_dotenv", 2): "a quoted value has at least two characters",
    ("rules/formulas.py", "jround", 0.5): "Java Math.round: halves round up (the server's arithmetic)",
    ("rules/engine.py", "World.step", 2): "rule: a zone average needs two different sellers",
    (
        "strategy/baseline.py",
        "BaselineAgent._myopic_demand_fraction",
        2.0,
    ): "optimum of a linear demand curve",
    ("strategy/forecast.py", "best_price", 2.0): "vertex of the profit parabola: midpoint of two prices",
    ("strategy/forecast.py", "peak_profit_per_customer", 4.0): "height of the profit parabola at its vertex",
    ("strategy/adaptive.py", "AdaptiveAgent._probe", 2): "alternates between the two probing prices",
    ("strategy/adaptive.py", "AdaptiveAgent._clearing_price", 2): "bisection: the midpoint of a range",
    ("util/clocksync.py", "OffsetEstimate.uncertainty_ms", 2.0): "half-width of an interval",
    ("util/clocksync.py", "ClockSync.estimate", 2.0): "midpoint of an interval",
    ("util/resilience.py", "backoff_delay", 2.0): "exponential backoff doubles the delay each attempt",
    ("util/clocksync.py", "ClockSync.__init__", 256): "default history size, overridable by the caller",
    ("util/resilience.py", "LatencyStats.__init__", 512): "default history size, overridable by the caller",
    ("util/resilience.py", "LatencyStats.summary", 50): "the percentiles reported in logs",
    ("util/resilience.py", "LatencyStats.summary", 95): "the percentiles reported in logs",
    ("util/resilience.py", "LatencyStats.summary", 99): "the percentiles reported in logs",
    ("util/timeutil.py", "FakeClock.__init__", 1_000.0): "arbitrary start of the clock used in tests",
    (
        "util/timeutil.py",
        "FakeClock.__init__",
        1_800_000_000_000.0,
    ): "arbitrary start of the clock used in tests",
    ("runtime/health.py", "smoke_check", 10): "default sample count of the read-only check",
    ("runtime/health.py", "smoke_check", 8.0): "default wait for the first stream event in that check",
}


@dataclass(frozen=True, slots=True)
class Literal:
    file: str
    line: int
    function: str
    value: float
    #: One of the kinds above, or ``None``: unexplained.
    kind: str | None

    @property
    def key(self) -> tuple[str, str, float]:
        return (self.file, self.function, self.value)


def scope_files() -> list[Path]:
    out: list[Path] = []
    for entry in SCOPE:
        path = ROOT / entry
        out.extend(sorted(path.rglob("*.py")) if path.is_dir() else [path])
    return out


def _is_named_constant(statement: ast.Assign | ast.AnnAssign, lines: list[str]) -> bool:
    """A module-level ``NAME = ...`` in capitals with a comment on its line, or directly above it
    (possibly shared with the constants written just before it)."""
    targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
    if not all(isinstance(t, ast.Name) and t.id.upper() == t.id for t in targets):
        return False
    if "#" in lines[statement.lineno - 1]:
        return True
    row = statement.lineno - 2
    while row >= 0:
        text = lines[row].strip()
        if text.startswith("#"):
            return True
        if not re.match(r"^_?[A-Z][A-Z0-9_]* = ", text):
            return False
        row -= 1
    return False


def _kind(node: ast.Constant, parents: dict[ast.AST, ast.AST], file: str, lines: list[str]) -> str | None:
    value = node.value
    child: ast.AST = node
    parent = parents.get(node)
    if isinstance(parent, ast.UnaryOp):  # a negative number
        child, parent = parent, parents.get(parent)
    op = parent.op if isinstance(parent, ast.BinOp) else None
    if value in UNIT_FACTORS and isinstance(op, ast.Mult | ast.Div | ast.FloorDiv | ast.Mod):
        return UNIT
    if value == 2 and isinstance(parent, ast.BinOp) and isinstance(op, ast.Pow) and parent.right is child:
        return SQUARE
    if isinstance(parent, ast.Call) and _called(parent) == "round" and parent.args[1:2] == [child]:
        return PRECISION
    call = parents.get(parent) if isinstance(parent, ast.keyword) else None
    if isinstance(call, ast.Call) and _called(call) in SETTING_DECLARATIONS:
        return BOUND
    is_status = file.startswith("api/") and isinstance(value, int) and value in HTTP_STATUSES
    if is_status and isinstance(parent, ast.Compare | ast.Dict | ast.arguments):
        return STATUS
    up: ast.AST | None = node
    while up is not None and not isinstance(up, ast.stmt):
        above = parents.get(up)
        if isinstance(above, ast.Slice) or (isinstance(above, ast.Subscript) and above.slice is up):
            return INDEX
        up = above
    at_module_level = isinstance(up, ast.Assign | ast.AnnAssign) and isinstance(parents.get(up), ast.Module)
    if at_module_level and _is_named_constant(up, lines):  # type: ignore[arg-type]
        return NAMED
    return None


def _called(call: ast.Call) -> str | None:
    return call.func.id if isinstance(call.func, ast.Name) else None


def _function(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    names: list[str] = []
    up = parents.get(node)
    while up is not None:
        if isinstance(up, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.append(up.name)
        up = parents.get(up)
    return ".".join(reversed(names)) or "<module>"


def scan() -> list[Literal]:
    """Every number other than 0 and 1 written in the modules of :data:`SCOPE`, classified."""
    found: list[Literal] = []
    for path in scope_files():
        source = path.read_text(encoding="utf-8")
        lines = source.splitlines()
        tree = ast.parse(source)
        parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        file = path.relative_to(ROOT).as_posix()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or isinstance(node.value, bool):
                continue
            if not isinstance(node.value, int | float) or node.value in TRIVIAL:
                continue
            function = _function(node, parents)
            kind = _kind(node, parents, file, lines)
            if kind is None and (file, function, node.value) in REVIEWED:
                kind = JUSTIFIED
            found.append(Literal(file, node.lineno, function, node.value, kind))
    return found


def stale_justifications(found: list[Literal]) -> list[tuple[str, str, float]]:
    used = {x.key for x in found if x.kind == JUSTIFIED}
    return sorted(set(REVIEWED) - used)


def address_literals() -> list[str]:
    """Strings in the code that look like a server address (docstrings excepted: they are prose)."""
    pattern = re.compile(r"https?://|\b\d{1,3}(\.\d{1,3}){3}\b|localhost", re.IGNORECASE)
    allowed = {("config.py", "https://host:port")}  # the example inside an error message
    hits: list[str] = []
    for path in scope_files():
        file = path.relative_to(ROOT).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str) or "\n" in node.value:
                continue
            text = node.value
            if pattern.search(text) and not any(f == file and a in text for f, a in allowed):
                hits.append(f"{file}:{node.lineno}: {text[:60]!r}")
    return hits


def main() -> int:
    found = scan()
    kinds = Counter(x.kind or "UNEXPLAINED" for x in found)
    print(f"{len(found)} numbers other than 0 and 1 in {len(scope_files())} files of the bot's path")
    for kind, count in kinds.most_common():
        print(f"  {count:4}  {kind}")
    print("\njustified one by one:")
    for x in sorted((x for x in found if x.kind == JUSTIFIED), key=lambda x: (x.file, x.line)):
        print(f"  {x.file}:{x.line}  {x.value!r:>8}  {REVIEWED[x.key]}")
    unexplained = [x for x in found if x.kind is None]
    for x in unexplained:
        print(f"UNEXPLAINED {x.file}:{x.line} in {x.function}: {x.value!r}")
    stale = stale_justifications(found)
    for key in stale:
        print(f"STALE justification {key}")
    addresses = address_literals()
    for hit in addresses:
        print(f"ADDRESS {hit}")
    print(f"\nserver addresses written in code: {len(addresses)}")
    return 1 if unexplained or stale or addresses else 0


if __name__ == "__main__":
    raise SystemExit(main())
