"""WHILE statement

@see: https://docs.python.org/3/tutorial/controlflow.html
@see: https://docs.python.org/3/reference/compound_stmts.html#the-while-statement

The while loop executes as long as the condition remains true. In Python, like in C, any
non-zero integer value is true; zero is false. The condition may also be a string or list
value, in fact any sequence; anything with a non-zero length is true, empty sequences are
false.

The test used in the example is a simple comparison. The standard comparison operators are
written the same as in C: < (less than), > (greater than), == (equal to), <= (less than or
equal to), >= (greater than or equal to) and != (not equal to).
"""


def test_while_statement():
    """WHILE statement"""

    # Let's raise the number to certain power using while loop.
    number = 2
    power = 5

    result = while_power(number, power)

    # 2^5 = 32
    assert result == 32


def _validate_power_inputs(number, power):
    """Ensure number is numeric (not bool) and power is a non-negative exact int."""
    if isinstance(number, bool) or not isinstance(number, (int, float)):
        raise TypeError(
            f'number must be an int or float (not bool), got {type(number).__name__}'
        )
    if isinstance(power, bool) or not isinstance(power, int):
        raise TypeError(
            f'power must be an exact int (not bool), got {type(power).__name__}'
        )
    if power < 0:
        raise ValueError(f'power must be non-negative, got {power!r}')


def while_power(number, power):
    """Raise `number` to non-negative integer `power` using a while loop.

    Contract:
    - Inputs: exact `int` or `float` `number` (not `bool`), and non-negative exact `int`
      `power` (`>= 0`, not `bool`). Invalid types raise `TypeError`; `power < 0` raises
      `ValueError`.
    - Return value: `number ** power` computed iteratively; returns `1` (`int`) at `power == 0`.
    - Protected conditions:
      1. `while remaining_power > 0:` must be strict `> 0`: `>= 0` breaks `power == 0`
         (e.g., `(2, 0) -> 2` instead of `1`), while `> 1` breaks `power == 1` (`(2, 1) -> 1`).
      2. `result *= number` must multiply by `number`: `result *= 2` passes `(2, 5) == 32`
         but fails non-2 bases such as `(3, 1) -> 2` instead of `3` and `(3, 5) -> 32`.
      3. `remaining_power -= 1` must decrement by `1`: `remaining_power -= 2` passes `(2, 1)`
         but fails `(2, 2) -> 2` instead of `4`.
      4. `return result` must return the accumulated product rather than `number` or `result - 1`.
    - Mutation/State: local-only frame variables; no global or caller-owned state mutated.
    - Dependencies/I/O: none.
    """
    _validate_power_inputs(number, power)

    result = 1
    remaining_power = power

    while remaining_power > 0:
        result *= number
        remaining_power -= 1

    return result


