"""Scopes and Namespaces.

@see: https://docs.python.org/3/tutorial/classes.html#scopes-and-namespaces-example

A NAMESPACE is a mapping from names to objects. Most namespaces are currently implemented as Python
dictionaries, but that’s normally not noticeable in any way (except for performance), and it may
change in the future. Examples of namespaces are: the set of built-in names (containing functions
such as abs(), and built-in exception names); the global names in a module; and the local names
in a function invocation. In a sense the set of attributes of an object also form a namespace.
The important thing to know about namespaces is that there is absolutely no relation between names
in different namespaces; for instance, two different modules may both define a function maximize
without confusion — users of the modules must prefix it with the module name.

By the way, we use the word attribute for any name following a dot — for example, in the expression
z.real, real is an attribute of the object z. Strictly speaking, references to names in modules are
attribute references: in the expression modname.func_name, modname is a module object and func_name
is an attribute of it. In this case there happens to be a straightforward mapping between the
module’s attributes and the global names defined in the module: they share the same namespace!

A SCOPE is a textual region of a Python program where a namespace is directly accessible.
“Directly accessible” here means that an unqualified reference to a name attempts to find the name
in the namespace.

Although scopes are determined statically, they are used dynamically. At any time during execution,
there are at least three nested scopes whose namespaces are directly accessible:
- the innermost scope, which is searched first, contains the local names.
- the scopes of any enclosing functions, which are searched starting with the nearest enclosing
scope, contains non-local, but also non-global names.
- the next-to-last scope contains the current module’s global names.
- the outermost scope (searched last) is the namespace containing built-in names.

BE CAREFUL!!!
-------------
Changing global or nonlocal variables from within an inner function might be a BAD
practice and might lead to harder debugging and to more fragile code! Do this only if you know
what you're doing.
"""

# pylint: disable=invalid-name
test_variable = 'initial global value'

STAGE_ORDER = ('initial', 'after_local', 'after_nonlocal', 'after_global')

REVIEWED_SCOPE_CASES = (
    (
        'anchor_default_fixture',
        'source_anchor',
        (
            'initial global value',
            'initial value inside test function',
            'local value',
            'nonlocal value',
            'global value',
        ),
        {
            'initial': {
                'returned': None,
                'enclosing': 'initial value inside test function',
                'global': 'initial global value',
            },
            'after_local': {
                'returned': 'local value',
                'enclosing': 'initial value inside test function',
                'global': 'initial global value',
            },
            'after_nonlocal': {
                'returned': 'nonlocal value',
                'enclosing': 'nonlocal value',
                'global': 'initial global value',
            },
            'after_global': {
                'returned': 'global value',
                'enclosing': 'nonlocal value',
                'global': 'global value',
            },
        },
    ),
    (
        'neighbor_step_all_values',
        'derived_neighbor',
        (
            'initial global value v2',
            'initial value inside test function v2',
            'local value v2',
            'nonlocal value v2',
            'global value v2',
        ),
        {
            'initial': {
                'returned': None,
                'enclosing': 'initial value inside test function v2',
                'global': 'initial global value v2',
            },
            'after_local': {
                'returned': 'local value v2',
                'enclosing': 'initial value inside test function v2',
                'global': 'initial global value v2',
            },
            'after_nonlocal': {
                'returned': 'nonlocal value v2',
                'enclosing': 'nonlocal value v2',
                'global': 'initial global value v2',
            },
            'after_global': {
                'returned': 'global value v2',
                'enclosing': 'nonlocal value v2',
                'global': 'global value v2',
            },
        },
    ),
    (
        'neighbor_step_nonlocal_only',
        'derived_neighbor',
        (
            'initial global value',
            'initial value inside test function',
            'local value',
            'nonlocal value step 2',
            'global value',
        ),
        {
            'initial': {
                'returned': None,
                'enclosing': 'initial value inside test function',
                'global': 'initial global value',
            },
            'after_local': {
                'returned': 'local value',
                'enclosing': 'initial value inside test function',
                'global': 'initial global value',
            },
            'after_nonlocal': {
                'returned': 'nonlocal value step 2',
                'enclosing': 'nonlocal value step 2',
                'global': 'initial global value',
            },
            'after_global': {
                'returned': 'global value',
                'enclosing': 'nonlocal value step 2',
                'global': 'global value',
            },
        },
    ),
    (
        'neighbor_short_tokens',
        'derived_neighbor',
        ('G0', 'E0', 'L1', 'N1', 'G1'),
        {
            'initial': {'returned': None, 'enclosing': 'E0', 'global': 'G0'},
            'after_local': {'returned': 'L1', 'enclosing': 'E0', 'global': 'G0'},
            'after_nonlocal': {'returned': 'N1', 'enclosing': 'N1', 'global': 'G0'},
            'after_global': {'returned': 'G1', 'enclosing': 'N1', 'global': 'G1'},
        },
    ),
    (
        'boundary_empty_strings',
        'boundary_falsy',
        ('g0', '', '', '', ''),
        {
            'initial': {'returned': None, 'enclosing': '', 'global': 'g0'},
            'after_local': {'returned': '', 'enclosing': '', 'global': 'g0'},
            'after_nonlocal': {'returned': '', 'enclosing': '', 'global': 'g0'},
            'after_global': {'returned': '', 'enclosing': '', 'global': ''},
        },
    ),
    (
        'boundary_collision_values',
        'boundary_collision',
        ('same', 'same', 'same', 'same', 'same'),
        {
            'initial': {'returned': None, 'enclosing': 'same', 'global': 'same'},
            'after_local': {'returned': 'same', 'enclosing': 'same', 'global': 'same'},
            'after_nonlocal': {'returned': 'same', 'enclosing': 'same', 'global': 'same'},
            'after_global': {'returned': 'same', 'enclosing': 'same', 'global': 'same'},
        },
    ),
)


