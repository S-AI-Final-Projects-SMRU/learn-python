# Verification Report: R30-T003

- **Timestamp (UTC):** 2026-12-06T09:42:54.363025+00:00
- **Overall Verdict:** PASS
- **Target File:** `src/operators/test_comparison.py`

## Tool Versions & Command

- **Runner `python3`:** `3.14.7` (`/Library/Frameworks/Python.framework/Versions/3.14/bin/python3`)
- **Pytest Python:** `3.14.7` (`/Library/Frameworks/Python.framework/Versions/3.14/bin/python3`, same_interpreter=True)
- **`pytest`:** `pytest 9.2.0` (pkg=9.2.0, py_pkg=None, mode=`direct`)
- **`flake8` local binary:** `not installed locally`
- **`pylint` local binary:** `not installed locally`
- **Command Executed:** `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3 -m pytest -v -p no:cacheprovider --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmptd1fa0m_/junit.xml src/operators/test_comparison.py`
- **Exit Code:** `0`
- **Tests Executed:** `4` (failures=0, errors=0, skipped=0)
- **External I/O Mocking:** In-process checks patch builtins.open, builtins.input, and builtins.print to raise AssertionError on any unexpected external I/O call.

## Environment Reproducibility

- **Status:** pytest imported cleanly without legacy py package conflicts.
- **Clean Python 3.14 Venv Setup:** `requirements.txt` pins `pytest==3.7.2` and `py==1.5.4` (for Python 3.6). Running `pip install -r requirements.txt` followed by `pip install -U pytest` leaves `py==1.5.4` installed, which shadows `pytest`'s `py.py` shim and causes `AttributeError: __spec__` in `apipkg` (even with `-p no:cacheprovider`). `check.py` automatically detects this and falls back to `pytest`'s bundled `purelib/py.py` shim; `pip uninstall -y py` also restores direct CLI `pytest`.

## Baseline Contract

- **Target Symbol:** `test_comparison_operators()`
- **Public Inputs & Domain:** Zero-parameter test function `()`. Internally binds `number = 5` and verifies Python's six binary comparison operators (`==`, `!=`, `>`, `<`, `>=`, `<=`) over integer pairs `(lhs, rhs)`: anchors `5 == 5`, `5 != 3`, `5 > 3` plus `5 < 8`, `5 >= 5`, `5 >= 4`, `5 <= 5`, `5 <= 6`.
- **Return Values:** `test_comparison_operators()` returns `None` once all 8 assertions pass; each individual binary comparison returns `bool` (`True` or `False`).
- **Observable Mutation:** None. Rebinds only local `number` to immutable `int` literal `5`, uses no mutable state or external variables, and yields identical results across repeated runs.
- **External Dependencies / I/O:** None. Zero imports in baseline; uses only built-in comparison operators and `assert`.

## Independent Reference Oracle

- **Method:** Integer difference trichotomy on `diff = lhs - rhs` using `is_zero = not bool(diff)` and `is_negative = str(diff).startswith('-')`, cross-checked against the 36-case reviewed explicit expected-result table.
- **Representative Anchor & Neighbor Calculation:**
  - Anchor `5 > 3`: `diff = 5 - 3 = 2` (`is_zero=False`, `is_negative=False`, `is_positive=True`) -> `True`.
  - Neighbor `6 == 5` (`number = 5 + 1`): `diff = 6 - 5 = 1` (`is_zero=False`) -> `False`.
  - Neighbor `6 > 3`: `diff = 6 - 3 = 3` (`is_positive=True`) -> `True`.

## Explicit Reference & Contract Checks

Passed `40/40` explicit checks.

