# Verification Report: R30-T005

- **Timestamp (UTC):** 2026-12-08T05:00:57.189983+00:00
- **Overall Verdict:** PASS
- **Target File:** `src/standard_libraries/test_glob.py`

## Tool Versions & Command

- **`python3` (runner):** `3.15.2` (`/opt/homebrew/opt/python@3.15/bin/python3.15`)
- **`pytest`:** `pytest 9.2.0` (Python `3.14.7` at `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3`)
- **Command Executed:** `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3 -m pytest -v -p no:cacheprovider --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmp2x2hesky/junit.xml src/standard_libraries/test_glob.py`
- **Exit Code:** `0`
- **Tests Executed:** `5` (failures=0, errors=0, skipped=0)
- **External I/O Mocking:** Only `src/standard_libraries/test_glob.py` imported in-process; `builtins.open`, `builtins.input`, `builtins.print`, `os.scandir`, `os.listdir`, `os.stat`, `os.lstat`, `os.getcwd`, and `socket.socket` patched to fail on unmocked calls while `glob.glob` / `glob_fn` ran against controlled in-memory state.

## Baseline Contract & Observable Dependencies

- **Baseline / Updated Symbol:** `test_glob() [near line 11]` -> `test_glob(glob_fn=None)`
- **Public Inputs & Defaults:** Baseline `test_glob()` accepted zero parameters `()` and hardcoded the relative wildcard pattern `'src/standard_libraries/glob_files/*.txt'`. Updated `test_glob(glob_fn=None)` preserves zero-argument callers via default `glob_fn=None` while allowing explicit dependency injection of a `glob`-compatible callable.
- **Return Values:** `test_glob(...)` returns `None` once the sorted glob assertion passes and raises `AssertionError` on mismatch. Underlying `glob.glob(pattern)` returns `list[str]` of matched pathnames in filesystem entry order, normalized via `sorted(...)`.
- **Mutation Behavior:** Does not mutate module globals, caller arguments, or disk files. However, baseline `test_glob()` is NOT pure because its result depends on mutable external filesystem directory state and current working directory (`os.getcwd()`).
- **Observable Dependencies:** 1) Standard library `glob` module (`glob.glob`); 2) OS filesystem directory traversal/stat I/O (`os.scandir`, `os.listdir`, `os.stat`, `os.lstat`) and process working directory (`os.getcwd()`) for the relative path `'src/standard_libraries/glob_files/*.txt'`. No network access, no real user account, no GUI interaction, no wall-clock time, and no randomness.

## Explicit Contract, Neighbor, and Isolation Checks

Passed `14/14` explicit checks.