def evaluate_scope_transitions(
    initial_enclosing_value='initial value inside test function',
    local_value='local value',
    nonlocal_value='nonlocal value',
    global_value='global value',
):
    """Run local, nonlocal, and global scope bindings in sequence and capture each stage.

    Extracts the coherent scope-transition calculation from `test_function_scopes` so
    the inner closure return value, enclosing `test_variable`, and module-global
    `test_variable` are explicitly recorded at each stage (`initial`, `after_local`,
    `after_nonlocal`, `after_global`) without changing closure semantics, call order,
    or the module-global mutation side effect.
    """
    # pylint: disable=redefined-outer-name
    test_variable = initial_enclosing_value

    def do_local():
        # Create variable that is only accessible inside current do_local() function.
        # pylint: disable=redefined-outer-name
        test_variable = local_value
        return test_variable

    def do_nonlocal():
        # Address the variable from outer scope and try to change it.
        # pylint: disable=redefined-outer-name
        nonlocal test_variable
        test_variable = nonlocal_value
        return test_variable

    def do_global():
        # Address the variable from very global scope and try to change it.
        # pylint: disable=redefined-outer-name,global-statement
        global test_variable
        test_variable = global_value
        return test_variable

    def capture_step(action=None):
        returned = action() if action is not None else None
        return {
            'returned': returned,
            'enclosing': test_variable,
            'global': globals()['test_variable'],
        }

    return {
        'initial': capture_step(),
        'after_local': capture_step(do_local),
        'after_nonlocal': capture_step(do_nonlocal),
        'after_global': capture_step(do_global),
    }


def test_function_scopes():
    """Scopes and Namespaces Example"""

    # This is an example demonstrating how to reference the different scopes and namespaces, and
    # how global and nonlocal affect variable binding:
    transitions = evaluate_scope_transitions()

    # On this level currently we have access to local for test_function_scopes() function variable.
    # pylint: disable=redefined-outer-name
    test_variable = transitions['initial']['enclosing']
    assert test_variable == 'initial value inside test function'

    # Do local assignment.
    # It doesn't change global variable and variable from test_function_scopes() scope.
    test_variable = transitions['after_local']['enclosing']
    assert test_variable == 'initial value inside test function'

    # Do non local assignment.
    # It doesn't change global variable but it does change variable
    # from test_function_scopes() function scope.
    test_variable = transitions['after_nonlocal']['enclosing']
    assert test_variable == 'nonlocal value'

    # Do global assignment.
    # This one changes global variable but doesn't change variable from
    # test_function_scopes() function scope.
    test_variable = transitions['after_global']['enclosing']
    assert test_variable == 'nonlocal value'


def test_global_variable_access():
    """Testing global variable access from within a function"""

    # Global value of test_variable has been already changed by do_global() function in previous
    # test so let's check that.
    # pylint: disable=global-statement
    global test_variable
    assert test_variable == 'global value'

    # On this example you may see how accessing and changing global variables from within inner
    # functions might make debugging more difficult and code to be less predictable. Since you
    # might have expected that test_variable should still be equal to 'initial global value' but
    # it was changed by "someone" and you need to know about the CONTEXT of who had changed that.
    # So once again access global and non local scope only if you know what you're doing otherwise
    # it might be considered as bad practice.


def independent_scope_model(
    initial_global_value,
    initial_enclosing_value,
    local_value,
    nonlocal_value,
    global_value,
):
    """Independently compute scope-transition stages using explicit namespace dicts."""
    namespaces = {
        'global': initial_global_value,
        'enclosing': initial_enclosing_value,
    }

    def snapshot(returned):
        return {
            'returned': returned,
            'enclosing': namespaces['enclosing'],
            'global': namespaces['global'],
        }

    stages = {'initial': snapshot(None)}

    # Local assignment binds a separate inner frame without touching enclosing or global.
    inner_local = {'test_variable': local_value}
    stages['after_local'] = snapshot(inner_local['test_variable'])

    # Nonlocal assignment mutates only the enclosing function namespace.
    namespaces['enclosing'] = nonlocal_value
    stages['after_nonlocal'] = snapshot(nonlocal_value)

    # Global assignment mutates only the module-global namespace.
    namespaces['global'] = global_value
    stages['after_global'] = snapshot(global_value)

    return stages


