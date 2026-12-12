"""Dictionaries.

@see: https://docs.python.org/3/tutorial/datastructures.html#dictionaries
@see: https://www.w3schools.com/python/python_dictionaries.asp

A dictionary is a collection which is unordered, changeable and indexed. In Python dictionaries are
written with curly brackets, and they have keys and values.

Dictionaries are sometimes found in other languages as “associative memories” or “associative
arrays”. Unlike sequences, which are indexed by a range of numbers, dictionaries are indexed by
keys, which can be any immutable type; strings and numbers can always be keys. Tuples can be used
as keys if they contain only strings, numbers, or tuples; if a tuple contains any mutable object
either directly or indirectly, it cannot be used as a key. You can’t use lists as keys, since
lists can be modified in place using index assignments, slice assignments, or methods like append()
and extend().

It is best to think of a dictionary as a set of key: value pairs, with the requirement that the
keys are unique (within one dictionary). A pair of braces creates an empty dictionary: {}.
Placing a comma-separated list of key:value pairs within the braces adds initial key:value pairs
to the dictionary; this is also the way dictionaries are written on output.
"""


def test_dictionary():
    """Dictionary"""

    fruits_dictionary = {
        'cherry': 'red',
        'apple': 'green',
        'banana': 'yellow',
    }

    assert isinstance(fruits_dictionary, dict)

    # You may access set elements by keys.
    assert fruits_dictionary['apple'] == 'green'
    assert fruits_dictionary['banana'] == 'yellow'
    assert fruits_dictionary['cherry'] == 'red'

    # To check whether a single key is in the dictionary, use the in keyword.
    assert 'apple' in fruits_dictionary
    assert 'pineapple' not in fruits_dictionary

    # Change the apple color to "red".
    fruits_dictionary['apple'] = 'red'

    # Add new key/value pair to the dictionary
    fruits_dictionary['pineapple'] = 'yellow'
    assert fruits_dictionary['pineapple'] == 'yellow'

    # Performing list(d) on a dictionary returns a list of all the keys used in the dictionary,
    # in insertion order (if you want it sorted, just use sorted(d) instead).
    assert list(fruits_dictionary) == ['cherry', 'apple', 'banana', 'pineapple']
    assert sorted(fruits_dictionary) == ['apple', 'banana', 'cherry', 'pineapple']

    # It is also possible to delete a key:value pair with del.
    del fruits_dictionary['pineapple']
    assert list(fruits_dictionary) == ['cherry', 'apple', 'banana']

    # The dict() constructor builds dictionaries directly from sequences of key-value pairs.
    dictionary_via_constructor = dict([('sape', 4139), ('guido', 4127), ('jack', 4098)])

    assert dictionary_via_constructor['sape'] == 4139
    assert dictionary_via_constructor['guido'] == 4127
    assert dictionary_via_constructor['jack'] == 4098

    # In addition, dict comprehensions can be used to create dictionaries from arbitrary key
    # and value expressions:
    dictionary_via_expression = {x: x**2 for x in (2, 4, 6)}
    assert dictionary_via_expression[2] == 4
    assert dictionary_via_expression[4] == 16
    assert dictionary_via_expression[6] == 36

    # When the keys are simple strings, it is sometimes easier to specify pairs using
    # keyword arguments.
    dictionary_for_string_keys = dict(sape=4139, guido=4127, jack=4098)
    assert dictionary_for_string_keys['sape'] == 4139
    assert dictionary_for_string_keys['guido'] == 4127
    assert dictionary_for_string_keys['jack'] == 4098


ANCHOR_FRUIT_PAIRS = (
    ('cherry', 'red'),
    ('apple', 'green'),
    ('banana', 'yellow'),
)


def build_fruits_dictionary():
    """Return a fresh copy of the anchor fruits dictionary from test_dictionary."""
    return dict(ANCHOR_FRUIT_PAIRS)


def is_supported_dictionary_key(key):
    """Model docstring key-hashability rules without calling hash() or dict."""
    if isinstance(key, (str, int, float, bool, bytes, type(None))):
        return True
    if isinstance(key, tuple):
        return all(is_supported_dictionary_key(item) for item in key)
    return False


