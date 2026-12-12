"""Variables

@see: https://docs.python.org/3/tutorial/introduction.html
@see: https://www.w3schools.com/python/python_variables.asp
@see: https://www.learnpython.org/en/Variables_and_Types

Python is completely object oriented, and not "statically typed".
You do not need to declare variables before using them, or declare
their type. Every variable in Python is an object.

Unlike other programming languages, Python has no command for
declaring a variable. A variable is created the moment you first assign
a value to it.

A variable can have a short name (like x and y) or a more descriptive name
(age, carname, total_volume).

Rules for Python variables:
- A variable name must start with a letter or the underscore character.
- A variable name cannot start with a number.
- A variable name can only contain alpha-numeric characters and underscores (A-z, 0-9, and _ ).
- Variable names are case-sensitive (age, Age and AGE are three different variables).
"""

import random
import string


FIXED_SEED = 3004
PROPERTY_CASE_COUNT = 120
MIN_INT_BOUND = -100
MAX_INT_BOUND = 100
MAX_STR_LENGTH = 16
BOUNDED_ASCII_ALPHABET = string.ascii_letters + string.digits + ' _'

REVIEWED_VARIABLE_CASES = (
    ('anchor_source', 'source_anchor', (5, 'John', 4, 'Sally')),
    ('neighbor_step_all', 'derived_neighbor', (6, 'Jane', 5, 'Sam')),
    ('neighbor_step_int', 'derived_neighbor', (6, 'John', 4, 'Sally')),
    ('small_readable', 'small_domain', (1, 'Ada', 2, 'Bob')),
    ('small_collision_values', 'small_domain', (4, 'Sally', 4, 'Sally')),
    ('small_boundary_empty', 'small_domain', (0, '', 0, '')),
)


def _is_exact_int(value):
    """Return True only when value is an exact int and not a bool."""

    return isinstance(value, int) and not isinstance(value, bool)


def _validate_binding_inputs(
    integer_value,
    string_value,
    initial_dynamic_value,
    rebound_dynamic_value,
):
    """Validate that integer inputs are exact ints and string inputs are strs."""

    for name, value in (
        ('integer_value', integer_value),
        ('initial_dynamic_value', initial_dynamic_value),
    ):
        if not _is_exact_int(value):
            raise TypeError(
                f'{name} must be an exact int (not bool), got {type(value).__name__}'
            )

    for name, value in (
        ('string_value', string_value),
        ('rebound_dynamic_value', rebound_dynamic_value),
    ):
        if not isinstance(value, str):
            raise TypeError(f'{name} must be a str, got {type(value).__name__}')


def evaluate_variable_bindings(
    integer_value,
    string_value,
    initial_dynamic_value,
    rebound_dynamic_value,
):
    """Bind integer, string, and dynamically rebound variables and return a state snapshot.

    Contract:
    - Inputs: exact `int` values for `integer_value` and `initial_dynamic_value`; `str` values
      for `string_value` and `rebound_dynamic_value`. Raises `TypeError` for invalid types.
    - Output: dict with bound values, runtime type names, and `type_changed` boolean flag.
    - Mutation/State: local-only frame bindings; no module globals or cross-call state.
    - Dependencies/I/O: none; uses only built-in bindings and runtime type inspection.
    """

    _validate_binding_inputs(
        integer_value,
        string_value,
        initial_dynamic_value,
        rebound_dynamic_value,
    )

    integer_variable = integer_value
    integer_type = type(integer_variable).__name__
    string_variable = string_value
    string_type = type(string_variable).__name__

    variable_with_changed_type = initial_dynamic_value
    before_integer = integer_variable
    before_string = string_variable
    initial_dynamic_snapshot = variable_with_changed_type
    initial_dynamic_type = type(variable_with_changed_type).__name__

    variable_with_changed_type = rebound_dynamic_value
    rebound_type = type(variable_with_changed_type).__name__

    siblings_preserved = (
        integer_variable == before_integer
        and integer_variable is before_integer
        and string_variable == before_string
        and string_variable is before_string
    )

    return {
        'integer_variable': integer_variable,
        'integer_type': integer_type,
        'string_variable': string_variable,
        'string_type': string_type,
        'initial_dynamic_value': initial_dynamic_snapshot,
        'initial_dynamic_type': initial_dynamic_type,
        'variable_with_changed_type': variable_with_changed_type,
        'rebound_type': rebound_type,
        'type_changed': initial_dynamic_type != rebound_type,
        'siblings_preserved': siblings_preserved,
    }


