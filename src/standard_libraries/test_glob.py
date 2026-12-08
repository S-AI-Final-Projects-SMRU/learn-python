"""File Wildcards.

@see: https://docs.python.org/3/tutorial/stdlib.html#file-wildcards

The glob module provides a function for making file lists from directory wildcard searches:
"""

import fnmatch
import glob
import posixpath
from unittest.mock import patch


ANCHOR_GLOB_PATTERN = 'src/standard_libraries/glob_files/*.txt'
ANCHOR_EXPECTED_PATHS = (
    'src/standard_libraries/glob_files/first_file.txt',
    'src/standard_libraries/glob_files/second_file.txt',
)
CONTROLLED_DIRECTORY_STATE = {
    'src/standard_libraries/glob_files': (
        'first_file.txt',
        'second_file.txt',
        'notes.md',
        '.hidden.txt',
    ),
}
REVIEWED_GLOB_CASES = (
    (
        'anchor_txt_wildcard',
        'source_anchor',
        'src/standard_libraries/glob_files/*.txt',
        (
            'src/standard_libraries/glob_files/first_file.txt',
            'src/standard_libraries/glob_files/second_file.txt',
        ),
    ),
    (
        'neighbor_first_prefix',
        'derived_neighbor',
        'src/standard_libraries/glob_files/first_*.txt',
        ('src/standard_libraries/glob_files/first_file.txt',),
    ),
    (
        'neighbor_second_prefix',
        'derived_neighbor',
        'src/standard_libraries/glob_files/second_*.txt',
        ('src/standard_libraries/glob_files/second_file.txt',),
    ),
    (
        'neighbor_single_char_qmark',
        'derived_neighbor',
        'src/standard_libraries/glob_files/?????_file.txt',
        ('src/standard_libraries/glob_files/first_file.txt',),
    ),
    (
        'neighbor_nonmatching_py_ext',
        'derived_neighbor',
        'src/standard_libraries/glob_files/*.py',
        (),
    ),
    (
        'neighbor_matching_md_ext',
        'derived_neighbor',
        'src/standard_libraries/glob_files/*.md',
        ('src/standard_libraries/glob_files/notes.md',),
    ),
)


def _match_wildcard_segment(pattern, name):
    """Match a single filename against * and ? wildcards without glob or fnmatch."""
    if name.startswith('.') and not pattern.startswith('.'):
        return False

    p_idx = 0
    n_idx = 0
    star_idx = -1
    match_idx = 0
    while n_idx < len(name):
        if p_idx < len(pattern) and (
            pattern[p_idx] == '?' or pattern[p_idx] == name[n_idx]
        ):
            p_idx += 1
            n_idx += 1
        elif p_idx < len(pattern) and pattern[p_idx] == '*':
            star_idx = p_idx
            match_idx = n_idx
            p_idx += 1
        elif star_idx != -1:
            p_idx = star_idx + 1
            match_idx += 1
            n_idx = match_idx
        else:
            return False

    while p_idx < len(pattern) and pattern[p_idx] == '*':
        p_idx += 1
    return p_idx == len(pattern)


def independent_glob_filter(entries_by_dir, pattern):
    """Calculate expected sorted glob matches from an explicit directory map."""
    directory, file_pattern = posixpath.split(pattern)
    entries = entries_by_dir.get(directory, ())
    matches = []
    for entry in entries:
        if _match_wildcard_segment(file_pattern, entry):
            matches.append(posixpath.join(directory, entry) if directory else entry)
    return sorted(matches)


def make_controlled_glob(entries_by_dir, raw_order='forward', call_log=None):
    """Build an in-memory glob.glob replacement backed by isolated state."""
    snapshot = {directory: tuple(entries) for directory, entries in entries_by_dir.items()}

    def _controlled_glob(pattern):
        directory, file_pattern = posixpath.split(pattern)
        matched = []
        for entry in snapshot.get(directory, ()):
            if entry.startswith('.') and not file_pattern.startswith('.'):
                continue
            if fnmatch.fnmatchcase(entry, file_pattern):
                matched.append(posixpath.join(directory, entry) if directory else entry)
        if raw_order == 'reverse':
            matched.reverse()
        if call_log is not None:
            call_log.append((pattern, tuple(matched)))
        return list(matched)

    return _controlled_glob