def independent_dict_query(pairs, key, mode='lookup', default=None):
    """Independently compute dict lookup, membership, get, or delete on (k, v) pairs."""
    if not is_supported_dictionary_key(key):
        raise TypeError(f"unhashable type: '{type(key).__name__}'")

    entries = []
    for entry_key, entry_value in pairs:
        replaced = False
        for idx, (existing_key, _) in enumerate(entries):
            if existing_key == entry_key:
                entries[idx] = (entry_key, entry_value)
                replaced = True
                break
        if not replaced:
            entries.append((entry_key, entry_value))

    found_index = None
    for idx, (existing_key, _) in enumerate(entries):
        if existing_key == key:
            found_index = idx
            break

    if mode == 'contains':
        return found_index is not None
    if mode == 'get':
        return entries[found_index][1] if found_index is not None else default
    if mode == 'lookup':
        if found_index is None:
            raise KeyError(key)
        return entries[found_index][1]
    if mode == 'delete':
        if found_index is None:
            raise KeyError(key)
        return entries[:found_index] + entries[found_index + 1:]
    raise ValueError(f'Unsupported mode: {mode!r}')


def _assert_raises_exact(expected_exc_type, fn, *args, **kwargs):
    """Execute fn(*args, **kwargs) and assert exact expected exception type."""
    try:
        result = fn(*args, **kwargs)
    except expected_exc_type as exc:
        assert type(exc) is expected_exc_type, (
            f'expected exact {expected_exc_type.__name__}, got {type(exc).__name__}'
        )
        return exc
    raise AssertionError(
        f'expected {expected_exc_type.__name__}, but call succeeded with {result!r}'
    )


def _assert_dict_state_preserved(target_dict, expected_id, expected_pairs):
    """Verify caller-owned dictionary keeps its identity, items, and insertion order."""
    expected_list = list(expected_pairs)
    expected_keys = [key for key, _ in expected_list]
    assert isinstance(target_dict, dict), (
        f'expected dict instance, got {type(target_dict).__name__}'
    )
    assert id(target_dict) == expected_id, (
        f'caller dictionary identity changed: expected {expected_id}, got {id(target_dict)}'
    )
    assert list(target_dict.items()) == expected_list, (
        f'caller dictionary items mutated: expected {expected_list!r}, '
        f'got {list(target_dict.items())!r}'
    )
    assert list(target_dict) == expected_keys, (
        f'caller dictionary key order changed: expected {expected_keys!r}, '
        f'got {list(target_dict)!r}'
    )


def _assert_ordinary_valid_calls_succeed(fruits_dict):
    """Confirm ordinary valid lookups and test_dictionary() still succeed after failures."""
    assert fruits_dict['apple'] == 'green', (
        f"expected fruits_dict['apple'] == 'green', got {fruits_dict['apple']!r}"
    )
    assert fruits_dict['banana'] == 'yellow', (
        f"expected fruits_dict['banana'] == 'yellow', got {fruits_dict['banana']!r}"
    )
    assert fruits_dict['cherry'] == 'red', (
        f"expected fruits_dict['cherry'] == 'red', got {fruits_dict['cherry']!r}"
    )
    assert 'apple' in fruits_dict, "expected 'apple' in fruits_dict to be True"
    assert test_dictionary() is None, 'expected test_dictionary() to return None'


def _lookup_subscript(mapping, key):
    """Look up `key` in `mapping` via subscript syntax `mapping[key]`."""
    return mapping[key]


def _contains_key(mapping, key):
    """Check key membership via `key in mapping`."""
    return key in mapping


def _assign_key(mapping, key, value):
    """Assign `mapping[key] = value`."""
    mapping[key] = value


def _delete_key(mapping, key):
    """Delete `key` from `mapping` via `del mapping[key]`."""
    del mapping[key]


def _make_single_entry_dict(key, value):
    """Construct a one-entry dict literal `{key: value}`."""
    return {key: value}


