"""Default Argument Values

@see: https://docs.python.org/3/tutorial/controlflow.html#default-argument-values

The most useful form is to specify a default value for one or more arguments. This creates a
function that can be called with fewer arguments than it is defined to allow.
"""


def power_of(number, power=2):
    """ Raises number to specific power.

    You may notice that by default the function raises number to the power of two.
    """
    return number ** power


def _assert_power_result(label, actual, expected):
    """Assert value and exact-type match while reporting expected vs. actual on failure."""

    exact_type = (
        isinstance(actual, type(expected))
        and isinstance(actual, bool) is isinstance(expected, bool)
    )
    assert actual == expected and exact_type, (
        f'{label}: expected {expected!r} ({type(expected).__name__}), '
        f'got {actual!r} ({type(actual).__name__})'
    )


def _assert_power_cases(cases):
    """Run (label, args, kwargs, expected) cases and assert every result."""

    for label, args, kwargs, expected in cases:
        _assert_power_result(label, power_of(*args, **kwargs), expected)


def test_default_function_arguments():
    """Test default function arguments.

    Contract for power_of(number, power=2):
    - Inputs: required numeric `number`; optional numeric `power` defaulting to immutable `2`.
    - Output: returns `number ** power` (`int` for integer inputs with `power >= 0`).
    - Mutation/State: none; pure calculation with immutable default and no shared state.
    - Dependencies/I/O: none; built-in exponentiation only.
    """

    # This function power_of can be called in several ways because it has default value for
    # the second argument. First we may call it omitting the second argument at all.
    assert power_of(3) == 9, f'power_of(3): expected 9, got {power_of(3)!r}'
    # We may also want to override the second argument by using the following function calls.
    assert power_of(3, 2) == 9, f'power_of(3, 2): expected 9, got {power_of(3, 2)!r}'
    assert power_of(3, 3) == 27, f'power_of(3, 3): expected 27, got {power_of(3, 3)!r}'


def test_default_function_arguments_neighboring_and_ordinary_inputs():
    """Verify derived neighboring inputs and ordinary positional/keyword calls."""

    _assert_power_cases([
        ('power_of(4)', (4,), {}, 16),
        ('power_of(3, 4)', (3, 4), {}, 81),
        ('power_of(5)', (5,), {}, 25),
        ('power_of(2, 5)', (2, 5), {}, 32),
        ('power_of(number=5, power=3)', (), {'number': 5, 'power': 3}, 125),
    ])


def test_default_function_arguments_smallest_supported_inputs():
    """Verify non-negative integer domain lower boundaries for base and exponent."""

    _assert_power_cases([
        ('power_of(0)', (0,), {}, 0),
        ('power_of(0, 0)', (0, 0), {}, 1),
        ('power_of(1, 0)', (1, 0), {}, 1),
        ('power_of(0, 1)', (0, 1), {}, 0),
    ])


def test_default_function_arguments_repeated_value_and_domain_boundary():
    """Verify repeated-value inputs, default equivalence, and signed base boundaries."""

    _assert_power_cases([
        ('power_of(2, 2)', (2, 2), {}, 4),
        ('power_of(2)', (2,), {}, 4),
        ('power_of(1, 1)', (1, 1), {}, 1),
        ('power_of(-2)', (-2,), {}, 4),
        ('power_of(-2, 3)', (-2, 3), {}, -8),
    ])


def test_default_function_arguments_no_observable_mutation():
    """Verify default arguments, caller bindings, and repeated calls remain isolated."""

    _assert_power_result('initial power_of.__defaults__', power_of.__defaults__, (2,))

    base = 3
    exponent = 4
    _assert_power_result('first default call power_of(3)', power_of(base), 9)
    _assert_power_result('overridden call power_of(3, 4)', power_of(base, exponent), 81)
    _assert_power_result('repeated default call power_of(3)', power_of(base), 9)
    _assert_power_result('caller base unchanged', base, 3)
    _assert_power_result('caller exponent unchanged', exponent, 4)
    _assert_power_result('post-call power_of.__defaults__', power_of.__defaults__, (2,))
