"""Bitwise operators

@see: https://www.w3schools.com/python/python_operators.asp

Bitwise operators manipulate numbers on bit level.
"""


def test_bitwise_operators():
    """Verify bitwise operators from anchor inputs through XOR rebinding to None.

    Inputs are integer literals ``5`` (``0b0101``) and ``3`` (``0b0011``) in an
    empty local frame. Anchor checks ``5 & 3 == 1`` (shared bit 0),
    ``5 | 3 == 7`` (union of bits 2..0), and two's-complement ``~5 == -6``
    (``-(5 + 1)``) run as pure expressions without mutating local bindings.

    The decisive state transition occurs at ``number = 5; number ^= 3``: XOR
    clears shared bit 0 and sets bit 1, rebinding local ``number`` from ``5``
    (``0b0101``) to ``6`` (``0b0110``). That ``number == 6`` local state persists
    across the trailing shift assertions (``5 >> 1 == 2``, ``5 >> 2 == 1``,
    ``5 << 1 == 10``, ``5 << 2 == 20``) until the function returns ``None``.
    Stepping left operand ``5`` to neighboring input ``6`` (``0b0110``) flips
    the low two bits (``01 -> 10``), shifting ``6 & 3`` to bit 1 (``2``),
    keeping ``6 | 3`` at ``7``, and moving ``~6`` to ``-7``.

    Worked example:
        >>> from src.operators.test_bitwise import test_bitwise_operators
        >>> lhs, rhs = 5, 3
        >>> (f'{lhs:#06b}', f'{rhs:#06b}')
        ('0b0101', '0b0011')
        >>> (lhs & rhs, f'{lhs & rhs:#06b}', lhs | rhs, f'{lhs | rhs:#06b}', ~lhs)
        (1, '0b0001', 7, '0b0111', -6)
        >>> number = lhs
        >>> number ^= rhs
        >>> (number, f'{number:#06b}')
        (6, '0b0110')
        >>> neighbor = lhs + 1
        >>> (neighbor & rhs, f'{neighbor & rhs:#06b}', neighbor | rhs, ~neighbor)
        (2, '0b0010', 7, -7)
        >>> repr(test_bitwise_operators())
        'None'
    """

    # AND
    # Sets each bit to 1 if both bits are 1.
    #
    # Example:
    # 5 = 0b0101
    # 3 = 0b0011
    assert 5 & 3 == 1  # 0b0001

    # OR
    # Sets each bit to 1 if one of two bits is 1.
    #
    # Example:
    # 5 = 0b0101
    # 3 = 0b0011
    assert 5 | 3 == 7  # 0b0111

    # NOT
    # Inverts all the bits.
    assert ~5 == -6

    # XOR
    # Sets each bit to 1 if only one of two bits is 1.
    #
    # Example:
    # 5 = 0b0101
    # 3 = 0b0011
    number = 5  # 0b0101
    number ^= 3  # 0b0011
    assert 5 ^ 3 == 6  # 0b0110

    # Signed right shift
    # Shift right by pushing copies of the leftmost bit in from the left, and let the rightmost
    # bits fall off.
    #
    # Example:
    # 5 = 0b0101
    assert 5 >> 1 == 2  # 0b0010
    assert 5 >> 2 == 1  # 0b0001

    # Zero fill left shift
    # Shift left by pushing zeros in from the right and let the leftmost bits fall off.
    #
    # Example:
    # 5 = 0b0101
    assert 5 << 1 == 10  # 0b1010
    assert 5 << 2 == 20  # 0b10100
