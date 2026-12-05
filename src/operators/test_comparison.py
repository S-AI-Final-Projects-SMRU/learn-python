"""Comparison operators

@see: https://www.w3schools.com/python/python_operators.asp

Comparison operators are used to compare two values.
"""


COMPARISON_OPERATORS = {
    '==': lambda lhs, rhs: lhs == rhs,
    '!=': lambda lhs, rhs: lhs != rhs,
    '>': lambda lhs, rhs: lhs > rhs,
    '<': lambda lhs, rhs: lhs < rhs,
    '>=': lambda lhs, rhs: lhs >= rhs,
    '<=': lambda lhs, rhs: lhs <= rhs,
}

SMALL_INTEGER_UNIVERSE = (-2, -1, 0, 3, 4, 5, 6, 8)

# Reviewed explicit expected-result table for anchors, neighbors, and small valid inputs.
REVIEWED_COMPARISON_CASES = (
    # Executable source anchors (number = 5).
    ('anchor_eq_5_5', 'source_anchor', 5, '==', 5, True),
    ('anchor_ne_5_3', 'source_anchor', 5, '!=', 3, True),
    ('anchor_gt_5_3', 'source_anchor', 5, '>', 3, True),
    # Remaining assertions in test_comparison_operators (number = 5).
    ('source_lt_5_8', 'source_assertion', 5, '<', 8, True),
    ('source_ge_5_5', 'source_assertion', 5, '>=', 5, True),
    ('source_ge_5_4', 'source_assertion', 5, '>=', 4, True),
    ('source_le_5_5', 'source_assertion', 5, '<=', 5, True),
    ('source_le_5_6', 'source_assertion', 5, '<=', 6, True),
    # Derived neighboring inputs around anchors (number = 6, 4, 3).
    ('neighbor_6_eq_5', 'derived_neighbor', 6, '==', 5, False),
    ('neighbor_6_ne_3', 'derived_neighbor', 6, '!=', 3, True),
    ('neighbor_6_gt_3', 'derived_neighbor', 6, '>', 3, True),
    ('neighbor_6_eq_6', 'derived_neighbor', 6, '==', 6, True),
    ('neighbor_4_eq_5', 'derived_neighbor', 4, '==', 5, False),
    ('neighbor_4_gt_3', 'derived_neighbor', 4, '>', 3, True),
    ('neighbor_3_ne_3', 'derived_neighbor', 3, '!=', 3, False),
    ('neighbor_3_gt_3', 'derived_neighbor', 3, '>', 3, False),
    # Enumerated small valid inputs across all six comparison operators.
    ('small_eq_0_0', 'small_domain', 0, '==', 0, True),
    ('small_eq_neg2_neg2', 'small_domain', -2, '==', -2, True),
    ('small_eq_neg1_1', 'small_domain', -1, '==', 1, False),
    ('small_ne_0_0', 'small_domain', 0, '!=', 0, False),
    ('small_ne_neg1_0', 'small_domain', -1, '!=', 0, True),
    ('small_ne_5_6', 'small_domain', 5, '!=', 6, True),
    ('small_gt_5_5', 'small_domain', 5, '>', 5, False),
    ('small_gt_3_5', 'small_domain', 3, '>', 5, False),
    ('small_gt_0_neg1', 'small_domain', 0, '>', -1, True),
    ('small_gt_neg1_neg5', 'small_domain', -1, '>', -5, True),
    ('small_lt_5_5', 'small_domain', 5, '<', 5, False),
    ('small_lt_8_5', 'small_domain', 8, '<', 5, False),
    ('small_lt_neg5_neg2', 'small_domain', -5, '<', -2, True),
    ('small_lt_0_1', 'small_domain', 0, '<', 1, True),
    ('small_ge_4_5', 'small_domain', 4, '>=', 5, False),
    ('small_ge_0_0', 'small_domain', 0, '>=', 0, True),
    ('small_ge_neg2_neg5', 'small_domain', -2, '>=', -5, True),
    ('small_le_6_5', 'small_domain', 6, '<=', 5, False),
    ('small_le_0_0', 'small_domain', 0, '<=', 0, True),
    ('small_le_neg5_neg2', 'small_domain', -5, '<=', -2, True),
)


