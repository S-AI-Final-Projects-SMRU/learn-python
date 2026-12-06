# Verification Report: R30-T002

- **Timestamp (UTC):** 2026-12-06T09:57:10.499904+00:00
- **Overall Verdict:** PASS
- **Target File:** `src/functions/test_function_keyword_arguments.py`

## Tool Versions & Command

- **`python3`:** `3.15.2` (`/opt/homebrew/opt/python@3.15/bin/python3.15`)
- **`pytest`:** `pytest 9.2.0` (installed: `pytest==9.2.0`, `py==none`)
- **Command Executed:** `/Library/Frameworks/Python.framework/Versions/3.14/bin/pytest -v --junitxml=/var/folders/x1/qvlrzrk91vd_yj_hqtj2r86m0000gn/T/tmpxw591lfu/junit.xml src/functions/test_function_keyword_arguments.py`
- **Exit Code:** `0`
- **Tests Executed:** `5` (failures=0, errors=0, skipped=0)
- **External I/O Mocking:** In-process contract checks patch builtins.open, builtins.input, and builtins.print to fail on any unexpected I/O call.
- **Contract Check Mode:** module_import
- **Compatibility Note:** requirements.txt pins py==1.5.4 (and pytest==3.7.2) for Python 3.6; on Python 3.12+/3.14 run with pytest>=8.0 and uninstall legacy py (`pip uninstall -y py`).

## Baseline Contract

- **Public Inputs & Defaults:** Required positional-or-keyword `voltage`; optional positional-or-keyword `state` ('a stiff'), `action` ('voom'), and `parrot_type` ('Norwegian Blue').
- **Return Values:** Returns `str`: "This parrot wouldn't <action> if you put <str(voltage)> volts through it. Lovely plumage, the <parrot_type>. It's <state>!"
- **Observable Mutation:** None. `parrot` uses immutable string defaults, performs no in-place argument mutation, and maintains no module or call-to-call state.
- **External Dependencies / I/O:** None inside `parrot`; uses only `str()` and `+` concatenation (module imports `pytest`).

## Boundary Table (Source Contract)

| Dimension | Valid Boundary | Valid Interior | Unsupported Boundary | Expected | Citation |
| --- | --- | --- | --- | --- | --- |
| Positional / Keyword Arity | `Min 1 arg (parrot(0), parrot(1000), parrot(voltage=1000)); Max 4 args` | `2 or 3 args (parrot(voltage=1000000, action='VOOOOOM'))` | `0 args (parrot()) or 5 positional args` | Valid -> formatted str; 0 or 5 args -> TypeError | `#L11-L16, #L37-L66, #L70-L73` |
| Keyword Names & Duplicate Binding | `All 4 parameter names in any keyword order` | `Partial keyword overrides (state/action/parrot_type)` | `Unknown keyword (actor='John Cleese') or duplicate (110, voltage=220)` | Valid -> formatted str; Unknown or duplicate -> TypeError | `#L47-L50, #L78-L97` |
| Positional-Before-Keyword Order | `All positional arguments precede all keyword arguments` | `1 positional + 1 keyword (parrot(1000, state='pushing up the daisies'))` | `Positional argument after keyword (parrot(voltage=5.0, 'dead'))` | Valid -> formatted str; Misordered call -> SyntaxError | `#L60-L66, #L75-L76, #L87-L88` |
| Smallest Supported Value Domain | `voltage=0, voltage=1, and empty optional strings ''` | `Anchors (1000, 1000000) & derived neighbors (1001, 1000001)` | `No artificial sign/float rejection imposed beyond source contract` | Exact formatted str preserving str(voltage) and string concatenation | `#L11-L23, #L32-L48, #L76` |

## Explicit Contract Checks

Passed `24/24` explicit checks.

