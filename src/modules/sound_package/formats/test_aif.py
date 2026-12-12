"""Focused tests for src/modules/sound_package/formats/aif.py."""

import builtins
import dis
import inspect
import os
import random
import socket
import sys
from unittest.mock import patch

from . import aif
from .aif import aif_read


# Preconditions established directly in src/modules/sound_package/formats/aif.py:
# - Line 4 (`def aif_read():`): fixed zero-argument domain; >= 1 arg raises TypeError.
# - Line 5 (`"""AIF file reading function mock"""`): in-memory mock; no external I/O.
# - Line 6 (`return 'Read from AIF file'`): returns constant 18-char ASCII str.
PRECONDITION_SOURCE_LINES = {
    'arity_zero': 'src/modules/sound_package/formats/aif.py#L4',
    'mock_no_io': 'src/modules/sound_package/formats/aif.py#L5',
    'constant_return': 'src/modules/sound_package/formats/aif.py#L6',
}

# Literal inputs and independently calculated expected outputs written before any edits.
SMALLEST_VALID_INPUT = {
    'args': (),
    'kwargs': {},
    'repeat_count': 1,
    'precondition_line': PRECONDITION_SOURCE_LINES['arity_zero'],
}
SMALLEST_EXPECTED_OUTPUT = 'Read from AIF file'
SMALLEST_EXPECTED_BATCH = ('Read from AIF file',)

ORDINARY_VALID_INPUT = {
    'args': (),
    'kwargs': {},
    'repeat_count': 5,
    'precondition_line': PRECONDITION_SOURCE_LINES['arity_zero'],
}
ORDINARY_EXPECTED_OUTPUT = (
    'Read from AIF file',
    'Read from AIF file',
    'Read from AIF file',
    'Read from AIF file',
    'Read from AIF file',
)

INDEPENDENT_ASCII_CODES = (
    82, 101, 97, 100, 32,
    102, 114, 111, 109, 32,
    65, 73, 70, 32,
    102, 105, 108, 101,
)


def _independent_expected_aif_string():
    """Independently compute expected string from ASCII codes without calling aif_read."""
    return ''.join(chr(code) for code in INDEPENDENT_ASCII_CODES)


def test_aif_read_smallest_and_ordinary_fixtures():
    """Smallest valid input (1 call) and ordinary input (5 unpacked calls) match literals."""
    signature = inspect.signature(aif_read)
    assert list(signature.parameters) == []

    # Smallest valid input: zero-arg single call (precondition: aif.py#L4, output: aif.py#L6).
    smallest_actual = aif_read(
        *SMALLEST_VALID_INPUT['args'],
        **dict(SMALLEST_VALID_INPUT['kwargs']),
    )
    assert isinstance(smallest_actual, str)
    assert smallest_actual == SMALLEST_EXPECTED_OUTPUT
    assert (smallest_actual,) == SMALLEST_EXPECTED_BATCH
    assert len(smallest_actual) == 18

    # Ordinary valid input: 5 fresh unpacked zero-arg calls (precondition: aif.py#L4).
    ordinary_actual = tuple(
        aif_read(*ORDINARY_VALID_INPUT['args'], **dict(ORDINARY_VALID_INPUT['kwargs']))
        for _ in range(ORDINARY_VALID_INPUT['repeat_count'])
    )
    assert ordinary_actual == ORDINARY_EXPECTED_OUTPUT


def test_aif_read_unsupported_argument_preconditions():
    """Passing positional or keyword args violates aif.py#L4 and raises TypeError."""
    try:
        aif_read('sample.aif')  # pylint: disable=too-many-function-args
    except TypeError as exc:
        assert '0 positional arguments' in str(exc)
    else:
        raise AssertionError('Expected TypeError for positional argument')

    try:
        aif_read(path='sample.aif')  # pylint: disable=unexpected-keyword-arg
    except TypeError as exc:
        assert 'unexpected keyword argument' in str(exc)
    else:
        raise AssertionError('Expected TypeError for keyword argument')

    # Valid call still succeeds after rejected calls.
    assert aif_read() == 'Read from AIF file'


def test_aif_read_pure_no_mutation_and_mocked_io():
    """aif_read executes with external I/O blocked and causes no state mutation."""
    def _blocked(api_name):
        def _raiser(*_args, **_kwargs):
            raise AssertionError(f'Blocked unmocked external I/O call: {api_name}')
        return _raiser

    assert aif_read.__defaults__ is None
    assert aif_read.__kwdefaults__ is None
    before_globals = dict(aif.__dict__)

    with (
        patch.object(builtins, 'open', _blocked('builtins.open')),
        patch.object(builtins, 'input', _blocked('builtins.input')),
        patch.object(builtins, 'print', _blocked('builtins.print')),
        patch.object(os, 'scandir', _blocked('os.scandir')),
        patch.object(os, 'listdir', _blocked('os.listdir')),
        patch.object(os, 'stat', _blocked('os.stat')),
        patch.object(os, 'lstat', _blocked('os.lstat')),
        patch.object(os, 'getcwd', _blocked('os.getcwd')),
        patch.object(socket, 'socket', _blocked('socket.socket')),
    ):
        fresh_kwargs = {}
        first = aif_read(*(), **fresh_kwargs)
        second = aif_read(*(), **fresh_kwargs)

    assert fresh_kwargs == {}
    assert first == 'Read from AIF file'
    assert second == 'Read from AIF file'
    assert dict(aif.__dict__) == before_globals


def test_aif_read_independent_oracle_and_bytecode():
    """Verify compiled bytecode constants and independent ASCII oracle match aif.py#L6."""
    expected = _independent_expected_aif_string()
    assert expected == 'Read from AIF file'
    assert aif_read() == expected

    opnames = [instr.opname for instr in dis.Bytecode(aif_read)]
    assert 'LOAD_CONST' in opnames
    assert 'RETURN_VALUE' in opnames
    assert 'Read from AIF file' in aif_read.__code__.co_consts


def _measure_trace_opcodes(fresh_inputs):
    """Run aif_read across fresh_inputs under sys.settrace and return (outputs, opcodes)."""
    outputs = [None] * len(fresh_inputs)
    opcode_count = 0

    def _tracer(frame, event, _arg):
        nonlocal opcode_count
        if frame.f_code is aif_read.__code__:
            frame.f_trace_opcodes = True
            if event == 'opcode':
                opcode_count += 1
            return _tracer
        return None

    sys.settrace(_tracer)
    try:
        for idx, (args, kwargs) in enumerate(fresh_inputs):
            outputs[idx] = aif_read(*args, **kwargs)
    finally:
        sys.settrace(None)
    return outputs, opcode_count


def test_aif_read_scaling_operation_counts():
    """Operation count scales linearly across 3 batch sizes (O(1) per single call)."""
    rng = random.Random(30009)
    expected = _independent_expected_aif_string()
    sizes = (10, 100, 1000)
    observed_opcodes = []

    for size in sizes:
        fresh_inputs = [((), {}) for _ in range(size)]
        rng.shuffle(fresh_inputs)
        outputs, opcode_count = _measure_trace_opcodes(fresh_inputs)

        # Output correctness checked outside the traced interval.
        assert len(outputs) == size
        assert all(item == expected and isinstance(item, str) for item in outputs)
        assert opcode_count == 2 * size
        observed_opcodes.append(opcode_count)

    assert observed_opcodes == [20, 200, 2000]
