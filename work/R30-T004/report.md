# Verification Report: R30-T004

- **Timestamp (UTC):** 2026-12-07T09:49:43.385898+00:00
- **Overall Verdict:** PASS
- **Target File:** `src/getting_started/test_variables.py`

## Summary & Tool Versions

- **`python3` (runner):** `3.15.2` (`/opt/homebrew/opt/python@3.15/bin/python3.15`)
- **`pytest`:** `pytest 9.2.0`
- **Pytest Shebang Python:** `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3` (`Python 3.14.7`)
- **`purelib/py.py` Shim Used:** `False`
- **Command Executed:** `/Library/Frameworks/Python.framework/Versions/3.14/bin/pytest -v -p no:cacheprovider --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmpyv86hppq/junit.xml src/getting_started/test_variables.py`
- **Exit Code:** `0`
- **Tests Executed:** `4` (failures=0, errors=0, skipped=0)
- **External I/O Mocking:** In-process builtins.open, builtins.input, and builtins.print patched to raise AssertionError during module import and contract execution.

## Baseline Contract

- **Target Symbols:** `test_variables(), evaluate_variable_bindings(integer_value, string_value, initial_dynamic_value, rebound_dynamic_value)`
- **Public Inputs & Defaults:** test_variables() takes zero parameters (); evaluate_variable_bindings takes 4 required positional-or-keyword parameters: exact int integer_value, str string_value, exact int initial_dynamic_value, and str rebound_dynamic_value (booleans rejected).
- **Return Values:** test_variables() returns None after asserting anchor bindings, dynamic int->str rebinding, and contract agreement with evaluate_variable_bindings. evaluate_variable_bindings(...) returns a 10-key summary dict recording bound values, exact type names, type_changed=True, and siblings_preserved=True.
- **Observable Mutation:** Local-only rebinding inside function scope. Rebinding variable_with_changed_type leaves sibling bindings (integer_variable, string_variable) and module globals untouched; repeated calls and distinct equivalent inputs yield identical results.
- **External Dependencies / I/O:** None. Uses only Python built-in bindings/types and stdlib random.Random(seed) for deterministic property generation; zero file I/O, input(), print(), or network access.

## Representative Anchor & Neighbor Math

- **Source Anchor (`anchor_source`):** `(5, 'John', 4, 'Sally')` -> binds `integer_variable = 5` (`int`), `string_variable = 'John'` (`str`), binds `variable_with_changed_type = 4` (`int`), then dynamically rebinds to `'Sally'` (`str`) so `type_changed == True`.
- **Neighbor Step All (`neighbor_step_all`):** `(6, 'Jane', 5, 'Sam')` -> increments both integers (`5->6`, `4->5`) and substitutes neighbor strings (`'Jane'`, `'Sam'`), preserving `int -> str` rebinding (`type_changed == True`).
- **Neighbor Step Int (`neighbor_step_int`):** `(6, 'John', 4, 'Sally')` -> perturbs only `integer_value` (`5->6`), confirming independent binding slots.
- **Small Readable (`small_readable`):** `(1, 'Ada', 2, 'Bob')` -> minimal positive pair confirming distinct values and `int -> str` rebinding.
- **Small Collision (`small_collision_values`):** `(4, 'Sally', 4, 'Sally')` -> matching initial/rebound values across sibling slots confirm rebinding `variable_with_changed_type` leaves `integer_variable` and `string_variable` intact.
- **Small Boundary Empty (`small_boundary_empty`):** `(0, '', 0, '')` -> zero integers and empty strings confirm truthiness-independent handling (`0` is not confused with `False`; empty `str` remains `'str'`).

## Explicit Contract Checks

Passed `19/19` explicit checks.