def _assert_glob_matches(label, glob_fn, pattern, expected_paths):
    """Assert sorted(glob_fn(pattern)) matches sorted(expected_paths)."""
    actual = sorted(glob_fn(pattern))
    expected = sorted(expected_paths)
    assert actual == expected, f'{label} ({pattern}): expected {expected!r}, got {actual!r}'
    return actual


def test_glob(glob_fn=None):
    """File Wildcards."""

    # == operator for lists relies on the order of elements in the list.
    # In some cases (like on Linux Mint, python3.6) the glob() function returns list
    # in reverse order then  it might be expected. Thus lets sort both lists before comparison
    # using sorted() built-in function.
    if glob_fn is None:
        assert sorted(glob.glob('src/standard_libraries/glob_files/*.txt')) == sorted([
            'src/standard_libraries/glob_files/first_file.txt',
            'src/standard_libraries/glob_files/second_file.txt'
        ])
        return

    _assert_glob_matches(
        'test_glob_injected',
        glob_fn,
        ANCHOR_GLOB_PATTERN,
        ANCHOR_EXPECTED_PATHS,
    )


def test_glob_with_controlled_dependency_and_mock():
    """Control external directory state via dependency injection and glob.glob mocking."""
    inject_log = []
    reverse_glob = make_controlled_glob(
        CONTROLLED_DIRECTORY_STATE,
        raw_order='reverse',
        call_log=inject_log,
    )
    inject_result = test_glob(glob_fn=reverse_glob)
    assert inject_result is None, f'injected test_glob expected None, got {inject_result!r}'
    assert inject_log == [
        (
            ANCHOR_GLOB_PATTERN,
            (
                'src/standard_libraries/glob_files/second_file.txt',
                'src/standard_libraries/glob_files/first_file.txt',
            ),
        ),
    ], f'unexpected injected call log: {inject_log!r}'

    patch_log = []
    forward_glob = make_controlled_glob(
        CONTROLLED_DIRECTORY_STATE,
        raw_order='forward',
        call_log=patch_log,
    )
    with patch.object(glob, 'glob', side_effect=forward_glob):
        patch_result = test_glob()
    assert patch_result is None, f'mocked test_glob expected None, got {patch_result!r}'
    assert patch_log == [
        (ANCHOR_GLOB_PATTERN, ANCHOR_EXPECTED_PATHS),
    ], f'unexpected mocked call log: {patch_log!r}'


def test_glob_neighboring_supported_inputs():
    """Verify anchor and derived neighboring inputs against independent expectations."""
    controlled_glob = make_controlled_glob(CONTROLLED_DIRECTORY_STATE, raw_order='reverse')
    for case_id, _category, pattern, expected_paths in REVIEWED_GLOB_CASES:
        independent_expected = independent_glob_filter(CONTROLLED_DIRECTORY_STATE, pattern)
        assert independent_expected == sorted(expected_paths), (
            f'{case_id} oracle mismatch: {independent_expected!r} != {sorted(expected_paths)!r}'
        )
        _assert_glob_matches(case_id, controlled_glob, pattern, expected_paths)