def test_dictionary_anchors_and_neighboring_inputs():
    """Verify source anchors and derived neighboring inputs against independent model."""
    fruits_dictionary = build_fruits_dictionary()
    assert isinstance(fruits_dictionary, dict) is True
    assert fruits_dictionary['apple'] == 'green'
    assert fruits_dictionary['banana'] == 'yellow'
    assert fruits_dictionary['apple'] == independent_dict_query(ANCHOR_FRUIT_PAIRS, 'apple')
    assert fruits_dictionary['banana'] == independent_dict_query(ANCHOR_FRUIT_PAIRS, 'banana')

    # Neighbor 1: adjacent key in the anchor dictionary ('cherry').
    assert fruits_dictionary['cherry'] == 'red'
    assert independent_dict_query(ANCHOR_FRUIT_PAIRS, 'cherry') == 'red'
    assert ('cherry' in fruits_dictionary) is True
    assert independent_dict_query(ANCHOR_FRUIT_PAIRS, 'cherry', mode='contains') is True

    # Neighbor 2: step the anchor dict by inserting one neighboring pair ('date': 'brown').
    neighbor_pairs = ANCHOR_FRUIT_PAIRS + (('date', 'brown'),)
    neighbor_dict = dict(fruits_dictionary, date='brown')
    assert neighbor_dict['date'] == independent_dict_query(neighbor_pairs, 'date') == 'brown'
    assert neighbor_dict['apple'] == independent_dict_query(neighbor_pairs, 'apple') == 'green'
    assert neighbor_dict['banana'] == independent_dict_query(neighbor_pairs, 'banana') == 'yellow'
    assert list(neighbor_dict) == ['cherry', 'apple', 'banana', 'date']
    assert sorted(neighbor_dict) == ['apple', 'banana', 'cherry', 'date']

    # Neighbor 3: update anchor key 'apple' -> 'red' (#L45) and step comprehension (#L69).
    updated_pairs = (('cherry', 'red'), ('apple', 'red'), ('banana', 'yellow'))
    updated_dict = build_fruits_dictionary()
    updated_dict['apple'] = 'red'
    assert updated_dict['apple'] == independent_dict_query(updated_pairs, 'apple') == 'red'
    assert updated_dict['banana'] == independent_dict_query(updated_pairs, 'banana') == 'yellow'
    stepped_squares = {x: x ** 2 for x in (1, 3, 5)}
    assert stepped_squares == {1: 1, 3: 9, 5: 25}

    # Neighbor 4: smallest immutable tuple key (1,) documented at #L11-L12.
    tuple_key_dict = {(1,): 'one'}
    assert tuple_key_dict[(1,)] == 'one'
    assert independent_dict_query([((1,), 'one')], (1,)) == 'one'


def test_dictionary_total_absent_and_empty_branches():
    """Exercise total absent-key (#L42) and empty-dict (#L18) cases without exceptions."""
    fruits_dictionary = build_fruits_dictionary()
    fruits_id = id(fruits_dictionary)

    for absent_key in ('', 'pineapple', 'apricot'):
        assert (absent_key in fruits_dictionary) is False
        assert (absent_key not in fruits_dictionary) is True
        assert independent_dict_query(ANCHOR_FRUIT_PAIRS, absent_key, mode='contains') is False
        assert fruits_dictionary.get(absent_key) is None
        assert independent_dict_query(ANCHOR_FRUIT_PAIRS, absent_key, mode='get') is None
        assert fruits_dictionary.get(absent_key, 'missing') == 'missing'
        assert (
            independent_dict_query(
                ANCHOR_FRUIT_PAIRS, absent_key, mode='get', default='missing'
            )
            == 'missing'
        )

    _assert_dict_state_preserved(fruits_dictionary, fruits_id, ANCHOR_FRUIT_PAIRS)
    _assert_ordinary_valid_calls_succeed(fruits_dictionary)

    # Empty dictionary contract (#L18: "{}").
    empty_dict = {}
    empty_id = id(empty_dict)
    assert isinstance(empty_dict, dict) is True
    assert len(empty_dict) == 0
    assert list(empty_dict) == []
    assert sorted(empty_dict) == []
    assert ('' in empty_dict) is False
    assert ('apple' in empty_dict) is False
    assert empty_dict.get('') is None
    assert empty_dict.get('apple', 'fallback') == 'fallback'
    assert independent_dict_query((), '', mode='contains') is False
    assert independent_dict_query((), '', mode='get') is None
    _assert_dict_state_preserved(empty_dict, empty_id, ())
    _assert_ordinary_valid_calls_succeed(fruits_dictionary)