| ID | Category | Inputs | Expected | Actual | Result |
| --- | --- | --- | --- | --- | --- |
| `anchor_pos_1000` | `source_anchor` | `parrot(1000)` | `"This parrot wouldn't voom if you put 1000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't voom if you put 1000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `anchor_kw_1000` | `source_anchor` | `parrot(voltage=1000)` | `"This parrot wouldn't voom if you put 1000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't voom if you put 1000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `anchor_kw_1000000_vooooom` | `source_anchor` | `parrot(voltage=1000000, action='VOOOOOM')` | `"This parrot wouldn't VOOOOOM if you put 1000000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't VOOOOOM if you put 1000000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `neighbor_pos_1001` | `derived_neighbor` | `parrot(1001)` | `"This parrot wouldn't voom if you put 1001 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't voom if you put 1001 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `neighbor_kw_1001` | `derived_neighbor` | `parrot(voltage=1001)` | `"This parrot wouldn't voom if you put 1001 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't voom if you put 1001 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `neighbor_kw_1000_vooooom` | `derived_neighbor` | `parrot(voltage=1000, action='VOOOOOM')` | `"This parrot wouldn't VOOOOOM if you put 1000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't VOOOOOM if you put 1000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `neighbor_kw_1000001_vooooom` | `derived_neighbor` | `parrot(voltage=1000001, action='VOOOOOM')` | `"This parrot wouldn't VOOOOOM if you put 1000001 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't VOOOOOM if you put 1000001 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `interior_3_args_parrot_type` | `valid_interior` | `parrot(1000, action='chirp', parrot_type='Macaw')` | `"This parrot wouldn't chirp if you put 1000 volts through it. Lovely plumage, the Macaw. It's a stiff!"` (`str`) | `"This parrot wouldn't chirp if you put 1000 volts through it. Lovely plumage, the Macaw. It's a stiff!"` (`str`) | PASS |
| `boundary_min_arity_0_pos` | `valid_boundary` | `parrot(0)` | `"This parrot wouldn't voom if you put 0 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't voom if you put 0 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `boundary_min_arity_0_kw` | `valid_boundary` | `parrot(voltage=0)` | `"This parrot wouldn't voom if you put 0 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't voom if you put 0 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `boundary_unit_voltage` | `valid_boundary` | `parrot(1)` | `"This parrot wouldn't voom if you put 1 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't voom if you put 1 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `boundary_empty_optional_strs` | `valid_boundary` | `parrot(0, state='', action='', parrot_type='')` | `"This parrot wouldn't  if you put 0 volts through it. Lovely plumage, the . It's !"` (`str`) | `"This parrot wouldn't  if you put 0 volts through it. Lovely plumage, the . It's !"` (`str`) | PASS |
| `boundary_max_arity_4_pos` | `valid_boundary` | `parrot(1000, 'resting', 'fly', 'Macaw')` | `"This parrot wouldn't fly if you put 1000 volts through it. Lovely plumage, the Macaw. It's resting!"` (`str`) | `"This parrot wouldn't fly if you put 1000 volts through it. Lovely plumage, the Macaw. It's resting!"` (`str`) | PASS |
| `boundary_max_arity_4_mixed` | `valid_boundary` | `parrot(1000, 'resting', action='fly', parrot_type='Macaw')` | `"This parrot wouldn't fly if you put 1000 volts through it. Lovely plumage, the Macaw. It's resting!"` (`str`) | `"This parrot wouldn't fly if you put 1000 volts through it. Lovely plumage, the Macaw. It's resting!"` (`str`) | PASS |
| `boundary_max_arity_4_kw_order` | `valid_boundary` | `parrot(parrot_type='Macaw', action='fly', state='resting', voltage=1000)` | `"This parrot wouldn't fly if you put 1000 volts through it. Lovely plumage, the Macaw. It's resting!"` (`str`) | `"This parrot wouldn't fly if you put 1000 volts through it. Lovely plumage, the Macaw. It's resting!"` (`str`) | PASS |
| `boundary_empty_unpacking` | `valid_boundary` | `parrot(1000, *(), **{})` | `"This parrot wouldn't voom if you put 1000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | `"This parrot wouldn't voom if you put 1000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!"` (`str`) | PASS |
| `unsupported_0_args` | `unsupported_boundary` | `parrot()` | `"TypeError('voltage')"` (`TypeError`) | `"TypeError: parrot() missing 1 required positional argument: 'voltage'"` (`TypeError`) | PASS |
| `unsupported_5_pos_args` | `unsupported_boundary` | `parrot(1000, 'a stiff', 'voom', 'Norwegian Blue', 'extra')` | `"TypeError('positional arguments')"` (`TypeError`) | `'TypeError: parrot() takes from 1 to 4 positional arguments but 5 were given'` (`TypeError`) | PASS |
| `unsupported_duplicate_voltage` | `unsupported_boundary` | `parrot(110, voltage=220)` | `"TypeError('multiple values')"` (`TypeError`) | `"TypeError: parrot() got multiple values for argument 'voltage'"` (`TypeError`) | PASS |
| `unsupported_duplicate_state` | `unsupported_boundary` | `parrot(1000, 'sleeping', state='awake')` | `"TypeError('multiple values')"` (`TypeError`) | `"TypeError: parrot() got multiple values for argument 'state'"` (`TypeError`) | PASS |
| `unsupported_unknown_kw_only` | `unsupported_boundary` | `parrot(actor='John Cleese')` | `"TypeError('unexpected keyword argument')"` (`TypeError`) | `"TypeError: parrot() got an unexpected keyword argument 'actor'. Did you mean 'action'?"` (`TypeError`) | PASS |
| `unsupported_unknown_kw_with_req` | `unsupported_boundary` | `parrot(1000, actor='John Cleese')` | `"TypeError('unexpected keyword argument')"` (`TypeError`) | `"TypeError: parrot() got an unexpected keyword argument 'actor'. Did you mean 'action'?"` (`TypeError`) | PASS |
| `unsupported_pos_after_kw` | `unsupported_boundary` | `compile("parrot(voltage=5.0, 'dead')", '<string>', 'eval')` | `"SyntaxError('positional argument follows keyword argument')"` (`SyntaxError`) | `'SyntaxError: positional argument follows keyword argument (<string>, line 1)'` (`SyntaxError`) | PASS |
| `mutation_isolation` | `mutation_check` | `defaults -> parrot(voltage=1000, action='VOOOOOM') -> bindings & defaults` | `[['a stiff', 'voom', 'Norwegian Blue'], "This parrot wouldn't VOOOOOM if you put 1000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!", 1000, 'VOOOOOM', ['a stiff', 'voom', 'Norwegian Blue']]` (`list`) | `[['a stiff', 'voom', 'Norwegian Blue'], "This parrot wouldn't VOOOOOM if you put 1000 volts through it. Lovely plumage, the Norwegian Blue. It's a stiff!", 1000, 'VOOOOOM', ['a stiff', 'voom', 'Norwegian Blue']]` (`list`) | PASS |