def test_glob_fresh_isolated_runs_and_input_isolation():
    """Run the anchor twice in fresh isolated states and once after another valid input."""
    before_globals = dict(globals())

    fresh_one = make_controlled_glob(CONTROLLED_DIRECTORY_STATE, raw_order='forward')
    fresh_two = make_controlled_glob(CONTROLLED_DIRECTORY_STATE, raw_order='reverse')
    assert test_glob(glob_fn=fresh_one) is None, 'fresh run 1 returned non-None'
    assert test_glob(glob_fn=fresh_two) is None, 'fresh run 2 returned non-None'
    _assert_glob_matches('fresh_run_1', fresh_one, ANCHOR_GLOB_PATTERN, ANCHOR_EXPECTED_PATHS)
    _assert_glob_matches('fresh_run_2', fresh_two, ANCHOR_GLOB_PATTERN, ANCHOR_EXPECTED_PATHS)

    mutable_entries = {
        'src/standard_libraries/glob_files': [
            'first_file.txt',
            'second_file.txt',
            'notes.md',
            '.hidden.txt',
        ],
    }
    isolated_glob = make_controlled_glob(mutable_entries, raw_order='reverse')
    mutable_entries['src/standard_libraries/glob_files'].append('mutated_after_init.txt')

    prior_match = _assert_glob_matches(
        'prior_valid_neighbor',
        isolated_glob,
        'src/standard_libraries/glob_files/first_*.txt',
        ('src/standard_libraries/glob_files/first_file.txt',),
    )
    prior_match.append('src/standard_libraries/glob_files/tampered.txt')
    _assert_glob_matches(
        'prior_valid_empty',
        isolated_glob,
        'src/standard_libraries/glob_files/*.py',
        (),
    )

    assert test_glob(glob_fn=isolated_glob) is None, 'post-neighbor injected run failed'
    with patch.object(glob, 'glob', side_effect=isolated_glob):
        assert test_glob() is None, 'post-neighbor mocked default run failed'
    _assert_glob_matches(
        'post_neighbor_anchor',
        isolated_glob,
        ANCHOR_GLOB_PATTERN,
        ANCHOR_EXPECTED_PATHS,
    )
    assert dict(globals()) == before_globals, 'module globals mutated during glob runs'


def _populate_isolated_glob_dir(root_dir):
    """Create an isolated src/standard_libraries/glob_files fixture directory."""
    glob_dir = root_dir / 'src' / 'standard_libraries' / 'glob_files'
    glob_dir.mkdir(parents=True)
    for filename in ('first_file.txt', 'second_file.txt', 'notes.md', '.hidden.txt'):
        (glob_dir / filename).write_text('', encoding='utf-8')
    nested_dir = glob_dir / 'nested'
    nested_dir.mkdir()
    (nested_dir / 'third_file.txt').write_text('', encoding='utf-8')
    return glob_dir


def test_glob_isolated_temp_filesystem(tmp_path, monkeypatch):
    """Run default test_glob() twice in fresh temp workspaces and after another valid input."""
    workspace_one = tmp_path / 'fresh_one'
    _populate_isolated_glob_dir(workspace_one)
    monkeypatch.chdir(workspace_one)
    assert test_glob() is None, 'isolated temp workspace 1 failed'

    workspace_two = tmp_path / 'fresh_two'
    _populate_isolated_glob_dir(workspace_two)
    monkeypatch.chdir(workspace_two)
    assert test_glob() is None, 'isolated temp workspace 2 failed'

    prior = _assert_glob_matches(
        'temp_neighbor_first',
        glob.glob,
        'src/standard_libraries/glob_files/first_*.txt',
        ('src/standard_libraries/glob_files/first_file.txt',),
    )
    prior.append('src/standard_libraries/glob_files/tampered.txt')
    _assert_glob_matches(
        'temp_neighbor_qmark',
        glob.glob,
        'src/standard_libraries/glob_files/?????_file.txt',
        ('src/standard_libraries/glob_files/first_file.txt',),
    )
    _assert_glob_matches(
        'temp_neighbor_empty',
        glob.glob,
        'src/standard_libraries/glob_files/*.py',
        (),
    )
    assert test_glob() is None, 'post-neighbor temp workspace run failed'
    _assert_glob_matches(
        'temp_post_neighbor_anchor',
        glob.glob,
        ANCHOR_GLOB_PATTERN,
        ANCHOR_EXPECTED_PATHS,
    )