def independent_comparison_oracle(lhs, op_symbol, rhs):
    """Calculate integer comparison independently via difference trichotomy.

    Avoids calling test_comparison_operators and avoids Python comparison
    operators (==, !=, >, <, >=, <=) by deriving zero, negative, and positive
    predicates from (lhs - rhs).
    """
    if not (isinstance(lhs, int) and not isinstance(lhs, bool)):
        raise TypeError('lhs must be an exact int (not bool)')
    if not (isinstance(rhs, int) and not isinstance(rhs, bool)):
        raise TypeError('rhs must be an exact int (not bool)')

    diff = lhs - rhs
    is_zero = not bool(diff)
    is_negative = str(diff).startswith('-')
    is_positive = (not is_zero) and (not is_negative)
    outcomes = {
        '==': is_zero,
        '!=': not is_zero,
        '>': is_positive,
        '<': is_negative,
        '>=': is_positive or is_zero,
        '<=': is_negative or is_zero,
    }
    return outcomes[op_symbol]


def _assert_bool_match(label, actual, expected):
    """Assert exact bool equality with explicit expected-vs-actual diagnostics."""
    assert isinstance(actual, bool) and actual == expected, (
        f'{label}: expected {expected!r} ({type(expected).__name__}), '
        f'got {actual!r} ({type(actual).__name__})'
    )


def _assert_reviewed_cases(cases):
    """Cross-check Python comparison operators and the oracle against explicit cases."""
    for case_id, category, lhs, op_symbol, rhs, expected in cases:
        label = f'{case_id} [{category}] ({lhs} {op_symbol} {rhs})'
        actual = COMPARISON_OPERATORS[op_symbol](lhs, rhs)
        oracle_expected = independent_comparison_oracle(lhs, op_symbol, rhs)
        _assert_bool_match(f'{label} operator', actual, expected)
        _assert_bool_match(f'{label} oracle', oracle_expected, expected)


def test_comparison_operators():
    """Comparison operators.

    Contract for test_comparison_operators():
    - Inputs / Domain: takes `0` arguments `()`; exercises Python's six binary comparison
      operators (`==`, `!=`, `>`, `<`, `>=`, `<=`) over integer pairs `(lhs, rhs)` around
      `number = 5`.
    - Return Value: returns `None` once all 8 assertions pass; each comparison yields `bool`.
    - Mutation / State: none observable; binds local `number` to immutable `int` literal `5`
      with no mutable state or cross-call side effects.
    - Dependencies / I/O: none; built-in comparison operators and `assert` only.

    Representative result explanation:
    - Anchor `number = 5` with `number > 3` has difference `5 - 3 = 2` (non-zero, non-negative),
      so `5 > 3` evaluates to `True`.
    - Derived neighbor `number = 6` (`5 + 1`) yields `6 == 5 -> False` (`6 - 5 = 1 != 0`),
      `6 != 3 -> True` (`6 - 3 = 3 != 0`), and `6 > 3 -> True` (`6 - 3 = 3 > 0`).
    """

    # Equal.
    number = 5
    assert number == 5

    # Not equal.
    number = 5
    assert number != 3

    # Greater than.
    number = 5
    assert number > 3

    # Less than.
    number = 5
    assert number < 8

    # Greater than or equal to
    number = 5
    assert number >= 5
    assert number >= 4

    # Less than or equal to
    number = 5
    assert number <= 5
    assert number <= 6


