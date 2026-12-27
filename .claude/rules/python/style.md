---
paths:
  - "**/*.py"
  - "**/*.pyi"
---

# Python — language, style, portability, analysis, documentation

## Language & style

- Type hints on every public function, method, and class attribute, and on anything
  non-trivial internally. The type checker recorded in `project.md` runs clean. `Any`
  and `# type: ignore[code]` (always with the specific code) only with a comment
  saying why.
- `@dataclass(frozen=True, slots=True)` (or `typing.NamedTuple`) for plain value
  carriers instead of dicts or tuples passed around by position. `Enum` over
  string or int constants.
- Never use a mutable default argument (`def f(x=[])`); use `None` and create it
  inside.
- Errors:
  - Raise specific exceptions, ideally a small project hierarchy rooted at one base
    class, so callers can catch the package's errors in one place.
  - No bare `except:`, and no `except Exception:` except at a top-level boundary (CLI
    `main`, a request handler, a worker loop), and there, log it with the traceback
    (`log.exception(...)`).
  - When translating an exception, chain it: `raise ConfigError(...) from e`.
  - Never swallow an exception (`except ...: pass`) without a comment saying why it is
    safe.
  - Don't use `assert` to validate input or enforce invariants that matter in
    production — `python -O` strips it. Raise instead.
- Every file, socket, lock, subprocess, or temp directory the code opens is managed by
  a `with` block (or `contextlib.ExitStack`). Don't rely on garbage collection to
  close things.
- `pathlib.Path` for filesystem paths, not string concatenation or `os.path` in new
  code.
- `datetime` objects are timezone-aware (`datetime.now(timezone.utc)`), never naive;
  `datetime.utcnow()` is deprecated. Pass a clock (a callable returning the time) into
  code that reads the time so tests can fix it. `decimal.Decimal` (constructed from a
  `str`, not a `float`) for money or any value that must be exact.
- Imports: absolute imports within the package, one module per line, no
  `from x import *`, no imports with side effects at module level (no work at import
  time beyond defining things). Module-level mutable state only with a comment saying
  who mutates it.
- Logging through `logging.getLogger(__name__)`. Library code never calls `print`, and
  never configures logging (no `basicConfig`) — only the entry point does. Use lazy
  `%`-style arguments in log calls (`log.debug("x=%s", x)`), not f-strings.
- Concurrency: pick one model per component — `asyncio`, threads
  (`concurrent.futures.ThreadPoolExecutor`), or processes
  (`ProcessPoolExecutor`) — and don't call blocking I/O from inside a coroutine (use
  `asyncio.to_thread`). Shared mutable state between threads is guarded by a lock that
  the code names in a comment. Threads don't speed up CPU-bound pure-Python code (the
  GIL); use processes for that.
- Off-limits: `eval`/`exec` on anything not written by this repo; `pickle`/`shelve`
  on untrusted data; `subprocess` with `shell=True` (pass an argument list);
  `yaml.load` without `SafeLoader`; monkey-patching third-party or stdlib modules
  outside tests.
- Syntax and stdlib APIs newer than the baseline are off-limits (ruff and the type
  checker, targeted at the baseline, flag most of them). Don't route around the
  baseline with `sys.version_info` branches or `try: import ...` fallbacks except in
  one compat module with a test for each branch. If a newer feature is truly needed,
  raising the baseline is a decision to record as an ADR.

## Version-gated features

Raising the baseline is one change (see `packaging.md`) plus an ADR. Nothing in a row
is allowed until the baseline is at or above that row's version. After the baseline
moves, prefer the newer form in new code; existing code is converted only when touched
for another reason, or as a `TASK-###` (`ruff check --select UP --fix` does much of it
mechanically).