| ID | Category | Inputs | Expected | Actual | Result |
| --- | --- | --- | --- | --- | --- |
| `flake8_line_length` | `static_style` | `src/standard_libraries/test_glob.py` | `{'max_allowed_limit': 100, 'offending_lines': []}` (`dict`) | `{'max_allowed_limit': 100, 'offending_lines': []}` (`dict`) | PASS |
| `ast_anchor_contract` | `static_ast` | `src/standard_libraries/test_glob.py` | `{'verified': True, 'has_default_preserving_callers': True, 'has_verbatim_anchor': True, 'anchor_assert_found': True}` (`dict`) | `{'verified': True, 'has_default_preserving_callers': True, 'has_verbatim_anchor': True, 'anchor_assert_found': True}` (`dict`) | PASS |
| `isolated_module_import` | `isolation` | `spec_from_file_location('src/standard_libraries/test_glob.py')` | `[]` (`list`) | `[]` (`list`) | PASS |
| `unmocked_io_guard_active` | `mock_guard` | `test_glob() with real FS blocked and glob.glob unmocked` | `True` (`bool`) | `True` (`bool`) | PASS |
| `default_caller_mocked_glob` | `mocked_dependency` | `patch.object(glob, 'glob', controlled) -> test_glob()` | `[None, [('src/standard_libraries/glob_files/*.txt', ('src/standard_libraries/glob_files/first_file.txt', 'src/standard_libraries/glob_files/second_file.txt'))]]` (`list`) | `[None, [('src/standard_libraries/glob_files/*.txt', ('src/standard_libraries/glob_files/first_file.txt', 'src/standard_libraries/glob_files/second_file.txt'))]]` (`list`) | PASS |
| `injected_dependency_reverse_order` | `dependency_injection` | `test_glob(glob_fn=reverse_controlled_glob)` | `[None, [('src/standard_libraries/glob_files/*.txt', ('src/standard_libraries/glob_files/second_file.txt', 'src/standard_libraries/glob_files/first_file.txt'))]]` (`list`) | `[None, [('src/standard_libraries/glob_files/*.txt', ('src/standard_libraries/glob_files/second_file.txt', 'src/standard_libraries/glob_files/first_file.txt'))]]` (`list`) | PASS |
| `anchor_txt_wildcard` | `source_anchor` | `pattern='src/standard_libraries/glob_files/*.txt' under CONTROLLED_STATE` | `['src/standard_libraries/glob_files/first_file.txt', 'src/standard_libraries/glob_files/second_file.txt']` (`list`) | `['src/standard_libraries/glob_files/first_file.txt', 'src/standard_libraries/glob_files/second_file.txt']` (`list`) | PASS |
| `neighbor_first_prefix` | `derived_neighbor` | `pattern='src/standard_libraries/glob_files/first_*.txt' under CONTROLLED_STATE` | `['src/standard_libraries/glob_files/first_file.txt']` (`list`) | `['src/standard_libraries/glob_files/first_file.txt']` (`list`) | PASS |
| `neighbor_second_prefix` | `derived_neighbor` | `pattern='src/standard_libraries/glob_files/second_*.txt' under CONTROLLED_STATE` | `['src/standard_libraries/glob_files/second_file.txt']` (`list`) | `['src/standard_libraries/glob_files/second_file.txt']` (`list`) | PASS |
| `neighbor_single_char_qmark` | `derived_neighbor` | `pattern='src/standard_libraries/glob_files/?????_file.txt' under CONTROLLED_STATE` | `['src/standard_libraries/glob_files/first_file.txt']` (`list`) | `['src/standard_libraries/glob_files/first_file.txt']` (`list`) | PASS |
| `neighbor_nonmatching_py_ext` | `derived_neighbor` | `pattern='src/standard_libraries/glob_files/*.py' under CONTROLLED_STATE` | `[]` (`list`) | `[]` (`list`) | PASS |
| `neighbor_matching_md_ext` | `derived_neighbor` | `pattern='src/standard_libraries/glob_files/*.md' under CONTROLLED_STATE` | `['src/standard_libraries/glob_files/notes.md']` (`list`) | `['src/standard_libraries/glob_files/notes.md']` (`list`) | PASS |
| `fresh_twice_and_post_neighbor_isolation` | `repeatability_isolation` | `fresh_one -> fresh_two -> first_*.txt + mutation -> anchor` | `[None, ['src/standard_libraries/glob_files/first_file.txt', 'src/standard_libraries/glob_files/second_file.txt'], None, ['src/standard_libraries/glob_files/first_file.txt', 'src/standard_libraries/glob_files/second_file.txt'], ['src/standard_libraries/glob_files/first_file.txt'], None, ['src/standard_libraries/glob_files/first_file.txt', 'src/standard_libraries/glob_files/second_file.txt']]` (`list`) | `[None, ['src/standard_libraries/glob_files/first_file.txt', 'src/standard_libraries/glob_files/second_file.txt'], None, ['src/standard_libraries/glob_files/first_file.txt', 'src/standard_libraries/glob_files/second_file.txt'], ['src/standard_libraries/glob_files/first_file.txt'], None, ['src/standard_libraries/glob_files/first_file.txt', 'src/standard_libraries/glob_files/second_file.txt']]` (`list`) | PASS |
| `module_self_tests_under_mocked_io` | `module_tests_mocked_io` | `test_glob_*() inside block_external_io()` | `True` (`bool`) | `True` (`bool`) | PASS |
