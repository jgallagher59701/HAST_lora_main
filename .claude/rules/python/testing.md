---
paths:
  - "tests/**"
  - "**/test_*.py"
  - "**/*_test.py"
  - "**/conftest.py"
  - "**/*.baseline"
---

# Python — testing (pytest)

- The test command recorded in `project.md` is the single command that runs every
  test. A test pytest doesn't collect doesn't exist; configure `testpaths` and
  `--strict-markers` in `pyproject.toml`.
- Unit tests live in `tests/`, use plain `assert` with pytest's introspection (not
  `unittest.TestCase`-style `assertEqual` in new code), fixtures over setup/teardown
  methods, and `@pytest.mark.parametrize` over loops in a test. Mocking
  (`unittest.mock`, `monkeypatch`) is for collaborators the test can't run for real —
  not for the code under test.
- **Baseline tests** — where the output is a text artifact (serialized response,
  generated metadata, CLI output) — compare actual output to a checked-in `*.baseline`
  file under `tests/`, fail on any difference, and print a unified diff
  (`difflib.unified_diff`). Baselines are read and written as UTF-8 with `\n` line
  endings. They change only through the one deliberate update mechanism recorded in
  `project.md`, which rewrites them instead of comparing. Never hand-edit a baseline.
  Update mode is off by default and never on in CI. Review `git diff` on baseline files
  like source code; a baseline change in a PR needs a reason.
- Tests that need files use pytest's `tmp_path`, never a fixed path or the working
  directory. Tests that start servers bind to port `0` and read back the port.
- Tests are deterministic and independent: no reliance on test order, wall-clock time
  (inject a fixed clock), network, the default locale/encoding/time zone, environment
  variables the test didn't set (`monkeypatch.setenv`), or module-level state left over
  from another test — so `pytest -n auto` (pytest-xdist) and random ordering are always
  safe. Fixed seeds only.
- New logic isn't done without a test. A bug fix isn't done without a regression test
  that fails before the fix and passes after.
- Coverage is measured with `coverage.py` / `pytest-cov` in CI, branch coverage on, with
  the gate recorded in `project.md`. A gate is a floor, not a goal; don't write tests
  that only execute lines.
- CI runs the suite on every interpreter in the matrix, including the baseline version
  — passing on the newest Python says nothing about the oldest.
- Warnings are errors in tests (`filterwarnings = ["error"]`), with specific
  third-party warnings ignored by name and a comment saying why. A
  `DeprecationWarning` today is a break on the next Python release.
