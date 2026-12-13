# Verification Report: R30-T010

- **Timestamp (UTC):** 2026-12-13T12:42:22.600482+00:00
- **Overall Verdict:** PASS
- **Target File:** `src/control_flow/test_while.py`

## Tool Versions & Native Pytest Command

- **Runner `python3`:** `3.15.2` (`/opt/homebrew/opt/python@3.15/bin/python3.15`)
- **Target `python3`:** `3.14.7` (`/Library/Frameworks/Python.framework/Versions/3.14/bin/python3`)
- **`pytest`:** `pytest 9.2.0`
- **Command Executed:** `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3 -m pytest -v --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmpbhlxoi6r/junit.xml src/control_flow/test_while.py`
- **Exit Code:** `0`
- **Tests Executed:** `4` (failures=0, errors=0, skipped=0)
- **External I/O Mocking:** Imported only `src.control_flow.test_while` in-process inside `block_external_io()` (patching `builtins.open`, `builtins.input`, `builtins.print`, `os.scandir`, `os.listdir`, `os.stat`, `os.lstat`, `os.getcwd`, and `socket.socket`).

## Baseline Contract

- **Target Symbol:** `test_while_statement() [line 17]`
- **Public Inputs:** Zero-parameter test function `()`. Internally initializes `number = 2` (#L21), `power = 5` (#L22), and `result = 1` (#L24), then computes `2 ** 5` via `while power > 0:` (#L26-L28).
- **Result:** Returns `None` after asserting `assert result == 32` (#L31); raises `AssertionError` when `result != 32`.
- **Mutation Behavior:** Local-only frame rebinding: `result` iterates 1 -> 2 -> 4 -> 8 -> 16 -> 32 and `power` decrements 5 -> 4 -> 3 -> 2 -> 1 -> 0 while `number` stays 2. Zero module globals, caller-owned objects, or external state are mutated; repeated runs produce identical results.
- **External Dependencies:** None. Zero imports in baseline; uses only built-in `int` arithmetic (`*=`, `-=`), `while` comparison (`>`), and `assert` statements; zero file, network, clock, randomness, or stdio I/O.

## Temporary-Copy Mutant Detection Proofs

| Mutant ID | Category | Reduced Input | Expected | Mutant Actual | Named Assertion | Anchor Test | Pytest Exit |
| --- | --- | --- | ---: | ---: | --- | --- | ---: |
| `mutant_boundary_ge_zero` | `boundary_comparison` | `(2, 0)` | `1` | `2` | `regression_zero_exponent_boundary_base2` | FAIL | `1` |
| `mutant_boundary_gt_one` | `boundary_comparison` | `(2, 1)` | `2` | `1` | `regression_unit_exponent_boundary_base2` | FAIL | `1` |
| `mutant_accum_hardcoded_base_2` | `accumulation_hardcoded_base` | `(3, 1)` | `3` | `2` | `regression_non_two_base_accumulation_reduced` | PASS (evaded!) | `1` |
| `mutant_step_minus_two` | `accumulation_step_size` | `(2, 2)` | `4` | `2` | `regression_unit_step_decrement_even` | FAIL | `1` |
| `mutant_return_number` | `return_condition` | `(2, 0)` | `1` | `2` | `regression_zero_exponent_boundary_base2` | FAIL | `1` |

## Explicit Checks (Inputs, Expected vs Actual)

Passed `41/41` checks.

| ID | Category | Inputs | Expected | Actual | Result |
| --- | --- | --- | --- | --- | --- |
| `flake8_style_and_newline` | `static_style` | `src/control_flow/test_while.py` | `{'max_line_length': 100, 'offending_lines': [], 'trailing_whitespace_lines': [], 'ends_with_single_newline': True}` (`dict`) | `{'max_line_length': 100, 'offending_lines': [], 'trailing_whitespace_lines': [], 'ends_with_single_newline': True}` (`dict`) | PASS |
| `ast_interface_anchor_and_purity` | `static_ast` | `src/control_flow/test_while.py` | `True` (`bool`) | `True` (`bool`) | PASS |
| `native_focused_pytest` | `pytest` | `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3 -m pytest -v --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmpbhlxoi6r/junit.xml src/control_flow/test_while.py` | `{'exit_code': 0, 'nonzero_tests': True, 'required_passed': True}` (`dict`) | `{'exit_code': 0, 'tests': 4, 'failures': 0, 'errors': 0, 'passed_names': ['test_while_statement', 'test_while_statement_anchors_and_neighboring_inputs', 'test_while_statement_protected_conditions_regression', 'test_while_statement_repeatability_and_fresh_inputs']}` (`dict`) | PASS |
| `io_mock_guard_active` | `mock_guard` | `open('unmocked_io_probe.txt') inside block_external_io()` | `True` (`bool`) | `True` (`bool`) | PASS |
| `isolated_module_import` | `isolation` | `src.control_flow.test_while` | `['src', 'src.control_flow', 'src.control_flow.test_while']` (`list`) | `['src', 'src.control_flow', 'src.control_flow.test_while']` (`list`) | PASS |
| `anchor_2_5` | `source_anchor` | `while_power(2, 5)` | `32` (`int`) | `32` (`int`) | PASS |
| `anchor_2_5_oracle` | `source_anchor_oracle` | `independent_power_oracle(2, 5) & (2 ** 5)` | `[32, 32]` (`list`) | `[32, 32]` (`list`) | PASS |
| `neighbor_2_6_power_plus_1` | `derived_neighbor` | `while_power(2, 6)` | `64` (`int`) | `64` (`int`) | PASS |
| `neighbor_2_6_power_plus_1_oracle` | `derived_neighbor_oracle` | `independent_power_oracle(2, 6) & (2 ** 6)` | `[64, 64]` (`list`) | `[64, 64]` (`list`) | PASS |
| `neighbor_2_4_power_minus_1` | `derived_neighbor` | `while_power(2, 4)` | `16` (`int`) | `16` (`int`) | PASS |
| `neighbor_2_4_power_minus_1_oracle` | `derived_neighbor_oracle` | `independent_power_oracle(2, 4) & (2 ** 4)` | `[16, 16]` (`list`) | `[16, 16]` (`list`) | PASS |
| `neighbor_3_5_base_plus_1` | `derived_neighbor` | `while_power(3, 5)` | `243` (`int`) | `243` (`int`) | PASS |
| `neighbor_3_5_base_plus_1_oracle` | `derived_neighbor_oracle` | `independent_power_oracle(3, 5) & (3 ** 5)` | `[243, 243]` (`list`) | `[243, 243]` (`list`) | PASS |
| `neighbor_1_5_base_minus_1` | `derived_neighbor` | `while_power(1, 5)` | `1` (`int`) | `1` (`int`) | PASS |
| `neighbor_1_5_base_minus_1_oracle` | `derived_neighbor_oracle` | `independent_power_oracle(1, 5) & (1 ** 5)` | `[1, 1]` (`list`) | `[1, 1]` (`list`) | PASS |
| `regression_zero_exponent_boundary_base2` | `protected_regression` | `while_power(2, 0)` | `1` (`int`) | `1` (`int`) | PASS |
| `regression_zero_exponent_boundary_base0` | `protected_regression` | `while_power(0, 0)` | `1` (`int`) | `1` (`int`) | PASS |
| `regression_unit_exponent_boundary_base2` | `protected_regression` | `while_power(2, 1)` | `2` (`int`) | `2` (`int`) | PASS |
| `regression_non_two_base_accumulation_reduced` | `protected_regression` | `while_power(3, 1)` | `3` (`int`) | `3` (`int`) | PASS |
| `regression_unit_exponent_boundary_base0` | `protected_regression` | `while_power(0, 1)` | `0` (`int`) | `0` (`int`) | PASS |
| `regression_unit_step_decrement_even` | `protected_regression` | `while_power(2, 2)` | `4` (`int`) | `4` (`int`) | PASS |
| `regression_unit_step_decrement_signed` | `protected_regression` | `while_power(-2, 3)` | `-8` (`int`) | `-8` (`int`) | PASS |
| `regression_float_base` | `protected_regression` | `while_power(2.5, 2)` | `6.25` (`float`) | `6.25` (`float`) | PASS |
| `reject_negative_power` | `domain_rejection` | `while_power(2, -1)` | `'ValueError'` (`str`) | `'ValueError: power must be non-negative, got -1'` (`str`) | PASS |
| `reject_bool_base` | `domain_rejection` | `while_power(True, 2)` | `'TypeError'` (`str`) | `'TypeError: number must be an int or float (not bool), got bool'` (`str`) | PASS |
| `reject_bool_power` | `domain_rejection` | `while_power(2, True)` | `'TypeError'` (`str`) | `'TypeError: power must be an exact int (not bool), got bool'` (`str`) | PASS |
| `reject_float_power` | `domain_rejection` | `while_power(2, 1.5)` | `'TypeError'` (`str`) | `'TypeError: power must be an exact int (not bool), got float'` (`str`) | PASS |
| `repeat_test_while_statement_calls` | `repeatability` | `test_while_statement() x 2` | `[None, None]` (`list`) | `[None, None]` (`list`) | PASS |
| `fresh_equivalent_distinct_inputs` | `fresh_equivalence` | `while_power(float('2.5'), 2) vs while_power(float('5.0') / 2.0, 2)` | `[True, 6.25, 6.25]` (`list`) | `[True, 6.25, 6.25]` (`list`) | PASS |
| `module_globals_unchanged` | `mutation_isolation` | `sorted(module.__dict__.keys()) after repeated runs` | `('__builtins__', '__doc__', '__file__', '__loader__', '__name__', '__package__', '__spec__', '_assert_while_power_case', '_is_exact_value_and_type', '_validate_power_inputs', 'independent_power_oracle', 'test_while_statement', 'test_while_statement_anchors_and_neighboring_inputs', 'test_while_statement_protected_conditions_regression', 'test_while_statement_repeatability_and_fresh_inputs', 'while_power')` (`tuple`) | `('__builtins__', '__doc__', '__file__', '__loader__', '__name__', '__package__', '__spec__', '_assert_while_power_case', '_is_exact_value_and_type', '_validate_power_inputs', 'independent_power_oracle', 'test_while_statement', 'test_while_statement_anchors_and_neighboring_inputs', 'test_while_statement_protected_conditions_regression', 'test_while_statement_repeatability_and_fresh_inputs', 'while_power')` (`tuple`) | PASS |
| `module_fn_test_while_statement` | `module_tests_mocked_io` | `test_while_statement() inside block_external_io()` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `module_fn_test_while_statement_anchors_and_neighboring_inputs` | `module_tests_mocked_io` | `test_while_statement_anchors_and_neighboring_inputs() inside block_external_io()` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `module_fn_test_while_statement_protected_conditions_regression` | `module_tests_mocked_io` | `test_while_statement_protected_conditions_regression() inside block_external_io()` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `module_fn_test_while_statement_repeatability_and_fresh_inputs` | `module_tests_mocked_io` | `test_while_statement_repeatability_and_fresh_inputs() inside block_external_io()` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `mutation_mutant_boundary_ge_zero` | `mutation_detection` | `mutant_boundary_ge_zero input=(2, 0) assert=regression_zero_exponent_boundary_base2` | `{'original_passed': True, 'mutant_passed': False, 'mutant_output': 2, 'pytest_nonzero': True, 'regression_test_failed': True}` (`dict`) | `{'original_passed': True, 'mutant_passed': False, 'mutant_output': 2, 'pytest_nonzero': True, 'regression_test_failed': True}` (`dict`) | PASS |
| `mutation_mutant_boundary_gt_one` | `mutation_detection` | `mutant_boundary_gt_one input=(2, 1) assert=regression_unit_exponent_boundary_base2` | `{'original_passed': True, 'mutant_passed': False, 'mutant_output': 1, 'pytest_nonzero': True, 'regression_test_failed': True}` (`dict`) | `{'original_passed': True, 'mutant_passed': False, 'mutant_output': 1, 'pytest_nonzero': True, 'regression_test_failed': True}` (`dict`) | PASS |
| `mutation_mutant_accum_hardcoded_base_2` | `mutation_detection` | `mutant_accum_hardcoded_base_2 input=(3, 1) assert=regression_non_two_base_accumulation_reduced` | `{'original_passed': True, 'mutant_passed': False, 'mutant_output': 2, 'pytest_nonzero': True, 'regression_test_failed': True}` (`dict`) | `{'original_passed': True, 'mutant_passed': False, 'mutant_output': 2, 'pytest_nonzero': True, 'regression_test_failed': True}` (`dict`) | PASS |
| `mutation_mutant_step_minus_two` | `mutation_detection` | `mutant_step_minus_two input=(2, 2) assert=regression_unit_step_decrement_even` | `{'original_passed': True, 'mutant_passed': False, 'mutant_output': 2, 'pytest_nonzero': True, 'regression_test_failed': True}` (`dict`) | `{'original_passed': True, 'mutant_passed': False, 'mutant_output': 2, 'pytest_nonzero': True, 'regression_test_failed': True}` (`dict`) | PASS |
| `mutation_mutant_return_number` | `mutation_detection` | `mutant_return_number input=(2, 0) assert=regression_zero_exponent_boundary_base2` | `{'original_passed': True, 'mutant_passed': False, 'mutant_output': 2, 'pytest_nonzero': True, 'regression_test_failed': True}` (`dict`) | `{'original_passed': True, 'mutant_passed': False, 'mutant_output': 2, 'pytest_nonzero': True, 'regression_test_failed': True}` (`dict`) | PASS |
| `runner_failure_propagation_nonzero_exit` | `failure_propagation` | `python3 work/R30-T010/check.py --verify-only on mutated temp repo` | `True` (`bool`) | `True` (`bool`) | PASS |
| `temp_mutant_dir_cleaned_up` | `cleanup` | `TemporaryDirectory exited` | `True` (`bool`) | `True` (`bool`) | PASS |
