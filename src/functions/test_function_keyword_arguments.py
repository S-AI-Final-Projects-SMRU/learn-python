"""Keyword Arguments

@see: https://docs.python.org/3/tutorial/controlflow.html#keyword-arguments

Functions can be called using keyword arguments of the form kwarg=value.
"""

import pytest


def parrot(voltage, state='a stiff', action='voom', parrot_type='Norwegian Blue'):
    """Example of multi-argument function

    This function accepts one required argument (voltage) and three optional arguments
    (state, action, and type).
    """

    message = 'This parrot wouldn\'t ' + action + ' '
    message += 'if you put ' + str(voltage) + ' volts through it. '
    message += 'Lovely plumage, the ' + parrot_type + '. '
    message += 'It\'s ' + state + '!'

    return message


def test_function_keyword_arguments():
    """Test calling function with specifying keyword arguments.

    Contract for parrot(voltage, state='a stiff', action='voom', parrot_type='Norwegian Blue'):
    - Inputs: required `voltage` (formatted with `str(voltage)`); optional `str` arguments
      `state='a stiff'`, `action='voom'`, `parrot_type='Norwegian Blue'`.
    - Output: returns formatted `str`:
      "This parrot wouldn't <action> if you put <str(voltage)> volts through it. "
      "Lovely plumage, the <parrot_type>. It's <state>!"
    - Mutation/State: none; pure string construction with immutable `str` defaults.
    - Dependencies/I/O: none; built-in `str()` and `+` concatenation only.

    Boundary Table (citing #L11-L119):
    - Arity (#L11-L73): min 1 arg (valid) vs 0 args -> TypeError; max 4 args (valid) vs
      5 positional args -> TypeError.
    - Keyword Names/Duplicates (#L47-L97): any valid parameter order (valid) vs unknown keyword
      or duplicate binding -> TypeError.
    - Pos/Kw Order (#L60-L88): positional before keyword (valid) vs positional after keyword ->
      SyntaxError.
    - Smallest Domain (#L11-L48): voltage=0/1 and empty optional strings '' (valid); undefined
      numeric sign/float rejections are not imposed.
    - Unpacking / Variadic (#L11-L23, #L99-L119): empty *()/**{} unpacking preserves defaults;
      *arguments/**keywords capture is asserted directly inside test_function_keyword_arguments.
    """

    # The parrot function accepts one required argument (voltage) and three optional arguments
    # (state, action, and type). This function can be called in any of the following ways:

    message = (
        "This parrot wouldn't voom if you put 1000 volts through it. "
        "Lovely plumage, the Norwegian Blue. "
        "It's a stiff!"
    )
    # 1 positional argument
    assert parrot(1000) == message
    # 1 keyword argument
    assert parrot(voltage=1000) == message

    message = (
        "This parrot wouldn't VOOOOOM if you put 1000000 volts through it. "
        "Lovely plumage, the Norwegian Blue. "
        "It's a stiff!"
    )
    # 2 keyword arguments
    assert parrot(voltage=1000000, action='VOOOOOM') == message
    # 2 keyword arguments
    assert parrot(action='VOOOOOM', voltage=1000000) == message

    # 3 positional arguments
    message = (
        "This parrot wouldn't jump if you put 1000000 volts through it. "
        "Lovely plumage, the Norwegian Blue. "
        "It's bereft of life!"
    )
    assert parrot(1000000, 'bereft of life', 'jump') == message

    # 1 positional, 1 keyword
    message = (
        "This parrot wouldn't voom if you put 1000 volts through it. "
        "Lovely plumage, the Norwegian Blue. "
        "It's pushing up the daisies!"
    )
    assert parrot(1000, state='pushing up the daisies') == message

    # But all the following calls would be invalid.

    with pytest.raises(Exception):
        # Required argument missing.
        # pylint: disable=no-value-for-parameter
        parrot()

    # Non-keyword argument after a keyword argument.
    # parrot(voltage=5.0, 'dead')

    with pytest.raises(Exception):
        # pylint: disable=redundant-keyword-arg
        parrot(110, voltage=220)

    with pytest.raises(Exception):
        # unknown keyword argument
        # pylint: disable=unexpected-keyword-arg,no-value-for-parameter
        parrot(actor='John Cleese')

    # In a function call, keyword arguments must follow positional arguments. All the keyword
    # arguments passed must match one of the arguments accepted by the function (e.g. actor is not
    # a valid argument for the parrot function), and their order is not important. This also
    # includes non-optional arguments (e.g. parrot(voltage=1000) is valid too). No argument may
    # receive a value more than once. Here’s an example that fails due to this restriction:
    def function_with_one_argument(number):
        return number

    with pytest.raises(Exception):
        # pylint: disable=redundant-keyword-arg
        function_with_one_argument(0, number=0)

    # When a final formal parameter of the form **name is present, it receives a dictionary
    # containing all keyword arguments except for those corresponding to a formal parameter.
    # This may be combined with a formal parameter of the form *name which receives a tuple
    # containing the positional arguments beyond the formal parameter list.
    # (*name must occur before **name.) For example, if we define a function like this:
    def test_function(first_param, *arguments, **keywords):
        """This function accepts its arguments through "arguments" tuple and keywords dictionary."""
        assert first_param == 'first param'
        assert arguments == ('second param', 'third param')
        assert keywords == {
            'fourth_param_name': 'fourth named param',
            'fifth_param_name': 'fifth named param'
        }

    test_function(
        'first param',
        'second param',
        'third param',
        fourth_param_name='fourth named param',
        fifth_param_name='fifth named param',
    )