def independent_variable_contract_oracle(
    integer_value,
    string_value,
    initial_dynamic_value,
    rebound_dynamic_value,
):
    """Independently compute the expected binding dict via a step-transition dict model."""

    _validate_binding_inputs(
        integer_value,
        string_value,
        initial_dynamic_value,
        rebound_dynamic_value,
    )

    frame_state = {}
    transition_steps = (
        ('integer_variable', int(integer_value), 'int'),
        ('string_variable', str(string_value), 'str'),
        ('variable_with_changed_type', int(initial_dynamic_value), 'int'),
        ('variable_with_changed_type', str(rebound_dynamic_value), 'str'),
    )
    transition_log = []
    for symbol_name, symbol_value, symbol_type in transition_steps:
        previous_type = (
            frame_state[symbol_name]['type']
            if symbol_name in frame_state
            else None
        )
        frame_state[symbol_name] = {
            'value': symbol_value,
            'type': symbol_type,
        }
        transition_log.append((symbol_name, previous_type, symbol_type))

    dynamic_steps = [
        entry for entry in transition_log
        if entry[0] == 'variable_with_changed_type'
    ]

    return {
        'integer_variable': frame_state['integer_variable']['value'],
        'integer_type': frame_state['integer_variable']['type'],
        'string_variable': frame_state['string_variable']['value'],
        'string_type': frame_state['string_variable']['type'],
        'initial_dynamic_value': int(initial_dynamic_value),
        'initial_dynamic_type': dynamic_steps[0][2],
        'variable_with_changed_type': frame_state['variable_with_changed_type']['value'],
        'rebound_type': dynamic_steps[-1][2],
        'type_changed': (
            dynamic_steps[-1][1] is not None
            and dynamic_steps[-1][1] != dynamic_steps[-1][2]
        ),
        'siblings_preserved': (
            frame_state['integer_variable']['value'] == int(integer_value)
            and frame_state['string_variable']['value'] == str(string_value)
        ),
    }


def _random_bounded_ascii(rng):
    """Generate one printable ASCII string of length 0..16 from the allowed alphabet."""

    length = rng.randint(0, MAX_STR_LENGTH)
    return ''.join(rng.choice(BOUNDED_ASCII_ALPHABET) for _ in range(length))


def generate_bounded_variable_cases(seed=FIXED_SEED, count=PROPERTY_CASE_COUNT):
    """Generate deterministic bounded variable-binding test cases using random.Random(seed)."""

    if not _is_exact_int(seed):
        raise TypeError(f'seed must be an exact int (not bool), got {type(seed).__name__}')
    if not _is_exact_int(count):
        raise TypeError(f'count must be an exact int (not bool), got {type(count).__name__}')
    if count < 0:
        raise ValueError(f'count must be non-negative, got {count!r}')

    rng = random.Random(seed)
    cases = []
    for _ in range(count):
        integer_value = rng.randint(MIN_INT_BOUND, MAX_INT_BOUND)
        string_value = _random_bounded_ascii(rng)
        initial_dynamic_value = rng.randint(MIN_INT_BOUND, MAX_INT_BOUND)
        rebound_dynamic_value = _random_bounded_ascii(rng)
        cases.append((
            integer_value,
            string_value,
            initial_dynamic_value,
            rebound_dynamic_value,
        ))
    return tuple(cases)


def _assert_binding_matches_oracle(label, inputs):
    """Assert helper output matches independent oracle and exact runtime types."""

    actual = evaluate_variable_bindings(*inputs)
    expected = independent_variable_contract_oracle(*inputs)
    assert actual == expected, (
        f'{label} inputs={inputs!r}: expected {expected!r}, got {actual!r}'
    )

    bound_int = actual['integer_variable']
    bound_initial = actual['initial_dynamic_value']
    bound_str = actual['string_variable']
    bound_rebound = actual['variable_with_changed_type']
    type_changed = actual['type_changed']

    assert _is_exact_int(bound_int), (
        f'{label}: expected exact int for integer_variable, '
        f'got {bound_int!r} ({type(bound_int).__name__})'
    )
    assert _is_exact_int(bound_initial), (
        f'{label}: expected exact int for initial_dynamic_value, '
        f'got {bound_initial!r} ({type(bound_initial).__name__})'
    )
    assert isinstance(bound_str, str), (
        f'{label}: expected str for string_variable, '
        f'got {bound_str!r} ({type(bound_str).__name__})'
    )
    assert isinstance(bound_rebound, str), (
        f'{label}: expected str for variable_with_changed_type, '
        f'got {bound_rebound!r} ({type(bound_rebound).__name__})'
    )
    assert type_changed is True, (
        f'{label}: expected type_changed is True, got {type_changed!r}'
    )
    assert actual['siblings_preserved'] is True, (
        f'{label}: expected siblings_preserved is True, got {actual["siblings_preserved"]!r}'
    )
    return actual