def _exact_match(actual, expected):
    """Compare values while strictly distinguishing None, bool, and str types."""
    return (
        actual == expected
        and isinstance(actual, type(expected))
        and (isinstance(actual, bool) is isinstance(expected, bool))
    )


def _assert_stages_match(label, actual, expected):
    """Assert ordered stages and exact value/type matches for every namespace field."""
    assert list(actual.keys()) == list(STAGE_ORDER), (
        f'{label}: stage order mismatch: expected {list(STAGE_ORDER)!r}, '
        f'got {list(actual.keys())!r}'
    )
    for stage_name in STAGE_ORDER:
        actual_stage = actual[stage_name]
        expected_stage = expected[stage_name]
        for field in ('returned', 'enclosing', 'global'):
            assert _exact_match(actual_stage[field], expected_stage[field]), (
                f'{label} [{stage_name}.{field}]: '
                f'expected {expected_stage[field]!r}, got {actual_stage[field]!r}'
            )


def _run_with_restored_global(initial_global_value, callback):
    """Set module-global `test_variable` for an isolated run and always restore it."""
    saved_global = globals()['test_variable']
    globals()['test_variable'] = initial_global_value
    try:
        return callback()
    finally:
        globals()['test_variable'] = saved_global


def test_function_scopes_baseline_contract():
    """Verify refactored `test_function_scopes` and `evaluate_scope_transitions` match baseline."""
    assert test_function_scopes.__defaults__ is None, (
        f'expected zero default args, got {test_function_scopes.__defaults__!r}'
    )

    def _run_anchor_fixture():
        ret = test_function_scopes()
        return ret, globals()['test_variable']

    ret_one, global_one = _run_with_restored_global('initial global value', _run_anchor_fixture)
    ret_two, global_two = _run_with_restored_global('initial global value', _run_anchor_fixture)
    assert ret_one is None and ret_two is None, (
        f'test_function_scopes() expected None, got {(ret_one, ret_two)!r}'
    )
    assert global_one == 'global value' and global_two == 'global value', (
        f'expected post-call module global \'global value\', got {(global_one, global_two)!r}'
    )
    assert _run_with_restored_global('global value', test_global_variable_access) is None, (
        'test_global_variable_access() expected None when module global is \'global value\''
    )

    _, _, anchor_inputs, anchor_expected = REVIEWED_SCOPE_CASES[0]
    anchor_oracle = independent_scope_model(*anchor_inputs)
    anchor_actual = _run_with_restored_global(
        'initial global value',
        evaluate_scope_transitions,
    )
    _assert_stages_match('anchor_oracle', anchor_oracle, anchor_expected)
    _assert_stages_match('anchor_refactored', anchor_actual, anchor_expected)


def test_function_scopes_anchor_and_neighboring_inputs():
    """Verify source anchor, derived neighbors, and boundaries against independent model."""
    for case_id, _category, inputs, expected_stages in REVIEWED_SCOPE_CASES:
        initial_global, initial_enclosing, local_val, nonlocal_val, global_val = inputs
        independent_expected = independent_scope_model(*inputs)
        _assert_stages_match(f'{case_id}_oracle', independent_expected, expected_stages)

        def _invoke(
            enclosing_arg=initial_enclosing,
            local_arg=local_val,
            nonlocal_arg=nonlocal_val,
            global_arg=global_val,
        ):
            actual = evaluate_scope_transitions(
                enclosing_arg,
                local_arg,
                nonlocal_arg,
                global_arg,
            )
            return actual, globals()['test_variable']

        actual_stages, final_global = _run_with_restored_global(initial_global, _invoke)
        _assert_stages_match(case_id, actual_stages, expected_stages)
        assert _exact_match(final_global, global_val), (
            f'{case_id} final module global: expected {global_val!r}, got {final_global!r}'
        )


def test_function_scopes_repeated_and_isolated_runs():
    """Verify post-neighbor runs and keyword overrides preserve default fixture behavior."""
    def _neighbor_then_default():
        neighbor = evaluate_scope_transitions(
            initial_enclosing_value='other E',
            local_value='other L',
            nonlocal_value='other N',
            global_value='other G',
        )
        assert neighbor['after_global']['global'] == 'other G', (
            f'expected neighbor global \'other G\', got {neighbor["after_global"]["global"]!r}'
        )
        globals()['test_variable'] = 'initial global value'
        ret = test_function_scopes()
        return ret, globals()['test_variable']

    after_ret, after_global = _run_with_restored_global(
        'initial global value',
        _neighbor_then_default,
    )
    assert after_ret is None, f'post-neighbor return expected None, got {after_ret!r}'
    assert after_global == 'global value', (
        f'post-neighbor global expected \'global value\', got {after_global!r}'
    )