def _assert_exact_str(label, actual, expected):
    """Assert exact string equality and type match with expected-vs-actual context."""

    assert isinstance(actual, str) and actual == expected, (
        f'{label}: expected {expected!r}, got {actual!r}'
    )


def test_function_keyword_arguments_neighboring_and_interior():
    """Verify source anchors, independently derived neighbors, and interior calls."""

    _assert_exact_str(
        'anchor_positional_1000',
        parrot(1000),
        "This parrot wouldn't voom if you put 1000 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    _assert_exact_str(
        'anchor_keyword_1000',
        parrot(voltage=1000),
        "This parrot wouldn't voom if you put 1000 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    _assert_exact_str(
        'anchor_keyword_1000000_vooooom',
        parrot(voltage=1000000, action='VOOOOOM'),
        "This parrot wouldn't VOOOOOM if you put 1000000 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    _assert_exact_str(
        'neighbor_positional_1001',
        parrot(1001),
        "This parrot wouldn't voom if you put 1001 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    _assert_exact_str(
        'neighbor_keyword_1001',
        parrot(voltage=1001),
        "This parrot wouldn't voom if you put 1001 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    _assert_exact_str(
        'neighbor_keyword_1000_vooooom',
        parrot(voltage=1000, action='VOOOOOM'),
        "This parrot wouldn't VOOOOOM if you put 1000 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    _assert_exact_str(
        'neighbor_keyword_1000001_vooooom',
        parrot(voltage=1000001, action='VOOOOOM'),
        "This parrot wouldn't VOOOOOM if you put 1000001 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    _assert_exact_str(
        'interior_3_args_with_parrot_type',
        parrot(1000, action='chirp', parrot_type='Macaw'),
        "This parrot wouldn't chirp if you put 1000 volts through it. "
        "Lovely plumage, the Macaw. It's a stiff!",
    )


def test_function_keyword_arguments_supported_boundaries():
    """Verify smallest supported domain, 1-arg min arity, 4-arg max arity, and empty strings."""

    _assert_exact_str(
        'min_arity_zero_voltage_pos',
        parrot(0),
        "This parrot wouldn't voom if you put 0 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    _assert_exact_str(
        'min_arity_zero_voltage_kw',
        parrot(voltage=0),
        "This parrot wouldn't voom if you put 0 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    _assert_exact_str(
        'min_arity_unit_voltage',
        parrot(1),
        "This parrot wouldn't voom if you put 1 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    _assert_exact_str(
        'empty_optional_strings',
        parrot(0, state='', action='', parrot_type=''),
        "This parrot wouldn't  if you put 0 volts through it. "
        "Lovely plumage, the . It's !",
    )
    expected_full = (
        "This parrot wouldn't fly if you put 1000 volts through it. "
        "Lovely plumage, the Macaw. It's resting!"
    )
    _assert_exact_str(
        'max_arity_4_positional',
        parrot(1000, 'resting', 'fly', 'Macaw'),
        expected_full,
    )
    _assert_exact_str(
        'max_arity_4_mixed',
        parrot(1000, 'resting', action='fly', parrot_type='Macaw'),
        expected_full,
    )
    _assert_exact_str(
        'max_arity_4_all_keyword_reordered',
        parrot(parrot_type='Macaw', action='fly', state='resting', voltage=1000),
        expected_full,
    )


def test_function_keyword_arguments_unsupported_boundaries():
    """Verify exact exceptions on the unsupported side of each documented call boundary."""

    with pytest.raises(TypeError, match='voltage'):
        # pylint: disable=no-value-for-parameter
        parrot()

    with pytest.raises(TypeError, match='positional arguments'):
        # pylint: disable=too-many-function-args
        parrot(1000, 'a stiff', 'voom', 'Norwegian Blue', 'extra')

    with pytest.raises(TypeError, match='multiple values'):
        # pylint: disable=redundant-keyword-arg
        parrot(110, voltage=220)

    with pytest.raises(TypeError, match='multiple values'):
        # pylint: disable=redundant-keyword-arg
        parrot(1000, 'sleeping', state='awake')

    with pytest.raises(TypeError, match='unexpected keyword argument'):
        # pylint: disable=unexpected-keyword-arg,no-value-for-parameter
        parrot(actor='John Cleese')

    with pytest.raises(TypeError, match='unexpected keyword argument'):
        # pylint: disable=unexpected-keyword-arg
        parrot(1000, actor='John Cleese')

    with pytest.raises(SyntaxError, match='positional argument follows keyword argument'):
        compile("parrot(voltage=5.0, 'dead')", '<string>', 'eval')


def test_function_keyword_arguments_no_observable_mutation():
    """Verify defaults, caller bindings, and empty */** unpacking stay isolated on parrot."""

    initial_defaults = parrot.__defaults__
    assert initial_defaults == ('a stiff', 'voom', 'Norwegian Blue')

    voltage_val = 1000
    action_val = 'VOOOOOM'
    result = parrot(voltage=voltage_val, action=action_val)
    _assert_exact_str(
        'caller_binding_preservation',
        result,
        "This parrot wouldn't VOOOOOM if you put 1000 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    assert voltage_val == 1000
    assert action_val == 'VOOOOOM'

    empty_extra_args = ()
    empty_extra_kwargs = {}
    _assert_exact_str(
        'empty_unpacking_preserves_defaults',
        parrot(1000, *empty_extra_args, **empty_extra_kwargs),
        "This parrot wouldn't voom if you put 1000 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!",
    )
    assert parrot.__defaults__ == ('a stiff', 'voom', 'Norwegian Blue')