def test_variables():
    """Test variables.

    Contract for test_variables():
    - Inputs: `()` (zero parameters).
    - Output: returns `None` after validating local variable bindings, dynamic rebinding,
      and agreement with `evaluate_variable_bindings`.
    - Mutation/State: local-only mutation inside the function frame; no module globals or
      cross-call state are modified.
    - Dependencies/I/O: none; uses only built-in assignments, comparisons, and `assert`
      statements with zero external dependencies or I/O.
    """

    integer_variable = 5
    string_variable = 'John'

    assert integer_variable == 5
    assert string_variable == 'John'

    variable_with_changed_type = 4  # x is of type int
    variable_with_changed_type = 'Sally'  # x is now of type str

    assert variable_with_changed_type == 'Sally'

    contract_snapshot = evaluate_variable_bindings(
        integer_variable,
        string_variable,
        4,
        variable_with_changed_type,
    )
    assert contract_snapshot['integer_variable'] == integer_variable
    assert contract_snapshot['string_variable'] == string_variable
    assert contract_snapshot['initial_dynamic_value'] == 4
    assert contract_snapshot['variable_with_changed_type'] == variable_with_changed_type
    assert contract_snapshot['type_changed'] is True
    assert contract_snapshot['siblings_preserved'] is True


def test_variables_anchors_neighbor_and_small_case():
    """Verify reviewed anchor, derived neighbor, and small-domain cases plus type errors."""

    reviewed_ids = tuple(case_id for case_id, _, _ in REVIEWED_VARIABLE_CASES)
    expected_ids = (
        'anchor_source',
        'neighbor_step_all',
        'neighbor_step_int',
        'small_readable',
        'small_collision_values',
        'small_boundary_empty',
    )
    assert reviewed_ids == expected_ids, (
        f'REVIEWED_VARIABLE_CASES ids: expected {expected_ids!r}, got {reviewed_ids!r}'
    )

    observed_by_id = {}
    for case_id, category, inputs in REVIEWED_VARIABLE_CASES:
        observed_by_id[case_id] = _assert_binding_matches_oracle(
            f'{case_id} ({category})',
            inputs,
        )

    literal_expectations = (
        (
            'anchor_source',
            {
                'integer_variable': 5,
                'integer_type': 'int',
                'string_variable': 'John',
                'string_type': 'str',
                'initial_dynamic_value': 4,
                'initial_dynamic_type': 'int',
                'variable_with_changed_type': 'Sally',
                'rebound_type': 'str',
                'type_changed': True,
                'siblings_preserved': True,
            },
        ),
        (
            'small_collision_values',
            {
                'integer_variable': 4,
                'integer_type': 'int',
                'string_variable': 'Sally',
                'string_type': 'str',
                'initial_dynamic_value': 4,
                'initial_dynamic_type': 'int',
                'variable_with_changed_type': 'Sally',
                'rebound_type': 'str',
                'type_changed': True,
                'siblings_preserved': True,
            },
        ),
        (
            'small_boundary_empty',
            {
                'integer_variable': 0,
                'integer_type': 'int',
                'string_variable': '',
                'string_type': 'str',
                'initial_dynamic_value': 0,
                'initial_dynamic_type': 'int',
                'variable_with_changed_type': '',
                'rebound_type': 'str',
                'type_changed': True,
                'siblings_preserved': True,
            },
        ),
    )
    for case_key, expected_dict in literal_expectations:
        assert observed_by_id[case_key] == expected_dict, (
            f'{case_key} literal check: expected {expected_dict!r}, '
            f'got {observed_by_id[case_key]!r}'
        )

    invalid_cases = (
        ('bool_integer_value', (True, 'John', 4, 'Sally')),
        ('bool_initial_dynamic', (5, 'John', False, 'Sally')),
        ('float_integer_value', (5.0, 'John', 4, 'Sally')),
        ('int_string_value', (5, 123, 4, 'Sally')),
        ('none_rebound_dynamic', (5, 'John', 4, None)),
    )
    for bad_label, bad_inputs in invalid_cases:
        try:
            evaluate_variable_bindings(*bad_inputs)
        except TypeError:
            continue
        raise AssertionError(
            f'{bad_label}: expected TypeError for {bad_inputs!r}, but call succeeded'
        )


