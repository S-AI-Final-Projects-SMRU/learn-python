# Verification Report: R30-T008

- **Timestamp (UTC):** 2026-12-12T07:03:20.181396+00:00
- **Overall Verdict:** PASS
- **Target File:** `src/data_types/test_dictionaries.py`

## Tool Versions & Native Pytest Command

- **Runner `python3`:** `3.15.2` (`/opt/homebrew/opt/python@3.15/bin/python3.15`)
- **Target `python3`:** `3.14.7` (`/Library/Frameworks/Python.framework/Versions/3.14/bin/python3`)
- **`pytest`:** `pytest 9.2.0`
- **Command Executed:** `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3 -m pytest -v --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmpfg_q3i45/junit.xml src/data_types/test_dictionaries.py`
- **Exit Code:** `0`
- **Tests Executed:** `5` (failures=0, errors=0, skipped=0)
- **External I/O Mocking:** Imported only `src.data_types.test_dictionaries` in-process inside `block_external_io()` (patching `builtins.open`, `builtins.input`, `builtins.print`, `os.scandir`, `os.listdir`, `os.stat`, `os.lstat`, `os.getcwd`, and `socket.socket`).

## Baseline Contract

- **Target Symbol:** `test_dictionary() [line 24]`
- **Public Inputs:** Zero-parameter test function `()`. Internally constructs `fruits_dictionary` (`{'cherry': 'red', 'apple': 'green', 'banana': 'yellow'}` at #L27-L31), `dictionary_via_constructor` (#L61), `dictionary_via_expression` (#L69), and `dictionary_for_string_keys` (#L76).
- **Result:** Returns `None` after all assertions pass; raises `AssertionError` on mismatch, `KeyError` on missing-key subscript/delete (#L36-L38, #L57), or `TypeError` on unhashable keys (#L11-L15).
- **Mutation Behavior:** Local-only mutations inside `test_dictionary()` frame: updates `'apple'` to `'red'` (#L45), adds `'pineapple': 'yellow'` (#L48), and deletes `'pineapple'` (#L57) restoring key order `['cherry', 'apple', 'banana']`. No module globals, caller-owned objects, or persistent external state are mutated.
- **External Dependencies:** None. Zero imports in baseline; uses only built-in `dict`, `isinstance`, `in`/`not in`, subscript `[]`/`del`, `list`, `sorted`, and `assert` statements; zero file, network, clock, randomness, or stdin/stdout I/O.

## Named Source Branches Exercised

| Branch ID | Kind | Source Line(s) | Smallest Input | Expected Outcome |
| --- | --- | --- | --- | --- |
| `total_membership_absent_key` | `total_absent_result` | `#L41-L42` | `key='' (and baseline key='pineapple') on fruits_dictionary` | in -> False, not in -> True, .get(key) -> None (no exception) |
| `total_empty_dict_contract` | `total_empty_case` | `#L18` | `empty_dict={}, key=''` | len({}) == 0, list({}) == [], '' in {} is False, {}.get('') is None |
| `missing_key_subscript_lookup` | `raise_key_error` | `#L36-L38` | `key='' (and 'pineapple') on fruits_dictionary; key='' on {}` | raises KeyError(key); caller dict unchanged; valid lookup succeeds after |
| `missing_key_deletion` | `raise_key_error` | `#L57` | `del fruits_dictionary[''] and repeat del fruits_dictionary['pineapple']` | raises KeyError(key); caller dict unchanged; valid ops succeed after |
| `unhashable_list_key_rejection` | `reject_type_error` | `#L13-L15` | `bad_list=[] across [], in, .get, []=, del, and {k: 'x'}` | raises TypeError("unhashable type: 'list'"); dict & list unchanged |
| `unhashable_mutable_tuple_key_rejection` | `reject_type_error` | `#L12-L13` | `bad_tuple=([],) across [], in, .get, []=, del, and {k: 'x'}` | raises TypeError("unhashable type: 'list'"); dict & tuple unchanged |

## Explicit Contract, Absent-Result, Failure & Recovery Checks

Passed `39/39` checks.

| ID | Category | Inputs | Expected | Actual | Result |
| --- | --- | --- | --- | --- | --- |
| `flake8_style_and_newline` | `static_style` | `src/data_types/test_dictionaries.py` | `{'max_line_length': 100, 'offending_lines': [], 'trailing_whitespace_lines': [], 'ends_with_single_newline': True}` (`dict`) | `{'max_line_length': 100, 'offending_lines': [], 'trailing_whitespace_lines': [], 'ends_with_single_newline': True}` (`dict`) | PASS |
| `ast_interface_and_branches` | `static_ast` | `src/data_types/test_dictionaries.py` | `True` (`bool`) | `True` (`bool`) | PASS |
| `native_focused_pytest` | `pytest` | `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3 -m pytest -v --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmpfg_q3i45/junit.xml src/data_types/test_dictionaries.py` | `{'exit_code': 0, 'nonzero_tests': True, 'required_passed': True}` (`dict`) | `{'exit_code': 0, 'tests': 5, 'failures': 0, 'errors': 0, 'passed_names': ['test_dictionary', 'test_dictionary_anchors_and_neighboring_inputs', 'test_dictionary_missing_key_lookup_and_delete_failures', 'test_dictionary_total_absent_and_empty_branches', 'test_dictionary_unhashable_key_rejection']}` (`dict`) | PASS |
| `io_mock_guard_active` | `mock_guard` | `open('unmocked_io_probe.txt') inside block_external_io()` | `True` (`bool`) | `True` (`bool`) | PASS |
| `isolated_module_import` | `isolation` | `src.data_types.test_dictionaries` | `['src', 'src.data_types', 'src.data_types.test_dictionaries']` (`list`) | `['src', 'src.data_types', 'src.data_types.test_dictionaries']` (`list`) | PASS |
| `anchor_isinstance_dict` | `source_anchor` | `isinstance(fruits_dictionary, dict)` | `True` (`bool`) | `True` (`bool`) | PASS |
| `anchor_apple_green` | `source_anchor` | `fruits_dictionary['apple']` | `'green'` (`str`) | `'green'` (`str`) | PASS |
| `anchor_apple_oracle` | `source_anchor_oracle` | `independent_dict_query(ANCHOR_FRUIT_PAIRS, 'apple')` | `'green'` (`str`) | `'green'` (`str`) | PASS |
| `anchor_banana_yellow` | `source_anchor` | `fruits_dictionary['banana']` | `'yellow'` (`str`) | `'yellow'` (`str`) | PASS |
| `anchor_banana_oracle` | `source_anchor_oracle` | `independent_dict_query(ANCHOR_FRUIT_PAIRS, 'banana')` | `'yellow'` (`str`) | `'yellow'` (`str`) | PASS |
| `neighbor_cherry_red` | `derived_neighbor` | `fruits_dictionary['cherry']` | `'red'` (`str`) | `'red'` (`str`) | PASS |
| `neighbor_cherry_oracle` | `derived_neighbor_oracle` | `independent_dict_query(ANCHOR_FRUIT_PAIRS, 'cherry')` | `'red'` (`str`) | `'red'` (`str`) | PASS |
| `neighbor_stepped_date` | `derived_neighbor` | `dict(fruits_dictionary, date='brown')['date']` | `'brown'` (`str`) | `'brown'` (`str`) | PASS |
| `neighbor_stepped_date_oracle` | `derived_neighbor_oracle` | `independent_dict_query(neighbor_pairs, 'date')` | `'brown'` (`str`) | `'brown'` (`str`) | PASS |
| `neighbor_stepped_key_order` | `derived_neighbor` | `list(dict(fruits_dictionary, date='brown'))` | `['cherry', 'apple', 'banana', 'date']` (`list`) | `['cherry', 'apple', 'banana', 'date']` (`list`) | PASS |
| `neighbor_immutable_tuple_key` | `derived_neighbor` | `{(1,): 'one'}[(1,)]` | `'one'` (`str`) | `'one'` (`str`) | PASS |
| `absent_empty_str_in_fruits` | `total_absent_result` | `'' in fruits_dictionary` | `False` (`bool`) | `False` (`bool`) | PASS |
| `absent_pineapple_not_in_fruits` | `total_absent_result` | `'pineapple' not in fruits_dictionary` | `True` (`bool`) | `True` (`bool`) | PASS |
| `absent_empty_str_get_none` | `total_absent_result` | `fruits_dictionary.get('')` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `absent_pineapple_get_fallback` | `total_absent_result` | `fruits_dictionary.get('pineapple', 'missing')` | `'missing'` (`str`) | `'missing'` (`str`) | PASS |
| `empty_dict_len` | `total_empty_case` | `len({})` | `0` (`int`) | `0` (`int`) | PASS |
| `empty_dict_get_none` | `total_empty_case` | `{}.get('')` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `fail_subscript_empty_key` | `raise_key_error` | `caller_dict[''] (#L36-L38)` | `'KeyError("\'\'")'` (`str`) | `"KeyError: ''"` (`str`) | PASS |
| `fail_subscript_pineapple_key` | `raise_key_error` | `caller_dict['pineapple'] (#L36-L38)` | `'KeyError("\'pineapple\'")'` (`str`) | `"KeyError: 'pineapple'"` (`str`) | PASS |
| `fail_delete_empty_key` | `raise_key_error` | `del caller_dict[''] (#L57)` | `'KeyError("\'\'")'` (`str`) | `"KeyError: ''"` (`str`) | PASS |
| `fail_delete_pineapple_key` | `raise_key_error` | `del caller_dict['pineapple'] (#L57)` | `'KeyError("\'pineapple\'")'` (`str`) | `"KeyError: 'pineapple'"` (`str`) | PASS |
| `caller_state_after_key_errors` | `state_preservation` | `[id preserved, exact items, exact key order]` | `[True, [('cherry', 'red'), ('apple', 'green'), ('banana', 'yellow')], ['cherry', 'apple', 'banana']]` (`list`) | `[True, [('cherry', 'red'), ('apple', 'green'), ('banana', 'yellow')], ['cherry', 'apple', 'banana']]` (`list`) | PASS |
| `valid_lookup_after_key_errors` | `post_failure_recovery` | `caller_dict['apple'] after KeyError cases` | `'green'` (`str`) | `'green'` (`str`) | PASS |
| `fail_unhashable_list_subscript` | `reject_type_error` | `caller_dict[[]] (#L13-L15)` | `"TypeError('unhashable type')"` (`str`) | `"TypeError: cannot use 'list' as a dict key (unhashable type: 'list')"` (`str`) | PASS |
| `fail_unhashable_list_in` | `reject_type_error` | `[] in caller_dict (#L13-L15, #L41)` | `"TypeError('unhashable type')"` (`str`) | `"TypeError: cannot use 'list' as a dict key (unhashable type: 'list')"` (`str`) | PASS |
| `fail_unhashable_tuple_subscript` | `reject_type_error` | `caller_dict[([],)] (#L12-L13)` | `"TypeError('unhashable type')"` (`str`) | `"TypeError: cannot use 'tuple' as a dict key (unhashable type: 'list')"` (`str`) | PASS |
| `fail_unhashable_tuple_literal` | `reject_type_error` | `{([],): 'x'} (#L12-L13)` | `"TypeError('unhashable type')"` (`str`) | `"TypeError: cannot use 'tuple' as a dict key (unhashable type: 'list')"` (`str`) | PASS |
| `caller_state_after_type_errors` | `state_preservation` | `[dict id preserved, items, bad_list intact, bad_tuple intact]` | `[True, [('cherry', 'red'), ('apple', 'green'), ('banana', 'yellow')], True, True]` (`list`) | `[True, [('cherry', 'red'), ('apple', 'green'), ('banana', 'yellow')], True, True]` (`list`) | PASS |
| `valid_test_dictionary_after_failures` | `post_failure_recovery` | `test_dictionary() after all failure cases` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `module_fn_test_dictionary` | `module_tests_mocked_io` | `test_dictionary() inside block_external_io()` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `module_fn_test_dictionary_anchors_and_neighboring_inputs` | `module_tests_mocked_io` | `test_dictionary_anchors_and_neighboring_inputs() inside block_external_io()` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `module_fn_test_dictionary_total_absent_and_empty_branches` | `module_tests_mocked_io` | `test_dictionary_total_absent_and_empty_branches() inside block_external_io()` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `module_fn_test_dictionary_missing_key_lookup_and_delete_failures` | `module_tests_mocked_io` | `test_dictionary_missing_key_lookup_and_delete_failures() inside block_external_io()` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
| `module_fn_test_dictionary_unhashable_key_rejection` | `module_tests_mocked_io` | `test_dictionary_unhashable_key_rejection() inside block_external_io()` | `None` (`NoneType`) | `None` (`NoneType`) | PASS |