| ID | Category | Inputs | Expected | Actual | Result |
| --- | --- | --- | --- | --- | --- |
| `source_anchors_ast_contract` | `source_contract` | `test_comparison_operators() AST anchors` | `True` (`bool`) | `True` (`bool`) | PASS |
| `target_repeat_run_and_purity` | `repeatability` | `test_comparison_operators() x2` | `[None, None, True]` (`list`) | `[None, None, True]` (`list`) | PASS |
| `reviewed_table_alignment` | `table_integrity` | `REVIEWED_COMPARISON_CASES == RUNNER_REVIEWED_CASES` | `36` (`int`) | `36` (`int`) | PASS |
| `anchor_eq_5_5` | `source_anchor` | `5 == 5` | `True` (`bool`) | `True` (`bool`) | PASS |
| `anchor_ne_5_3` | `source_anchor` | `5 != 3` | `True` (`bool`) | `True` (`bool`) | PASS |
| `anchor_gt_5_3` | `source_anchor` | `5 > 3` | `True` (`bool`) | `True` (`bool`) | PASS |
| `source_lt_5_8` | `source_assertion` | `5 < 8` | `True` (`bool`) | `True` (`bool`) | PASS |
| `source_ge_5_5` | `source_assertion` | `5 >= 5` | `True` (`bool`) | `True` (`bool`) | PASS |
| `source_ge_5_4` | `source_assertion` | `5 >= 4` | `True` (`bool`) | `True` (`bool`) | PASS |
| `source_le_5_5` | `source_assertion` | `5 <= 5` | `True` (`bool`) | `True` (`bool`) | PASS |
| `source_le_5_6` | `source_assertion` | `5 <= 6` | `True` (`bool`) | `True` (`bool`) | PASS |
| `neighbor_6_eq_5` | `derived_neighbor` | `6 == 5` | `False` (`bool`) | `False` (`bool`) | PASS |
| `neighbor_6_ne_3` | `derived_neighbor` | `6 != 3` | `True` (`bool`) | `True` (`bool`) | PASS |
| `neighbor_6_gt_3` | `derived_neighbor` | `6 > 3` | `True` (`bool`) | `True` (`bool`) | PASS |
| `neighbor_6_eq_6` | `derived_neighbor` | `6 == 6` | `True` (`bool`) | `True` (`bool`) | PASS |
| `neighbor_4_eq_5` | `derived_neighbor` | `4 == 5` | `False` (`bool`) | `False` (`bool`) | PASS |
| `neighbor_4_gt_3` | `derived_neighbor` | `4 > 3` | `True` (`bool`) | `True` (`bool`) | PASS |
| `neighbor_3_ne_3` | `derived_neighbor` | `3 != 3` | `False` (`bool`) | `False` (`bool`) | PASS |
| `neighbor_3_gt_3` | `derived_neighbor` | `3 > 3` | `False` (`bool`) | `False` (`bool`) | PASS |
| `small_eq_0_0` | `small_domain` | `0 == 0` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_eq_neg2_neg2` | `small_domain` | `-2 == -2` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_eq_neg1_1` | `small_domain` | `-1 == 1` | `False` (`bool`) | `False` (`bool`) | PASS |
| `small_ne_0_0` | `small_domain` | `0 != 0` | `False` (`bool`) | `False` (`bool`) | PASS |
| `small_ne_neg1_0` | `small_domain` | `-1 != 0` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_ne_5_6` | `small_domain` | `5 != 6` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_gt_5_5` | `small_domain` | `5 > 5` | `False` (`bool`) | `False` (`bool`) | PASS |
| `small_gt_3_5` | `small_domain` | `3 > 5` | `False` (`bool`) | `False` (`bool`) | PASS |
| `small_gt_0_neg1` | `small_domain` | `0 > -1` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_gt_neg1_neg5` | `small_domain` | `-1 > -5` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_lt_5_5` | `small_domain` | `5 < 5` | `False` (`bool`) | `False` (`bool`) | PASS |
| `small_lt_8_5` | `small_domain` | `8 < 5` | `False` (`bool`) | `False` (`bool`) | PASS |
| `small_lt_neg5_neg2` | `small_domain` | `-5 < -2` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_lt_0_1` | `small_domain` | `0 < 1` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_ge_4_5` | `small_domain` | `4 >= 5` | `False` (`bool`) | `False` (`bool`) | PASS |
| `small_ge_0_0` | `small_domain` | `0 >= 0` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_ge_neg2_neg5` | `small_domain` | `-2 >= -5` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_le_6_5` | `small_domain` | `6 <= 5` | `False` (`bool`) | `False` (`bool`) | PASS |
| `small_le_0_0` | `small_domain` | `0 <= 0` | `True` (`bool`) | `True` (`bool`) | PASS |
| `small_le_neg5_neg2` | `small_domain` | `-5 <= -2` | `True` (`bool`) | `True` (`bool`) | PASS |
| `fresh_equivalent_inputs_repeatability` | `repeatability` | `int('5'), 2+3, int('1005') vs 1000+5` | `[[True, True, True, False, True], [True, True, True, False, True], True]` (`list`) | `[[True, True, True, False, True], [True, True, True, False, True], True]` (`list`) | PASS |