def test_comparison_operators_anchors_and_neighbors():
    """Verify source anchors and derived neighbors against explicit table and oracle."""
    anchor_and_neighbor_cases = [
        case for case in REVIEWED_COMPARISON_CASES
        if case[1] in ('source_anchor', 'source_assertion', 'derived_neighbor')
    ]
    assert len(anchor_and_neighbor_cases) == 16, (
        f'expected 16 anchor/neighbor cases, got {len(anchor_and_neighbor_cases)}'
    )
    _assert_reviewed_cases(anchor_and_neighbor_cases)


def test_comparison_operators_enumerated_small_domain():
    """Verify >=20 small valid cases and exhaustive small-universe oracle agreement."""
    small_cases = [
        case for case in REVIEWED_COMPARISON_CASES
        if case[1] == 'small_domain'
    ]
    assert len(small_cases) == 20, (
        f'expected 20 small_domain cases, got {len(small_cases)}'
    )
    _assert_reviewed_cases(small_cases)

    for lhs in SMALL_INTEGER_UNIVERSE:
        for rhs in SMALL_INTEGER_UNIVERSE:
            results = {}
            for op_symbol, op_fn in COMPARISON_OPERATORS.items():
                actual = op_fn(lhs, rhs)
                oracle_expected = independent_comparison_oracle(lhs, op_symbol, rhs)
                _assert_bool_match(
                    f'grid ({lhs} {op_symbol} {rhs})',
                    actual,
                    oracle_expected,
                )
                results[op_symbol] = actual

            _assert_bool_match(
                f'complement ==/!= for ({lhs}, {rhs})',
                results['=='],
                not results['!='],
            )
            _assert_bool_match(
                f'complement >=/< for ({lhs}, {rhs})',
                results['>='],
                not results['<'],
            )
            _assert_bool_match(
                f'complement <=/> for ({lhs}, {rhs})',
                results['<='],
                not results['>'],
            )


def _verify_fresh_equivalent_run(run_name, values):
    """Verify anchor and neighbor comparisons on fresh equivalent integer values."""
    num_five, num_three, num_eight, num_six = values
    checks = (
        ('==', num_five, num_five, True),
        ('!=', num_five, num_three, True),
        ('>', num_five, num_three, True),
        ('<', num_five, num_eight, True),
        ('==', num_six, num_five, False),
    )
    for op_symbol, lhs, rhs, expected in checks:
        actual = COMPARISON_OPERATORS[op_symbol](lhs, rhs)
        oracle_expected = independent_comparison_oracle(lhs, op_symbol, rhs)
        _assert_bool_match(f'{run_name} {lhs} {op_symbol} {rhs}', actual, expected)
        _assert_bool_match(
            f'{run_name} oracle {lhs} {op_symbol} {rhs}',
            oracle_expected,
            expected,
        )
    assert values == (5, 3, 8, 6), f'{run_name}: operand bindings changed'


def test_comparison_operators_repeated_runs_and_purity():
    """Verify repeated calls and fresh equivalent inputs agree without mutation."""
    first_call_result = test_comparison_operators()
    second_call_result = test_comparison_operators()
    assert first_call_result is None, f'expected None, got {first_call_result!r}'
    assert second_call_result is None, f'expected None, got {second_call_result!r}'

    fresh_runs = (
        ('int_parse', (int('5'), int('3'), int('8'), int('6'))),
        ('arithmetic_expr', (2 + 3, 1 + 2, 4 * 2, 3 * 2)),
    )
    for run_name, values in fresh_runs:
        _verify_fresh_equivalent_run(run_name, values)

    distinct_a = int('1005')
    distinct_b = 1000 + 5
    distinct_c = int('1003')
    assert distinct_a is not distinct_b, (
        'expected distinct int instances for fresh equivalence check'
    )
    _assert_bool_match(
        'distinct_eq',
        distinct_a == distinct_b,
        independent_comparison_oracle(distinct_a, '==', distinct_b),
    )
    _assert_bool_match(
        'distinct_gt',
        distinct_a > distinct_c,
        independent_comparison_oracle(distinct_a, '>', distinct_c),
    )