| Need | Older way | Newer way (min. version) |
|---|---|---|
| Union / optional types | `Optional[X]`, `Union[X, Y]` | `X \| None`, `X \| Y` (3.10) |
| Branch on the shape of data | `if isinstance(...)` / `elif` chains | `match` / `case` with class and mapping patterns (3.10) — not as a substitute for a plain `if`/`elif` on values |
| Zip iterables that must be equal length | `zip`, then check lengths | `zip(a, b, strict=True)` (3.10) |
| Read TOML | Third-party `tomli` | `tomllib` (3.11) |
| Method returning its own class | `TypeVar` bound to the class | `typing.Self` (3.11) |
| Run and await a group of tasks | `asyncio.gather` | `asyncio.TaskGroup` (3.11), which cancels siblings on failure |
| Report several errors at once | A list attribute on a custom exception | `ExceptionGroup` and `except*` (3.11) |
| Add context to an exception in flight | Wrap and re-raise | `e.add_note(...)` (3.11) |
| Generic classes/functions and aliases | `TypeVar` / `Generic[T]` / `TypeAlias` | `class Box[T]:`, `def f[T](x: T)`, `type Alias = ...` (3.12) |
| Mark an override | Comment | `@typing.override` (3.12) |
| Chunk an iterable | Hand-written loop or `zip(*[iter(x)] * n)` | `itertools.batched(x, n)` (3.12) |
| Mark API deprecated | `warnings.warn(..., DeprecationWarning)` | `@warnings.deprecated` (3.13) |

Still off-limits at any baseline: free-threaded (no-GIL) or JIT builds as an assumption,
and any interpreter other than CPython (e.g. PyPy), unless `project.md` lists it.

## Portability (Linux & macOS)

- Always name the encoding: `open(path, encoding="utf-8")`, `Path.read_text(encoding="utf-8")`,
  `subprocess.run(..., text=True, encoding="utf-8")`. Before Python 3.15 the default
  comes from the locale, so it differs between machines (and between a shell and a
  cron job or container). Ruff's `PLW1514` catches the omission.
- Don't depend on the default locale for anything machine-readable (number formatting,
  `str.lower` is fine but `locale.format_string` is not); read times as UTC.
- The interpreter is `python3`, never `python` (which may be missing or Python 2 on
  some systems). Scripts start with `#!/usr/bin/env python3`, and the tooling runs
  inside the venv (`uv run ...`, or `.venv/bin/python -m ...`).
- `multiprocessing` default start method differs: `spawn` on macOS, `fork` on Linux
  before 3.14 (`forkserver` from 3.14). Code that uses processes must work under
  `spawn`: everything sent to a worker is picklable, worker functions are importable
  module-level functions, and the entry point is guarded by
  `if __name__ == "__main__":`. Set the start method explicitly if behavior depends on
  it.
- macOS filesystems are usually case-insensitive and Linux's are case-sensitive: module
  names, resource names, and file names must match case exactly. An import that works
  on a Mac can fail on Linux.
- Package data is read with `importlib.resources.files(...)`, never by building a path
  from `__file__`.
- Subprocesses get an argument list, not a shell string, and don't assume GNU tools
  (`sed -i`, `readlink -f`, `date -d`) are on the `PATH`. Temp space comes from
  `tempfile` (respects `$TMPDIR`), never a hardcoded `/tmp/...`.
- Write `\n` explicitly in machine-readable output, and open text files for writing
  with `newline="\n"` when the exact bytes matter.

## Static analysis & formatting

- `ruff format` is the formatting source of truth — don't hand-format around it.
- `ruff check` (rule selection committed in `pyproject.toml`, including at least `E`,
  `F`, `I`, `B`, `UP`, `PLW1514`) and the type checker run clean before a change is
  considered finished, or a new finding is suppressed with `# noqa: CODE` /
  `# type: ignore[code]` and a comment saying why. Never a bare `# noqa`.

## Documentation

- Every public module, class, function, and method gets a docstring in the style
  recorded in `project.md`: what it does, each argument and the return value (don't
  repeat the type hints, do say what `None` means), the exceptions a caller should
  expect, units where relevant, and thread/async-safety when it isn't obvious. Ruff's
  `D` rules, set to that convention, enforce presence and shape.