def independent_power_oracle(number, power):
    """Independently compute `number ** power` without using a while loop or `**`."""
    _validate_power_inputs(number, power)
    if power == 0:
        return 1
    half = independent_power_oracle(number, power // 2)
    squared = half * half
    if power % 2 == 0:
        return squared
    return number * squared


def _is_exact_value_and_type(actual, expected):
    """Return True when actual matches expected in value and exact runtime type."""
    return (
        actual == expected
        and isinstance(actual, type(expected))
        and isinstance(expected, type(actual))
        and isinstance(actual, bool) is isinstance(expected, bool)
    )


def _assert_while_power_case(case_name, number, power, expected):
    """Assert `while_power` and `independent_power_oracle` match explicit expected value."""
    actual = while_power(number, power)
    oracle = independent_power_oracle(number, power)
    assert _is_exact_value_and_type(actual, expected), (
        f'{case_name} while_power({number!r}, {power!r}): '
        f'expected {expected!r} ({type(expected).__name__}), '
        f'got {actual!r} ({type(actual).__name__})'
    )
    assert _is_exact_value_and_type(oracle, expected), (
        f'{case_name} oracle({number!r}, {power!r}): '
        f'expected {expected!r} ({type(expected).__name__}), '
        f'got {oracle!r} ({type(oracle).__name__})'
    )


def test_while_statement_anchors_and_neighboring_inputs():
    """Verify source anchor (2, 5) -> 32 and independently calculated neighbors."""
    cases = (
        ('anchor_two_to_five', 2, 5, 32),
        ('neighbor_power_plus_one', 2, 6, 64),
        ('neighbor_power_minus_one', 2, 4, 16),
        ('neighbor_base_plus_one', 3, 5, 243),
        ('neighbor_base_minus_one', 1, 5, 1),
    )
    for case_name, number, power, expected in cases:
        _assert_while_power_case(case_name, number, power, expected)


def test_while_statement_protected_conditions_regression():
    """Focused regression guarding loop boundary, accumulation, step, and return conditions.

    Protected conditions tied to `while_power` (called by `test_while_statement`):
    - `regression_zero_exponent_boundary`: `(2, 0) -> 1` and `(0, 0) -> 1` fail under
      `while remaining_power >= 0:`, `if power <= 0:`, `return number`, or `return result - 1`.
    - `regression_unit_exponent_boundary`: `(2, 1) -> 2` and `(0, 1) -> 0` fail under
      `while remaining_power > 1:` or `result += number`.
    - `regression_non_two_base_accumulation`: `(3, 1) -> 3` and `(3, 5) -> 243` catch
      hardcoded `result *= 2` (which otherwise passes `test_while_statement()`'s `2^5 == 32`).
    - `regression_unit_step_decrement`: `(2, 2) -> 4` and `(-2, 3) -> -8` catch
      `remaining_power -= 2` (which passes `power <= 1`) and verify negative bases.
    """
    regression_cases = (
        ('regression_zero_exponent_boundary_base2', 2, 0, 1),
        ('regression_zero_exponent_boundary_base0', 0, 0, 1),
        ('regression_unit_exponent_boundary_base2', 2, 1, 2),
        ('regression_non_two_base_accumulation_reduced', 3, 1, 3),
        ('regression_unit_exponent_boundary_base0', 0, 1, 0),
        ('regression_unit_step_decrement_even', 2, 2, 4),
        ('regression_non_two_base_accumulation_neighbor', 3, 5, 243),
        ('regression_unit_step_decrement_signed', -2, 3, -8),
        ('regression_float_base', 2.5, 2, 6.25),
    )
    for case_name, number, power, expected in regression_cases:
        _assert_while_power_case(case_name, number, power, expected)

    invalid_cases = (
        ('reject_negative_power', 2, -1, ValueError),
        ('reject_bool_base', True, 2, TypeError),
        ('reject_bool_power', 2, True, TypeError),
        ('reject_float_power', 2, 1.5, TypeError),
    )
    for case_name, number, power, expected_exc in invalid_cases:
        raised = None
        try:
            while_power(number, power)
        except (TypeError, ValueError) as exc:
            raised = exc
        assert raised is not None and isinstance(raised, expected_exc), (
            f'{case_name} while_power({number!r}, {power!r}): '
            f'expected {expected_exc.__name__}, got {raised!r}'
        )


def test_while_statement_repeatability_and_fresh_inputs():
    """Verify repeated calls and fresh equivalent inputs produce identical results."""
    module_keys_before = tuple(sorted(globals()))

    first_run = test_while_statement()
    second_run = test_while_statement()
    assert first_run is None, f'first test_while_statement() returned {first_run!r}'
    assert second_run is None, f'second test_while_statement() returned {second_run!r}'

    fresh_anchor_pairs = (
        ('literal_2_5', 2, 5, 32),
        ('parsed_2_5', int('2'), int('5'), 32),
        ('computed_2_5', 1 + 1, 2 + 3, 32),
        ('float_parsed_2_5', float('2.5'), int('2'), 6.25),
        ('float_computed_2_5', float('5.0') / 2.0, 1 + 1, 6.25),
    )
    for label, number, power, expected in fresh_anchor_pairs:
        _assert_while_power_case(label, number, power, expected)

    fresh_a = float('2.5')
    fresh_b = float('5.0') / 2.0
    assert fresh_a is not fresh_b, (
        'expected distinct float instances for fresh equivalence check'
    )
    assert _is_exact_value_and_type(while_power(fresh_a, 2), while_power(fresh_b, 2)), (
        'fresh equivalent inputs must produce equal results with matching exact type'
    )

    module_keys_after = tuple(sorted(globals()))
    assert module_keys_before == module_keys_after, (
        f'module globals changed: {module_keys_before!r} vs {module_keys_after!r}'
    )
