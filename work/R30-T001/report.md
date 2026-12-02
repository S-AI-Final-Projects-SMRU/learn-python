# Verification Report: R30-T001

- **Timestamp (UTC):** 2026-12-02T06:06:22.946135+00:00
- **Overall Verdict:** PASS
- **Target File:** `src/functions/test_function_default_arguments.py`

## Tool Versions & Command

- **`python3`:** `3.15.2` (`/opt/homebrew/opt/python@3.15/bin/python3.15`)
- **`pytest`:** `pytest 9.2.0`
- **Command Executed:** `/Library/Frameworks/Python.framework/Versions/3.14/bin/pytest -v --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmpe7azm8_g/junit.xml src/functions/test_function_default_arguments.py`
- **Exit Code:** `0`
- **Tests Executed:** `5` (failures=0, errors=0, skipped=0)
- **External I/O Mocking:** Not applicable (target module performs no external I/O).

## Baseline Contract

- **Public Inputs & Defaults:** Required positional-or-keyword `number`; optional positional-or-keyword `power` with immutable integer default `2`.
- **Return Values:** Returns `number ** power` (`int` for integer base and non-negative integer exponent; `float` for float operands or negative integer exponent; `0 ** 0 == 1`).
- **Observable Mutation:** None. `power_of` is pure, uses an immutable default `(2,)`, performs no in-place argument mutation, and maintains no module or call-to-call state.
- **External Dependencies / I/O:** None. Uses only Python's built-in `**` exponentiation operator and `assert` statements; no external libraries, file I/O, network access, or environment reads.

## Explicit Contract Checks

Passed `18/18` explicit checks.

| ID | Category | Inputs | Expected | Actual | Result |
| --- | --- | --- | --- | --- | --- |
| `anchor_default` | `source_anchor` | `power_of(3)` | `9` (`int`) | `9` (`int`) | PASS |
| `anchor_explicit_default` | `source_anchor` | `power_of(3, 2)` | `9` (`int`) | `9` (`int`) | PASS |
| `anchor_explicit_override` | `source_anchor` | `power_of(3, 3)` | `27` (`int`) | `27` (`int`) | PASS |
| `neighbor_base` | `derived_neighbor` | `power_of(4)` | `16` (`int`) | `16` (`int`) | PASS |
| `neighbor_exponent` | `derived_neighbor` | `power_of(3, 4)` | `81` (`int`) | `81` (`int`) | PASS |
| `ordinary_default` | `ordinary` | `power_of(5)` | `25` (`int`) | `25` (`int`) | PASS |
| `ordinary_positional` | `ordinary` | `power_of(2, 5)` | `32` (`int`) | `32` (`int`) | PASS |
| `ordinary_keyword` | `ordinary` | `power_of(number=5, power=3)` | `125` (`int`) | `125` (`int`) | PASS |
| `smallest_zero_default` | `smallest_supported` | `power_of(0)` | `0` (`int`) | `0` (`int`) | PASS |
| `smallest_zero_zero` | `smallest_supported` | `power_of(0, 0)` | `1` (`int`) | `1` (`int`) | PASS |
| `smallest_one_zero` | `smallest_supported` | `power_of(1, 0)` | `1` (`int`) | `1` (`int`) | PASS |
| `smallest_zero_one` | `smallest_supported` | `power_of(0, 1)` | `0` (`int`) | `0` (`int`) | PASS |
| `boundary_repeated_2_2` | `repeated_value_boundary` | `power_of(2, 2)` | `4` (`int`) | `4` (`int`) | PASS |
| `boundary_default_2` | `repeated_value_boundary` | `power_of(2)` | `4` (`int`) | `4` (`int`) | PASS |
| `boundary_repeated_1_1` | `repeated_value_boundary` | `power_of(1, 1)` | `1` (`int`) | `1` (`int`) | PASS |
| `boundary_negative_even` | `repeated_value_boundary` | `power_of(-2)` | `4` (`int`) | `4` (`int`) | PASS |
| `boundary_negative_odd` | `repeated_value_boundary` | `power_of(-2, 3)` | `-8` (`int`) | `-8` (`int`) | PASS |
| `mutation_isolation` | `mutation_check` | `defaults -> power_of(3), power_of(3,4), power_of(3) -> bindings & defaults` | `[[2], 9, 81, 9, 3, 4, [2]]` (`list`) | `[[2], 9, 81, 9, 3, 4, [2]]` (`list`) | PASS |
