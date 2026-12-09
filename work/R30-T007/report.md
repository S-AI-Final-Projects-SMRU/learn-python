# Verification Report: R30-T007

- **Timestamp (UTC):** 2026-12-09T06:19:23.032761+00:00
- **Overall Verdict:** PASS
- **Target File:** `src/operators/test_bitwise.py`

## Tool Versions & Native Pytest Run

- **`python3` (runner):** `3.15.2` (`/opt/homebrew/opt/python@3.15/bin/python3.15`)
- **`pytest`:** `pytest 9.2.0` (Python `3.14.7` at `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3`)
- **Native Pytest Command:** `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3 -m pytest -v --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmpxz8edomv/junit.xml src/operators/test_bitwise.py`
- **Native Pytest Result:** exit=0, tests=1 (failures=0, errors=0, skipped=0)
- **Doctest Pytest Command:** `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3 -m pytest -v --doctest-modules --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmpib7u5hxn/junit.xml src/operators/test_bitwise.py`
- **Doctest Pytest Result:** exit=0, tests=2 (failures=0, errors=0, skipped=0)
- **Linters:** `flake8` installed=False, `pylint` installed=False (static `.flake8` max-line-length=100 check verified directly)

## Baseline Contract (Recorded Before Edits)

- **Target Symbol:** `test_bitwise_operators() [near line 9]`
- **Public Inputs:** Zero-parameter test function `()`. Internally uses integer anchor literals `5` (`0b0101`) and `3` (`0b0011`) for `&`, `|`, `^`/`^=`, unary `5` for `~`, and `(5, 1)` / `(5, 2)` for `>>` and `<<`.
- **Result:** Returns `None` after asserting all 8 bitwise checks (`5 & 3 == 1`, `5 | 3 == 7`, `~5 == -6`, `5 ^ 3 == 6`, `5 >> 1 == 2`, `5 >> 2 == 1`, `5 << 1 == 10`, `5 << 2 == 20`); raises `AssertionError` on any mismatch.
- **Mutation Behavior:** No module-global or external mutation. Inside the local frame, `number` is bound to `5` (`0b0101`) and then decisively rebound via `number ^= 3` to `6` (`0b0110`), which persists through the remaining shift checks until `test_bitwise_operators()` returns `None`.
- **External Dependencies:** None. Zero imports in baseline; uses only built-in integer bitwise operators and `assert` with no file, network, clock, randomness, or stdin/stdout I/O.

## Hand-Calculated Intermediate States vs Traced Execution

- **Decisive State Transition:** Local namespace starts empty `{}` across `&`, `|`, and `~` anchors, binds `number = 5` (`0b0101`), and transitions via `number ^= 3` (`0b0101 ^ 0b0011 -> 0b0110`) to `{'number': 6}`, which remains unchanged through all four shift assertions until returning `None`.

| Step | Statement | Expected Locals | Actual Locals |
| --- | --- | --- | --- |
| 1 | `assert 5 & 3 == 1  # 0b0001` | `{}` | `{}` |
| 2 | `assert 5 \| 3 == 7  # 0b0111` | `{}` | `{}` |
| 3 | `assert ~5 == -6` | `{}` | `{}` |
| 4 | `number = 5  # 0b0101` | `{}` | `{}` |
| 5 | `number ^= 3  # 0b0011` | `{'number': 5}` | `{'number': 5}` |
| 6 | `assert 5 ^ 3 == 6  # 0b0110` | `{'number': 6}` | `{'number': 6}` |
| 7 | `assert 5 >> 1 == 2  # 0b0010` | `{'number': 6}` | `{'number': 6}` |
| 8 | `assert 5 >> 2 == 1  # 0b0001` | `{'number': 6}` | `{'number': 6}` |
| 9 | `assert 5 << 1 == 10  # 0b1010` | `{'number': 6}` | `{'number': 6}` |
| 10 | `assert 5 << 2 == 20  # 0b10100` | `{'number': 6}` | `{'number': 6}` |
| 11 | `return:assert 5 << 2 == 20  # 0b10100` | `{'number': 6}` | `{'number': 6}` |