def test_dictionary_missing_key_lookup_and_delete_failures():
    """Exercise missing-key KeyError branches at #L36-L38 (lookup) and #L57 (delete)."""
    fruits_dictionary = build_fruits_dictionary()
    fruits_id = id(fruits_dictionary)

    # Subscript lookup failure branch (#L36-L38) with smallest missing key '' and 'pineapple'.
    for missing_key in ('', 'pineapple', 'apricot'):
        exc = _assert_raises_exact(KeyError, _lookup_subscript, fruits_dictionary, missing_key)
        assert exc.args == (missing_key,), (
            f'expected KeyError args {(missing_key,)!r}, got {exc.args!r}'
        )
        oracle_exc = _assert_raises_exact(
            KeyError, independent_dict_query, ANCHOR_FRUIT_PAIRS, missing_key, mode='lookup'
        )
        assert oracle_exc.args == (missing_key,)
        _assert_dict_state_preserved(fruits_dictionary, fruits_id, ANCHOR_FRUIT_PAIRS)

    # Empty dictionary subscript lookup failure (#L18 + #L36).
    empty_dict = {}
    empty_id = id(empty_dict)
    empty_exc = _assert_raises_exact(KeyError, _lookup_subscript, empty_dict, '')
    assert empty_exc.args == ('',)
    _assert_dict_state_preserved(empty_dict, empty_id, ())
    _assert_ordinary_valid_calls_succeed(fruits_dictionary)

    # Key deletion failure branch (#L57) for smallest missing key '' and post-delete repeat.
    del_empty_exc = _assert_raises_exact(KeyError, _delete_key, fruits_dictionary, '')
    assert del_empty_exc.args == ('',)
    _assert_dict_state_preserved(fruits_dictionary, fruits_id, ANCHOR_FRUIT_PAIRS)

    fruits_dictionary['pineapple'] = 'yellow'
    del fruits_dictionary['pineapple']
    _assert_dict_state_preserved(fruits_dictionary, fruits_id, ANCHOR_FRUIT_PAIRS)

    del_repeat_exc = _assert_raises_exact(KeyError, _delete_key, fruits_dictionary, 'pineapple')
    assert del_repeat_exc.args == ('pineapple',)
    oracle_del_exc = _assert_raises_exact(
        KeyError, independent_dict_query, ANCHOR_FRUIT_PAIRS, 'pineapple', mode='delete'
    )
    assert oracle_del_exc.args == ('pineapple',)
    _assert_dict_state_preserved(fruits_dictionary, fruits_id, ANCHOR_FRUIT_PAIRS)

    # Ordinary valid read, write/delete lifecycle, and test_dictionary() still succeed.
    fruits_dictionary['date'] = 'brown'
    assert fruits_dictionary['date'] == 'brown'
    del fruits_dictionary['date']
    _assert_dict_state_preserved(fruits_dictionary, fruits_id, ANCHOR_FRUIT_PAIRS)
    _assert_ordinary_valid_calls_succeed(fruits_dictionary)


def test_dictionary_unhashable_key_rejection():
    """Exercise documented unhashable-key TypeError rejection (#L11-L15) and state safety."""
    fruits_dictionary = build_fruits_dictionary()
    fruits_id = id(fruits_dictionary)

    bad_list = []
    bad_tuple = ([],)
    bad_list_id = id(bad_list)
    bad_tuple_id = id(bad_tuple)

    for bad_key in (bad_list, bad_tuple):
        oracle_exc = _assert_raises_exact(
            TypeError, independent_dict_query, ANCHOR_FRUIT_PAIRS, bad_key, mode='lookup'
        )
        assert 'unhashable type' in str(oracle_exc)

        for probe in (
            lambda key=bad_key: _lookup_subscript(fruits_dictionary, key),
            lambda key=bad_key: _contains_key(fruits_dictionary, key),
            lambda key=bad_key: fruits_dictionary.get(key),
            lambda key=bad_key: _assign_key(fruits_dictionary, key, 'x'),
            lambda key=bad_key: _delete_key(fruits_dictionary, key),
            lambda key=bad_key: _make_single_entry_dict(key, 'x'),
        ):
            exc = _assert_raises_exact(TypeError, probe)
            assert 'unhashable type' in str(exc), f'unexpected TypeError message: {exc!r}'

    assert bad_list == [] and id(bad_list) == bad_list_id
    assert bad_tuple == ([],) and id(bad_tuple) == bad_tuple_id
    _assert_dict_state_preserved(fruits_dictionary, fruits_id, ANCHOR_FRUIT_PAIRS)
    _assert_ordinary_valid_calls_succeed(fruits_dictionary)
    assert {(1,): 'one'}[(1,)] == 'one'
