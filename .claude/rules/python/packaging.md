---
paths:
  - "pyproject.toml"
  - "uv.lock"
  - "requirements*.txt"
  - "requirements*.lock"
  - "setup.py"
  - "setup.cfg"
  - ".pre-commit-config.yaml"
---

# Python — packaging & layout

- `pyproject.toml` is the single source of project metadata and tool configuration
  (ruff, mypy, pytest, coverage). No `setup.py`, `setup.cfg`, `requirements*.txt`
  edited by hand, or per-tool config files when `pyproject.toml` can hold the same
  settings.
- The minimum version is set in **one place**, `requires-python = ">=X.Y"` (the
  minimum recorded in `project.md`), and every tool reads its target from there or is
  set to match it: ruff `target-version`, mypy `python_version`. That way a linter or
  type checker flags syntax and stdlib APIs newer than the baseline.
- `src` layout: the package (named in `project.md`) lives in `src/<package>/`, tests in
  `tests/`. Tests run against the installed package (`pip install -e .` / `uv sync`),
  never via `sys.path` manipulation or by running from the repo root.
- Every environment is a virtual environment. Never `pip install` into the system or
  Homebrew Python, and never `sudo pip`.
- Direct dependencies in `pyproject.toml` have lower bounds (and upper bounds only for
  a known break). Exact, hashed versions for every transitive dependency live in the
  committed lock file recorded in `project.md`, which CI installs from.
- A runnable program is a `[project.scripts]` entry point or a `__main__.py`
  (`python -m <package>`), not a loose script that imports from `src/` by path.
- No generated or environment files in git: `.venv/`, `__pycache__/`, `*.egg-info/`,
  `dist/`, `build/`, `.pytest_cache/`, `.mypy_cache/`.
- Raising the baseline is one change: bump `requires-python`, ruff `target-version`,
  mypy `python_version`, the CI interpreter matrix, and the lock file, then record an
  ADR. See **Version-gated features** in `style.md`.
- Optional but recommended: run ruff and the type checker through `pre-commit` with
  the hook versions pinned in `.pre-commit-config.yaml`, and the same checks again in
  CI.