## Worked Example Displayed Output Assertions

| Expression | Expected Output | Actual Output |
| --- | --- | --- |
| `(f'{lhs:#06b}', f'{rhs:#06b}')` | `('0b0101', '0b0011')` | `('0b0101', '0b0011')` |
| `(lhs & rhs, f'{lhs & rhs:#06b}', lhs \| rhs, f'{lhs \| rhs:#06b}', ~lhs)` | `(1, '0b0001', 7, '0b0111', -6)` | `(1, '0b0001', 7, '0b0111', -6)` |
| `(number, f'{number:#06b}')` | `(6, '0b0110')` | `(6, '0b0110')` |
| `(neighbor & rhs, f'{neighbor & rhs:#06b}', neighbor \| rhs, ~neighbor)` | `(2, '0b0010', 7, -7)` | `(2, '0b0010', 7, -7)` |
| `repr(test_bitwise_operators())` | `'None'` | `'None'` |

## Explicit Expected-vs-Actual Checks

Passed `70/70` checks.

| ID | Category | Inputs | Expected | Actual | Result |
| --- | --- | --- | --- | --- | --- |
| `native_pytest_focused` | `native_pytest` | `src/operators/test_bitwise.py` | `{'exit_code': 0, 'tests': 1, 'failures': 0, 'errors': 0, 'skipped': 0}` (`dict`) | `{'exit_code': 0, 'tests': 1, 'failures': 0, 'errors': 0, 'skipped': 0}` (`dict`) | PASS |
| `native_pytest_doctest_modules` | `native_pytest` | `--doctest-modules src/operators/test_bitwise.py` | `{'exit_code': 0, 'tests': 2, 'failures': 0, 'errors': 0, 'skipped': 0}` (`dict`) | `{'exit_code': 0, 'tests': 2, 'failures': 0, 'errors': 0, 'skipped': 0}` (`dict`) | PASS |
| `flake8_style_contract` | `static_style` | `src/operators/test_bitwise.py` | `{'max_line_length': 100, 'offending_lines': [], 'trailing_whitespace_lines': [], 'ends_with_single_newline': True}` (`dict`) | `{'max_line_length': 100, 'offending_lines': [], 'trailing_whitespace_lines': [], 'ends_with_single_newline': True}` (`dict`) | PASS |
| `ast_and_doc_contract` | `static_ast` | `src/operators/test_bitwise.py` | `True` (`bool`) | `True` (`bool`) | PASS |
| `isolated_module_import` | `isolation` | `src.operators.test_bitwise` | `True` (`bool`) | `True` (`bool`) | PASS |
| `external_io_mock_guard` | `mock_guard` | `builtins.open inside block_external_io()` | `True` (`bool`) | `True` (`bool`) | PASS |
| `target_repeatability_mocked_io` | `repeatability` | `test_bitwise_operators() x2` | `[None, None]` (`list`) | `[None, None]` (`list`) | PASS |
| `hand_vs_traced_execution` | `execution_trace` | `sys.settrace(test_bitwise_operators)` | `True` (`bool`) | `True` (`bool`) | PASS |
| `doctest_examples_strict_mocked_io` | `documentation_example` | `compile/exec doctest examples inside block_external_io()` | `5` (`int`) | `5` (`int`) | PASS |
| `anchor_and_5_3` | `source_anchor` | `5 & 3` | `1` (`int`) | `1` (`int`) | PASS |
| `anchor_and_5_3_oracle` | `source_anchor_oracle` | `5 & 3` | `1` (`int`) | `1` (`int`) | PASS |
| `anchor_or_5_3` | `source_anchor` | `5 \| 3` | `7` (`int`) | `7` (`int`) | PASS |
| `anchor_or_5_3_oracle` | `source_anchor_oracle` | `5 \| 3` | `7` (`int`) | `7` (`int`) | PASS |
| `anchor_not_5` | `source_anchor` | `~5` | `-6` (`int`) | `-6` (`int`) | PASS |
| `anchor_not_5_oracle` | `source_anchor_oracle` | `~5` | `-6` (`int`) | `-6` (`int`) | PASS |
| `source_xor_5_3` | `source_assertion` | `5 ^ 3` | `6` (`int`) | `6` (`int`) | PASS |
| `source_xor_5_3_oracle` | `source_assertion_oracle` | `5 ^ 3` | `6` (`int`) | `6` (`int`) | PASS |
| `source_rshift_5_1` | `source_assertion` | `5 >> 1` | `2` (`int`) | `2` (`int`) | PASS |
| `source_rshift_5_1_oracle` | `source_assertion_oracle` | `5 >> 1` | `2` (`int`) | `2` (`int`) | PASS |
| `source_rshift_5_2` | `source_assertion` | `5 >> 2` | `1` (`int`) | `1` (`int`) | PASS |
| `source_rshift_5_2_oracle` | `source_assertion_oracle` | `5 >> 2` | `1` (`int`) | `1` (`int`) | PASS |
| `source_lshift_5_1` | `source_assertion` | `5 << 1` | `10` (`int`) | `10` (`int`) | PASS |
| `source_lshift_5_1_oracle` | `source_assertion_oracle` | `5 << 1` | `10` (`int`) | `10` (`int`) | PASS |
| `source_lshift_5_2` | `source_assertion` | `5 << 2` | `20` (`int`) | `20` (`int`) | PASS |
| `source_lshift_5_2_oracle` | `source_assertion_oracle` | `5 << 2` | `20` (`int`) | `20` (`int`) | PASS |
| `neighbor_and_6_3` | `derived_neighbor` | `6 & 3` | `2` (`int`) | `2` (`int`) | PASS |
| `neighbor_and_6_3_oracle` | `derived_neighbor_oracle` | `6 & 3` | `2` (`int`) | `2` (`int`) | PASS |
| `neighbor_or_6_3` | `derived_neighbor` | `6 \| 3` | `7` (`int`) | `7` (`int`) | PASS |
| `neighbor_or_6_3_oracle` | `derived_neighbor_oracle` | `6 \| 3` | `7` (`int`) | `7` (`int`) | PASS |
| `neighbor_not_6` | `derived_neighbor` | `~6` | `-7` (`int`) | `-7` (`int`) | PASS |
| `neighbor_not_6_oracle` | `derived_neighbor_oracle` | `~6` | `-7` (`int`) | `-7` (`int`) | PASS |
| `neighbor_xor_6_3` | `derived_neighbor` | `6 ^ 3` | `5` (`int`) | `5` (`int`) | PASS |
| `neighbor_xor_6_3_oracle` | `derived_neighbor_oracle` | `6 ^ 3` | `5` (`int`) | `5` (`int`) | PASS |
| `neighbor_rshift_6_1` | `derived_neighbor` | `6 >> 1` | `3` (`int`) | `3` (`int`) | PASS |
| `neighbor_rshift_6_1_oracle` | `derived_neighbor_oracle` | `6 >> 1` | `3` (`int`) | `3` (`int`) | PASS |
| `neighbor_rshift_6_2` | `derived_neighbor` | `6 >> 2` | `1` (`int`) | `1` (`int`) | PASS |
| `neighbor_rshift_6_2_oracle` | `derived_neighbor_oracle` | `6 >> 2` | `1` (`int`) | `1` (`int`) | PASS |
| `neighbor_lshift_6_1` | `derived_neighbor` | `6 << 1` | `12` (`int`) | `12` (`int`) | PASS |
| `neighbor_lshift_6_1_oracle` | `derived_neighbor_oracle` | `6 << 1` | `12` (`int`) | `12` (`int`) | PASS |
| `neighbor_lshift_6_2` | `derived_neighbor` | `6 << 2` | `24` (`int`) | `24` (`int`) | PASS |
| `neighbor_lshift_6_2_oracle` | `derived_neighbor_oracle` | `6 << 2` | `24` (`int`) | `24` (`int`) | PASS |
| `adjacent_and_4_3` | `boundary_adjacent` | `4 & 3` | `0` (`int`) | `0` (`int`) | PASS |
| `adjacent_and_4_3_oracle` | `boundary_adjacent_oracle` | `4 & 3` | `0` (`int`) | `0` (`int`) | PASS |
| `adjacent_or_4_3` | `boundary_adjacent` | `4 \| 3` | `7` (`int`) | `7` (`int`) | PASS |
| `adjacent_or_4_3_oracle` | `boundary_adjacent_oracle` | `4 \| 3` | `7` (`int`) | `7` (`int`) | PASS |
| `adjacent_not_4` | `boundary_adjacent` | `~4` | `-5` (`int`) | `-5` (`int`) | PASS |
| `adjacent_not_4_oracle` | `boundary_adjacent_oracle` | `~4` | `-5` (`int`) | `-5` (`int`) | PASS |
| `adjacent_and_5_2` | `boundary_adjacent` | `5 & 2` | `0` (`int`) | `0` (`int`) | PASS |
| `adjacent_and_5_2_oracle` | `boundary_adjacent_oracle` | `5 & 2` | `0` (`int`) | `0` (`int`) | PASS |
| `zero_and_0_0` | `boundary_zero` | `0 & 0` | `0` (`int`) | `0` (`int`) | PASS |
| `zero_and_0_0_oracle` | `boundary_zero_oracle` | `0 & 0` | `0` (`int`) | `0` (`int`) | PASS |
| `zero_or_0_0` | `boundary_zero` | `0 \| 0` | `0` (`int`) | `0` (`int`) | PASS |
| `zero_or_0_0_oracle` | `boundary_zero_oracle` | `0 \| 0` | `0` (`int`) | `0` (`int`) | PASS |
| `zero_not_0` | `boundary_zero` | `~0` | `-1` (`int`) | `-1` (`int`) | PASS |
| `zero_not_0_oracle` | `boundary_zero_oracle` | `~0` | `-1` (`int`) | `-1` (`int`) | PASS |
| `zero_xor_0_0` | `boundary_zero` | `0 ^ 0` | `0` (`int`) | `0` (`int`) | PASS |
| `zero_xor_0_0_oracle` | `boundary_zero_oracle` | `0 ^ 0` | `0` (`int`) | `0` (`int`) | PASS |
| `neg_and_neg6_3` | `boundary_negative` | `-6 & 3` | `2` (`int`) | `2` (`int`) | PASS |
| `neg_and_neg6_3_oracle` | `boundary_negative_oracle` | `-6 & 3` | `2` (`int`) | `2` (`int`) | PASS |
| `neg_or_neg6_3` | `boundary_negative` | `-6 \| 3` | `-5` (`int`) | `-5` (`int`) | PASS |
| `neg_or_neg6_3_oracle` | `boundary_negative_oracle` | `-6 \| 3` | `-5` (`int`) | `-5` (`int`) | PASS |
| `neg_not_neg6` | `boundary_negative` | `~-6` | `5` (`int`) | `5` (`int`) | PASS |
| `neg_not_neg6_oracle` | `boundary_negative_oracle` | `~-6` | `5` (`int`) | `5` (`int`) | PASS |
| `neg_xor_neg6_3` | `boundary_negative` | `-6 ^ 3` | `-7` (`int`) | `-7` (`int`) | PASS |
| `neg_xor_neg6_3_oracle` | `boundary_negative_oracle` | `-6 ^ 3` | `-7` (`int`) | `-7` (`int`) | PASS |
| `neg_rshift_neg6_1` | `boundary_negative` | `-6 >> 1` | `-3` (`int`) | `-3` (`int`) | PASS |
| `neg_rshift_neg6_1_oracle` | `boundary_negative_oracle` | `-6 >> 1` | `-3` (`int`) | `-3` (`int`) | PASS |
| `neg_lshift_neg6_1` | `boundary_negative` | `-6 << 1` | `-12` (`int`) | `-12` (`int`) | PASS |
| `neg_lshift_neg6_1_oracle` | `boundary_negative_oracle` | `-6 << 1` | `-12` (`int`) | `-12` (`int`) | PASS |
| `doctest_worked_example_output` | `documentation_example` | `doctest.DocTestRunner(test_bitwise_operators.__doc__)` | `5` (`int`) | `5` (`int`) | PASS |