def test_variables_property_bounded_fixed_seed():
    """Verify all 120 bounded fixed-seed cases against the independent oracle."""

    cases = generate_bounded_variable_cases(
        seed=FIXED_SEED,
        count=PROPERTY_CASE_COUNT,
    )
    assert len(cases) == PROPERTY_CASE_COUNT, (
        f'generated case count: expected {PROPERTY_CASE_COUNT}, got {len(cases)}'
    )
    repeated_cases = generate_bounded_variable_cases(
        seed=FIXED_SEED,
        count=PROPERTY_CASE_COUNT,
    )
    assert cases == repeated_cases, (
        'deterministic seed check: repeated generation with FIXED_SEED differed'
    )

    allowed_chars = set(BOUNDED_ASCII_ALPHABET)
    for index, inputs in enumerate(cases):
        integer_value, string_value, initial_dynamic_value, rebound_dynamic_value = inputs
        for arg_name, arg_value in (
            ('integer_value', integer_value),
            ('initial_dynamic_value', initial_dynamic_value),
        ):
            assert _is_exact_int(arg_value) and MIN_INT_BOUND <= arg_value <= MAX_INT_BOUND, (
                f'property_case_{index} {arg_name}: expected exact int in '
                f'[{MIN_INT_BOUND}, {MAX_INT_BOUND}], got {arg_value!r}'
            )
        for arg_name, arg_value in (
            ('string_value', string_value),
            ('rebound_dynamic_value', rebound_dynamic_value),
        ):
            assert (
                isinstance(arg_value, str)
                and len(arg_value) <= MAX_STR_LENGTH
                and set(arg_value).issubset(allowed_chars)
            ), (
                f'property_case_{index} {arg_name}: expected bounded ASCII str '
                f'len 0..{MAX_STR_LENGTH}, got {arg_value!r}'
            )

        _assert_binding_matches_oracle(f'property_case_{index}', inputs)


def test_variables_repeated_runs_and_no_mutation():
    """Verify repeated test_variables() runs and fresh equivalent inputs cause no mutation."""

    before_globals = dict(globals())

    first_result = test_variables()
    assert first_result is None, (
        f'first test_variables() call: expected None, got {first_result!r}'
    )
    second_result = test_variables()
    assert second_result is None, (
        f'second test_variables() call: expected None, got {second_result!r}'
    )
    assert dict(globals()) == before_globals, (
        'module globals changed after repeated test_variables() calls'
    )

    equivalent_pairs = (
        (
            'anchor',
            (5, 'John', 4, 'Sally'),
            (
                int('5'),
                ''.join(['J', 'o', 'h', 'n']),
                int('4'),
                ''.join(['S', 'a', 'l', 'l', 'y']),
            ),
            False,
        ),
        (
            'mid',
            (1000 + 5, 'John', 1000 + 4, 'Sally'),
            (
                int('1005'),
                ''.join(['J', 'o', 'h', 'n']),
                int('1004'),
                ''.join(['S', 'a', 'l', 'l', 'y']),
            ),
            False,
        ),
        (
            'large',
            (100000 + 5, 'John', 100000 + 4, 'Sally'),
            (
                int('100005'),
                ''.join(['J', 'o', 'h', 'n']),
                int('100004'),
                ''.join(['S', 'a', 'l', 'l', 'y']),
            ),
            True,
        ),
    )
    for label, baseline_inputs, fresh_inputs, require_distinct_ints in equivalent_pairs:
        for index in (1, 3):
            assert fresh_inputs[index] is not baseline_inputs[index], (
                f'{label} index {index}: expected fresh string identity'
            )
        if require_distinct_ints:
            for index in (0, 2):
                assert fresh_inputs[index] is not baseline_inputs[index], (
                    f'{label} index {index}: expected fresh int identity'
                )
        for index in range(4):
            assert fresh_inputs[index] == baseline_inputs[index], (
                f'{label} index {index}: expected equal values '
                f'{baseline_inputs[index]!r}, got {fresh_inputs[index]!r}'
            )
        baseline_out = _assert_binding_matches_oracle(f'{label}_baseline', baseline_inputs)
        fresh_out = _assert_binding_matches_oracle(f'{label}_fresh', fresh_inputs)
        assert fresh_out == baseline_out, (
            f'{label} fresh vs baseline: expected {baseline_out!r}, got {fresh_out!r}'
        )

    assert dict(globals()) == before_globals, (
        'module globals changed after repeated binding evaluations'
    )
