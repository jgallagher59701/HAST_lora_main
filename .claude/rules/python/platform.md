# Platform: Python 3 (pyproject / pytest)

**Stack:** Python 3 on Linux and macOS, packaged with `pyproject.toml`, tested with
pytest. The minimum version (recorded in `project.md`) is the baseline for both the
language and the standard library; pick the oldest CPython still receiving security
fixes that every deployment target actually has, and check before assuming. Features
newer than the baseline are listed in `style.md` under **Version-gated features**
together with the baseline way to do the same thing.

Detail loads when you work on packaging files (`packaging.md`), Python sources
(`style.md`), or tests (`testing.md`).

## Choices this platform needs

Record this repo's answer to each in `.claude/rules/project.md` under
"Platform choices":

- **Minimum Python** — e.g. 3.11. Set once, in `requires-python`.
- **Interpreters & platforms** — e.g. CPython 3.11–3.13 on Linux x86_64/aarch64 and
  macOS arm64.
- **Environment/dependency tool** — e.g. uv, or pip + venv with pip-tools.
- **Package name** — the import package under `src/`.
- **Lock file** — e.g. `uv.lock`, or `requirements.lock` from pip-compile.
- **Type checker** — e.g. `mypy --strict`, or pyright strict.
- **Test command** — e.g. `uv run pytest`, or `python -m pytest`.
- **Baseline update mechanism** — e.g. a `--update-baselines` pytest option defined in
  `conftest.py`.
- **Coverage gate** — e.g. report only, or `fail_under = 85`.
- **Docstring style** — e.g. Google or NumPy style.

## Essentials

- Every environment is a virtual environment; the interpreter is `python3`, never
  `python`, and never `pip install` into the system Python.
- `pyproject.toml` is the single source of metadata and tool configuration, and the
  minimum version is set in one place (`requires-python`).
- `ruff format`, `ruff check`, and the type checker run clean before a change is
  considered finished.
- New logic isn't done without a test. A bug fix isn't done without a regression test
  that fails before the fix and passes after.