| ID | Category | Inputs | Expected | Actual | Result |
| --- | --- | --- | --- | --- | --- |
| `flake8_line_length` | `static_style` | `src/getting_started/test_variables.py (519 lines, max=95)` | `{'max_allowed_limit': 100, 'offending_lines': []}` (`dict`) | `{'max_allowed_limit': 100, 'offending_lines': []}` (`dict`) | PASS |
| `ast_anchor_contract` | `static_ast` | `ast.parse(src/getting_started/test_variables.py)` | `{'verified': True}` (`dict`) | `{'verified': True}` (`dict`) | PASS |
| `isolated_import_and_io_guard` | `isolation` | `spec_from_file_location(src/getting_started/test_variables.py)` | `{'new_src_modules': [], 'io_calls_blocked': True}` (`dict`) | `{'new_src_modules': [], 'io_calls_blocked': True}` (`dict`) | PASS |
| `reviewed_cases_catalog` | `contract_catalog` | `REVIEWED_VARIABLE_CASES` | `[('anchor_source', 'source_anchor', (5, 'John', 4, 'Sally')), ('neighbor_step_all', 'derived_neighbor', (6, 'Jane', 5, 'Sam')), ('neighbor_step_int', 'derived_neighbor', (6, 'John', 4, 'Sally')), ('small_readable', 'small_domain', (1, 'Ada', 2, 'Bob')), ('small_collision_values', 'small_domain', (4, 'Sally', 4, 'Sally')), ('small_boundary_empty', 'small_domain', (0, '', 0, ''))]` (`list`) | `[('anchor_source', 'source_anchor', (5, 'John', 4, 'Sally')), ('neighbor_step_all', 'derived_neighbor', (6, 'Jane', 5, 'Sam')), ('neighbor_step_int', 'derived_neighbor', (6, 'John', 4, 'Sally')), ('small_readable', 'small_domain', (1, 'Ada', 2, 'Bob')), ('small_collision_values', 'small_domain', (4, 'Sally', 4, 'Sally')), ('small_boundary_empty', 'small_domain', (0, '', 0, ''))]` (`list`) | PASS |
| `anchor_source` | `source_anchor` | `evaluate_variable_bindings(5, 'John', 4, 'Sally')` | `{'integer_variable': 5, 'integer_type': 'int', 'string_variable': 'John', 'string_type': 'str', 'initial_dynamic_value': 4, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | `{'integer_variable': 5, 'integer_type': 'int', 'string_variable': 'John', 'string_type': 'str', 'initial_dynamic_value': 4, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | PASS |
| `neighbor_step_all` | `derived_neighbor` | `evaluate_variable_bindings(6, 'Jane', 5, 'Sam')` | `{'integer_variable': 6, 'integer_type': 'int', 'string_variable': 'Jane', 'string_type': 'str', 'initial_dynamic_value': 5, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sam', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | `{'integer_variable': 6, 'integer_type': 'int', 'string_variable': 'Jane', 'string_type': 'str', 'initial_dynamic_value': 5, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sam', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | PASS |
| `neighbor_step_int` | `derived_neighbor` | `evaluate_variable_bindings(6, 'John', 4, 'Sally')` | `{'integer_variable': 6, 'integer_type': 'int', 'string_variable': 'John', 'string_type': 'str', 'initial_dynamic_value': 4, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | `{'integer_variable': 6, 'integer_type': 'int', 'string_variable': 'John', 'string_type': 'str', 'initial_dynamic_value': 4, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | PASS |
| `small_readable` | `small_domain` | `evaluate_variable_bindings(1, 'Ada', 2, 'Bob')` | `{'integer_variable': 1, 'integer_type': 'int', 'string_variable': 'Ada', 'string_type': 'str', 'initial_dynamic_value': 2, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Bob', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | `{'integer_variable': 1, 'integer_type': 'int', 'string_variable': 'Ada', 'string_type': 'str', 'initial_dynamic_value': 2, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Bob', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | PASS |
| `small_collision_values` | `small_domain` | `evaluate_variable_bindings(4, 'Sally', 4, 'Sally')` | `{'integer_variable': 4, 'integer_type': 'int', 'string_variable': 'Sally', 'string_type': 'str', 'initial_dynamic_value': 4, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | `{'integer_variable': 4, 'integer_type': 'int', 'string_variable': 'Sally', 'string_type': 'str', 'initial_dynamic_value': 4, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | PASS |
| `small_boundary_empty` | `small_domain` | `evaluate_variable_bindings(0, '', 0, '')` | `{'integer_variable': 0, 'integer_type': 'int', 'string_variable': '', 'string_type': 'str', 'initial_dynamic_value': 0, 'initial_dynamic_type': 'int', 'variable_with_changed_type': '', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | `{'integer_variable': 0, 'integer_type': 'int', 'string_variable': '', 'string_type': 'str', 'initial_dynamic_value': 0, 'initial_dynamic_type': 'int', 'variable_with_changed_type': '', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | PASS |
| `type_guard_bool_int_arg` | `type_validation` | `evaluate_variable_bindings(True, 'John', 4, 'Sally')` | `'TypeError'` (`str`) | `'TypeError'` (`str`) | PASS |
| `type_guard_bool_dyn_arg` | `type_validation` | `evaluate_variable_bindings(5, 'John', False, 'Sally')` | `'TypeError'` (`str`) | `'TypeError'` (`str`) | PASS |
| `type_guard_int_for_str_arg` | `type_validation` | `evaluate_variable_bindings(5, 123, 4, 'Sally')` | `'TypeError'` (`str`) | `'TypeError'` (`str`) | PASS |
| `type_guard_int_for_rebound_arg` | `type_validation` | `evaluate_variable_bindings(5, 'John', 4, 99)` | `'TypeError'` (`str`) | `'TypeError'` (`str`) | PASS |
| `repeated_test_variables_isolation` | `repeatability_and_mutation` | `test_variables(); test_variables()` | `{'first_is_none': True, 'second_is_none': True, 'globals_unchanged': True}` (`dict`) | `{'first_is_none': True, 'second_is_none': True, 'globals_unchanged': True}` (`dict`) | PASS |
| `fresh_equivalent_anchor_inputs` | `fresh_input_equivalence` | `(5, 'John', 4, 'Sally') vs (5, 'John', 4, 'Sally')` | `{'integer_variable': 5, 'integer_type': 'int', 'string_variable': 'John', 'string_type': 'str', 'initial_dynamic_value': 4, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | `{'integer_variable': 5, 'integer_type': 'int', 'string_variable': 'John', 'string_type': 'str', 'initial_dynamic_value': 4, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | PASS |
| `fresh_equivalent_mid_inputs` | `fresh_input_equivalence` | `(1005, 'John', 1004, 'Sally') vs (1005, 'John', 1004, 'Sally')` | `{'integer_variable': 1005, 'integer_type': 'int', 'string_variable': 'John', 'string_type': 'str', 'initial_dynamic_value': 1004, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | `{'integer_variable': 1005, 'integer_type': 'int', 'string_variable': 'John', 'string_type': 'str', 'initial_dynamic_value': 1004, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | PASS |
| `fresh_equivalent_large_non_interned_inputs` | `fresh_input_equivalence` | `(100005, 'John 4', 100004, 'Sally 4') vs (100005, 'John 4', 100004, 'Sally 4')` | `{'integer_variable': 100005, 'integer_type': 'int', 'string_variable': 'John 4', 'string_type': 'str', 'initial_dynamic_value': 100004, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally 4', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | `{'integer_variable': 100005, 'integer_type': 'int', 'string_variable': 'John 4', 'string_type': 'str', 'initial_dynamic_value': 100004, 'initial_dynamic_type': 'int', 'variable_with_changed_type': 'Sally 4', 'rebound_type': 'str', 'type_changed': True, 'siblings_preserved': True}` (`dict`) | PASS |
| `property_bounded_120_cases` | `property_testing` | `generate_bounded_variable_cases(seed=3004, count=120)` | `{'fixed_seed': 3004, 'property_case_count': 120, 'generated_len': 120, 'deterministic': True, 'passed_count': 120, 'domain_violations': 0, 'oracle_mismatches': 0}` (`dict`) | `{'fixed_seed': 3004, 'property_case_count': 120, 'generated_len': 120, 'deterministic': True, 'passed_count': 120, 'domain_violations': 0, 'oracle_mismatches': 0}` (`dict`) | PASS |

## Property Testing Summary

- **Generator:** `generate_bounded_variable_cases(seed=3004, count=120)`
- **Input Domain:** exact `int` in `[-100, 100]` (booleans excluded); printable ASCII `str` (letters, digits, space, underscore) of length `0..16`.
- **Oracle Agreement:** `120/120` generated cases matched the independent runner-side oracle with zero domain violations.

| Case # | Inputs `(int, str, init_dyn, rebound_dyn)` | `type_changed` | Result |
| --- | --- | --- | --- |
| `0` | `(26, 'AkdjeTfqZ_pRbSe', 91, 'URmJwVRs')` | `True` | PASS |
| `1` | `(78, '8', 90, '')` | `True` | PASS |
| `2` | `(99, 'K7', -76, 'XSy')` | `True` | PASS |
| `3` | `(-5, 'w4KIkhl2M9Zj5Khk', 50, 'H')` | `True` | PASS |
| `4` | `(-43, '8L1m6V71W', 65, 'FRpVZ90dgG')` | `True` | PASS |

## Ready-to-Use Pull Request

- **Target Repository:** `S-AI-Final-Projects-SMRU/learn-python`
- **Base Branch:** `master`
- **PR Title:** `R30-T004: verify variable bindings, dynamic rebinding, and contract tests for test_variables`
- **PR Description:**

```markdown
Resolves #4

### Summary
Preserves `test_variables()` (`()`) and its exact source anchors while adding parameterized variable-binding verification (`evaluate_variable_bindings`), an independent contract oracle, reviewed anchor/neighbor/boundary cases, repeatability checks, and 120 seeded bounded property tests (`seed=3004`).

### Why the Property Is Meaningful
- **Direct coupling to `test_variables()`:** `test_variables()` preserves its zero-arg `()` signature and exact source anchors while directly invoking `evaluate_variable_bindings(integer_variable, string_variable, 4, variable_with_changed_type)` and asserting agreement.
- **Two-phase sibling non-interference:** Even when sibling variables share values with the dynamically rebound variable (e.g. `(4, 'Sally', 4, 'Sally')` or `(0, '', 0, '')`), rebinding `variable_with_changed_type` from `int` to `str` preserves `integer_variable` and `string_variable` (`siblings_preserved is True`).
- **Exact `int` vs `bool` and fresh-object checks:** Enforces `not isinstance(v, bool)` for integers, verifies local-only scope (`globals()` unchanged), and proves repeated runs with fresh non-interned objects produce identical snapshots.
- **Verification evidence:** Focused pytest (`-p no:cacheprovider`), AST and `.flake8` (`<= 100` chars) checks, I/O-isolated single-module execution, `120/120` seeded property cases, and isolated temporary-copy mutation breakage logs in `work/R30-T004/mutation_proof.txt`.
```
