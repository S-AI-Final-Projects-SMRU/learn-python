"""Verification and scaling runner for coursework task R30-T009.

Measures scaling and verifies correctness of `aif_read` in
`src/modules/sound_package/formats/aif.py` while separating algorithm operations
from process startup, compilation, and external I/O. Saves structured evidence
to `work/R30-T009/evidence.json` and `work/R30-T009/report.md`, and exits
non-zero if any check or focused pytest test fails.
"""

import ast
import builtins
import configparser
from contextlib import contextmanager
from datetime import datetime, timezone
import dis
import importlib.metadata
import importlib.util
import inspect
import json
import os
from pathlib import Path
import platform
import random
import shlex
import shutil
import socket
import statistics
import subprocess
import sys
import sysconfig
import tempfile
import time
from unittest.mock import patch
import xml.etree.ElementTree as ET


TASK_ID = "R30-T009"
TARGET_RELPATH = "src/modules/sound_package/formats/aif.py"
TEST_RELPATH = "src/modules/sound_package/formats/test_aif.py"

FIXED_SEED = 30009
REPETITIONS = 5
SCALING_SIZES = (1000, 10000, 100000)
OPCODES_PER_CALL = 2  # LOAD_CONST + RETURN_VALUE in aif.py#L6

PRECONDITION_SOURCE_LINES = {
    "arity_zero": {
        "source_line": "src/modules/sound_package/formats/aif.py#L4",
        "statement": "def aif_read():",
        "precondition": (
            "Fixed zero-argument domain (0 positional and 0 keyword parameters); "
            "passing >= 1 positional or keyword argument raises TypeError."
        ),
    },
    "mock_no_external_io": {
        "source_line": "src/modules/sound_package/formats/aif.py#L5",
        "statement": '"""AIF file reading function mock"""',
        "precondition": (
            "Pure in-memory mock implementation with zero file, network, "
            "stdio, clock, or randomness dependencies."
        ),
    },
    "constant_return": {
        "source_line": "src/modules/sound_package/formats/aif.py#L6",
        "statement": "return 'Read from AIF file'",
        "precondition": (
            "Every valid invocation returns immutable ASCII str "
            "'Read from AIF file' (length 18) with zero observable mutation."
        ),
    },
}

BASELINE_CONTRACT = {
    "target_file": TARGET_RELPATH,
    "target_symbol": "aif_read() [line 4]",
    "public_inputs": (
        "Zero parameters `()` (`def aif_read():` at `aif.py#L4`). "
        "Single-call valid input domain is fixed at `args=(), kwargs={}`; "
        "passing positional or keyword arguments raises `TypeError`."
    ),
    "result": (
        "Returns constant `str` `'Read from AIF file'` (`len == 18`, "
        "established at `aif.py#L6`)."
    ),
    "mutation_behavior": (
        "Pure / zero observable mutation (`aif.py#L4-L6`). Mutates no module "
        "globals, caller objects, default values, or external filesystem state."
    ),
    "external_dependencies": (
        "None (`aif.py#L1-L6`). Zero imports; performs no file I/O, network "
        "I/O, stdio, clock, or randomness calls."
    ),
}

SMALLEST_LITERAL_INPUT = {"args": (), "kwargs": {}, "repeat_count": 1}
ORDINARY_LITERAL_INPUT = {"args": (), "kwargs": {}, "repeat_count": 5}
INDEPENDENT_ASCII_CODES = (
    82, 101, 97, 100, 32,
    102, 114, 111, 109, 32,
    65, 73, 70, 32,
    102, 105, 108, 101,
)

COMPLEXITY_ANALYSIS = {
    "input_size_variables": {
        "k": (
            "Number of call arguments passed to a single `aif_read(*args, **kwargs)` "
            "invocation; fixed at k = 0 by `aif.py#L4` (`def aif_read():`)."
        ),
        "N": (
            "Number of valid `aif_read()` invocations in a workload batch "
            "(measured across N in {1000, 10000, 100000})."
        ),
    },
    "worst_case_claims": {
        "single_call_time": (
            "O(1) worst-case time in k (domain fixed at k = 0; body executes "
            "constant bytecode `LOAD_CONST` + `RETURN_VALUE` at `aif.py#L6` "
            "with no loops, recursion, or I/O)."
        ),
        "single_call_space": (
            "O(1) worst-case auxiliary space (returns reference to pre-compiled "
            "constant str `'Read from AIF file'`)."
        ),
        "batch_time": (
            "Theta(N) worst-case time in batch count N; O(N) output list storage "
            "(O(1) auxiliary space inside `aif_read` itself)."
        ),
    },
    "empirical_observations_note": (
        "Empirical observations cover 5 repetitions per size N in "
        "{1000, 10000, 100000} with process startup and compilation excluded "
        "and external I/O mocked. Operation counts (`calls == N`, "
        "`opcodes == 2 * N`, `returns == N`) show exact linear scaling with zero "
        "variance; wall-clock/CPU times are reported as median and range without "
        "any speed-based pass/fail threshold."
    ),
}

PY_SHIM_RUNNER = (
    "import importlib.util, pathlib, sys, sysconfig; "
    "shim = pathlib.Path(sysconfig.get_paths()['purelib']) / 'py.py'; "
    "spec = importlib.util.spec_from_file_location('py', shim); "
    "mod = importlib.util.module_from_spec(spec); "
    "sys.modules['py'] = mod; "
    "spec.loader.exec_module(mod); "
    "import pytest; "
    "sys.exit(pytest.main(sys.argv[1:]))"
)


def independent_expected_str():
    """Construct expected AIF string independently from ASCII codes."""
    return "".join(chr(code) for code in INDEPENDENT_ASCII_CODES)


def _read_shebang_interpreter(script_path):
    """Extract Python interpreter path from a script shebang if available."""
    candidate = Path(script_path)
    if not candidate.is_file():
        return None
    lines = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
    if not lines or not lines[0].startswith("#!"):
        return None
    parts = shlex.split(lines[0][2:].strip())
    if not parts:
        return None
    if Path(parts[0]).name == "env" and len(parts) >= 2:
        return shutil.which(parts[1])
    return parts[0]


def resolve_target_python():
    """Return (target_python, pytest_bin) capable of running pytest."""
    pytest_bin = shutil.which("pytest")
    if importlib.util.find_spec("pytest") is not None:
        return sys.executable, pytest_bin
    if pytest_bin:
        shebang_python = _read_shebang_interpreter(pytest_bin)
        if shebang_python and Path(shebang_python).exists():
            return shebang_python, pytest_bin
        return pytest_bin, pytest_bin
    raise RuntimeError("Neither `python3 -m pytest` nor `pytest` on PATH is available.")


def probe_python_environment(target_python):
    """Inspect target Python version, pytest/py package versions, and py.py shim."""
    if Path(target_python).resolve() == Path(sys.executable).resolve():
        purelib = Path(sysconfig.get_paths()["purelib"])
        versions = {}
        for pkg in ("pytest", "py"):
            try:
                versions[pkg] = importlib.metadata.version(pkg)
            except importlib.metadata.PackageNotFoundError:
                versions[pkg] = None
        return {
            "python_version": platform.python_version(),
            "pytest_pkg_version": versions["pytest"],
            "py_pkg_version": versions["py"],
            "bundled_py_shim_exists": (purelib / "py.py").is_file(),
        }

    probe_script = (
        "import importlib.metadata as m, json, pathlib, platform, sysconfig\n"
        "purelib = pathlib.Path(sysconfig.get_paths()['purelib'])\n"
        "info = {'python_version': platform.python_version(), "
        "'bundled_py_shim_exists': (purelib / 'py.py').is_file()}\n"
        "for k, pkg in (('pytest_pkg_version', 'pytest'), ('py_pkg_version', 'py')):\n"
        "    try:\n"
        "        info[k] = m.version(pkg)\n"
        "    except m.PackageNotFoundError:\n"
        "        info[k] = None\n"
        "print(json.dumps(info))\n"
    )
    proc = subprocess.run(
        [target_python, "-c", probe_script],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        try:
            return json.loads(proc.stdout.strip())
        except json.JSONDecodeError:
            pass
    return {
        "python_version": None,
        "pytest_pkg_version": None,
        "py_pkg_version": None,
        "bundled_py_shim_exists": False,
    }


def select_pytest_invocation(target_python, env_probe):
    """Select direct or shim-assisted pytest argv prefix."""
    direct_cmd = [target_python, "-m", "pytest"]
    direct_ver = subprocess.run(
        direct_cmd + ["--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    direct_output = (direct_ver.stdout or direct_ver.stderr).strip()
    if direct_ver.returncode == 0:
        return {
            "cmd_prefix": direct_cmd,
            "mode": "direct",
            "version_output": direct_output,
            "startup_error": None,
        }

    combined = f"{direct_ver.stdout}\n{direct_ver.stderr}"
    legacy_crash = (
        "AttributeError: __spec__" in combined
        and ("apipkg" in combined or "py/_vendored_packages" in combined)
    )
    if legacy_crash and env_probe["bundled_py_shim_exists"]:
        shim_cmd = [target_python, "-c", PY_SHIM_RUNNER]
        shim_ver = subprocess.run(
            shim_cmd + ["--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        shim_output = (shim_ver.stdout or shim_ver.stderr).strip()
        if shim_ver.returncode == 0:
            return {
                "cmd_prefix": shim_cmd,
                "mode": "bundled_py_shim_fallback",
                "version_output": shim_output or f"pytest {env_probe['pytest_pkg_version']}",
                "startup_error": None,
            }

    return {
        "cmd_prefix": direct_cmd,
        "mode": "failed",
        "version_output": direct_output,
        "startup_error": direct_output,
    }


def collect_tool_versions(target_python, pytest_bin, env_probe, invocation):
    """Collect runner, pytest, and linter tool version metadata."""
    return {
        "python3_version": platform.python_version(),
        "python3_executable": sys.executable,
        "pytest_python_version": env_probe["python_version"],
        "pytest_python_executable": target_python,
        "pytest_bin_on_path": pytest_bin,
        "pytest_pkg_version": env_probe["pytest_pkg_version"],
        "py_pkg_version": env_probe["py_pkg_version"],
        "pytest_execution_mode": invocation["mode"],
        "pytest_version_output": invocation["version_output"],
        "flake8_executable": shutil.which("flake8"),
        "pylint_executable": shutil.which("pylint"),
    }


def parse_junit_summary(junit_path):
    """Parse test counts and test cases from pytest JUnit XML."""
    if not junit_path.exists():
        return {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "cases": []}

    root = ET.parse(junit_path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    cases = []
    for suite in suites:
        for key in totals:
            totals[key] += int(suite.attrib.get(key, 0))
        for case in suite.findall("testcase"):
            status = "passed"
            detail = None
            for tag, label in (("failure", "failed"), ("error", "error"), ("skipped", "skipped")):
                node = case.find(tag)
                if node is not None:
                    status = label
                    detail = (node.attrib.get("message") or node.text or "").strip()
                    break
            cases.append({
                "classname": case.attrib.get("classname", ""),
                "name": case.attrib.get("name", ""),
                "status": status,
                "detail": detail,
            })

    totals["cases"] = cases
    return totals


def run_focused_pytest(invocation, repo_root):
    """Run focused pytest targeting src/modules/sound_package/formats/test_aif.py."""
    if invocation["mode"] == "failed":
        cmd = invocation["cmd_prefix"] + ["-v", "-p", "no:cacheprovider", TEST_RELPATH]
        return {
            "command": shlex.join(cmd),
            "command_argv": cmd,
            "cwd": str(repo_root),
            "returncode": 1,
            "test_count": 0,
            "nonzero_test_count": False,
            "failures": 0,
            "errors": 1,
            "skipped": 0,
            "cases": [],
            "passed": False,
            "stdout": "",
            "stderr": invocation["startup_error"] or "pytest startup failed",
        }

    with tempfile.TemporaryDirectory() as tmpdir:
        junit_path = Path(tmpdir) / "junit.xml"
        cmd = invocation["cmd_prefix"] + [
            "-v",
            "-p",
            "no:cacheprovider",
            f"--junitxml={junit_path}",
            TEST_RELPATH,
        ]
        proc = subprocess.run(
            cmd,
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        summary = parse_junit_summary(junit_path)

    nonzero_count = summary["tests"] > 0
    passed_names = [
        case["name"] for case in summary["cases"] if case["status"] == "passed"
    ]
    passed = (
        proc.returncode == 0
        and nonzero_count
        and summary["failures"] == 0
        and summary["errors"] == 0
        and summary["skipped"] == 0
        and "test_aif_read_smallest_and_ordinary_fixtures" in passed_names
    )
    return {
        "command": shlex.join(cmd),
        "command_argv": cmd,
        "cwd": str(repo_root),
        "returncode": proc.returncode,
        "test_count": summary["tests"],
        "nonzero_test_count": nonzero_count,
        "failures": summary["failures"],
        "errors": summary["errors"],
        "skipped": summary["skipped"],
        "cases": summary["cases"],
        "passed_names": passed_names,
        "passed": passed,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


@contextmanager
def block_external_io():
    """Patch filesystem, stdio, cwd, and socket I/O to fail loudly if invoked."""
    def _blocked(api_name):
        def _raiser(*_args, **_kwargs):
            raise AssertionError(f"Blocked unmocked external I/O call: {api_name}")
        return _raiser

    with (
        patch.object(builtins, "open", _blocked("builtins.open")),
        patch.object(builtins, "input", _blocked("builtins.input")),
        patch.object(builtins, "print", _blocked("builtins.print")),
        patch.object(os, "scandir", _blocked("os.scandir")),
        patch.object(os, "listdir", _blocked("os.listdir")),
        patch.object(os, "stat", _blocked("os.stat")),
        patch.object(os, "lstat", _blocked("os.lstat")),
        patch.object(os, "getcwd", _blocked("os.getcwd")),
        patch.object(socket, "socket", _blocked("socket.socket")),
    ):
        yield


def exact_match(actual, expected):
    """Compare values with strict bool/type distinction."""
    return (
        actual == expected
        and isinstance(actual, type(expected))
        and (isinstance(actual, bool) is isinstance(expected, bool))
    )


def evaluate_case(case_id, category, description, inputs_repr, expected, fn):
    """Run one explicit check and record expected vs actual result."""
    try:
        actual = fn()
        matched = exact_match(actual, expected)
        error = None if matched else (
            f"Expected {expected!r} ({type(expected).__name__}), "
            f"got {actual!r} ({type(actual).__name__})"
        )
        return {
            "id": case_id,
            "category": category,
            "description": description,
            "inputs": inputs_repr,
            "expected": expected,
            "expected_repr": repr(expected),
            "expected_type": type(expected).__name__,
            "actual": actual,
            "actual_repr": repr(actual),
            "actual_type": type(actual).__name__,
            "passed": matched,
            "error": error,
        }
    except Exception as exc:  # pylint: disable=broad-except
        return {
            "id": case_id,
            "category": category,
            "description": description,
            "inputs": inputs_repr,
            "expected": expected,
            "expected_repr": repr(expected),
            "expected_type": type(expected).__name__,
            "actual": None,
            "actual_repr": f"<{type(exc).__name__}>",
            "actual_type": type(exc).__name__,
            "passed": False,
            "error": f"{type(exc).__name__}: {exc}",
        }


def check_flake8_style(repo_root):
    """Verify target and test files satisfy .flake8 max-line-length and newlines."""
    cfg = configparser.ConfigParser()
    cfg.read(repo_root / ".flake8", encoding="utf-8")
    max_limit = cfg.getint("flake8", "max-line-length", fallback=100)
    report = {"max_line_length": max_limit, "files": {}}
    for relpath in (TARGET_RELPATH, TEST_RELPATH):
        text = (repo_root / relpath).read_text(encoding="utf-8")
        lines = text.splitlines()
        report["files"][relpath] = {
            "offending_lines": [
                {"line": idx, "length": len(line)}
                for idx, line in enumerate(lines, start=1)
                if len(line) > max_limit
            ],
            "trailing_whitespace_lines": [
                idx for idx, line in enumerate(lines, start=1)
                if line != line.rstrip()
            ],
            "ends_with_single_newline": text.endswith("\n") and not text.endswith("\n\n"),
        }
    return report


def check_aif_ast_preconditions(repo_root):
    """Verify exact source lines establishing preconditions in aif.py."""
    source_text = (repo_root / TARGET_RELPATH).read_text(encoding="utf-8")
    lines = source_text.splitlines()
    tree = ast.parse(source_text)
    fn_node = next(
        (
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "aif_read"
        ),
        None,
    )
    if fn_node is None:
        return {"verified": False, "reason": "aif_read missing"}

    args = fn_node.args
    zero_param_ok = (
        fn_node.lineno == 4
        and not args.posonlyargs
        and not args.args
        and not args.kwonlyargs
        and args.vararg is None
        and args.kwarg is None
    )
    doc_node = fn_node.body[0] if fn_node.body else None
    ret_node = fn_node.body[1] if len(fn_node.body) > 1 else None
    mock_doc_ok = (
        isinstance(doc_node, ast.Expr)
        and isinstance(doc_node.value, ast.Constant)
        and doc_node.value.value == "AIF file reading function mock"
        and doc_node.lineno == 5
    )
    return_lit_ok = (
        isinstance(ret_node, ast.Return)
        and isinstance(ret_node.value, ast.Constant)
        and ret_node.value.value == "Read from AIF file"
        and ret_node.lineno == 6
    )
    no_imports = not any(
        isinstance(node, (ast.Import, ast.ImportFrom)) for node in ast.walk(tree)
    )
    return {
        "verified": zero_param_ok and mock_doc_ok and return_lit_ok and no_imports,
        "line_4_def": lines[3] if len(lines) >= 4 else None,
        "line_5_doc": lines[4] if len(lines) >= 5 else None,
        "line_6_ret": lines[5] if len(lines) >= 6 else None,
        "no_imports": no_imports,
    }


def load_only_aif_module(repo_root):
    """Compile and load ONLY src/modules/sound_package/formats/aif.py separately."""
    target_path = repo_root / TARGET_RELPATH
    source_text = target_path.read_text(encoding="utf-8")

    compile_start = time.perf_counter_ns()
    compiled_code = compile(source_text, str(target_path), "exec")
    compile_end = time.perf_counter_ns()

    before_modules = set(sys.modules)
    spec = importlib.util.spec_from_file_location("isolated_aif", target_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot build module spec for {target_path}")
    module = importlib.util.module_from_spec(spec)
    import_start = time.perf_counter_ns()
    with block_external_io():
        spec.loader.exec_module(module)
    import_end = time.perf_counter_ns()

    new_modules = sorted(set(sys.modules) - before_modules)
    unexpected_repo_modules = [
        name for name in new_modules
        if (
            name == "src"
            or name.startswith("src.")
            or name == "sound_package"
            or name.startswith("sound_package.")
        )
    ]
    bytecode_ops = [
        {"opname": ins.opname, "argrepr": ins.argrepr, "offset": ins.offset}
        for ins in dis.Bytecode(module.aif_read)
    ]
    stage_metadata = {
        "compile_only_ns": compile_end - compile_start,
        "isolated_exec_module_ns": import_end - import_start,
        "co_code_bytes": len(compiled_code.co_code),
        "aif_read_bytecode": bytecode_ops,
        "unexpected_repo_modules": unexpected_repo_modules,
    }
    return module, stage_metadata


def build_fresh_calls(size, seed):
    """Create fresh argument containers outside the measured interval."""
    rng = random.Random(seed)
    fresh_inputs = [((), {}) for _ in range(size)]
    rng.shuffle(fresh_inputs)
    return fresh_inputs


def run_timed_repetition(aif_read_fn, fresh_inputs):
    """Time ONLY algorithm calls (I/O blocked), validating outputs outside interval."""
    size = len(fresh_inputs)
    outputs = [None] * size

    t0_wall = time.perf_counter_ns()
    t0_cpu = time.process_time_ns()
    for idx, (args, kwargs) in enumerate(fresh_inputs):
        outputs[idx] = aif_read_fn(*args, **kwargs)
    t1_cpu = time.process_time_ns()
    t1_wall = time.perf_counter_ns()

    return outputs, t1_wall - t0_wall, t1_cpu - t0_cpu


def run_counted_repetition(aif_read_fn, fresh_inputs):
    """Count exact trace operations inside aif_read.__code__ separately from timing."""
    size = len(fresh_inputs)
    outputs = [None] * size
    counts = {"calls": 0, "lines": 0, "opcodes": 0, "returns": 0, "total_events": 0}
    target_code = aif_read_fn.__code__

    def _tracer(frame, event, _arg):
        if frame.f_code is target_code:
            frame.f_trace_opcodes = True
            counts["total_events"] += 1
            if event == "call":
                counts["calls"] += 1
            elif event == "line":
                counts["lines"] += 1
            elif event == "opcode":
                counts["opcodes"] += 1
            elif event == "return":
                counts["returns"] += 1
            return _tracer
        return None

    sys.settrace(_tracer)
    try:
        for idx, (args, kwargs) in enumerate(fresh_inputs):
            outputs[idx] = aif_read_fn(*args, **kwargs)
    finally:
        sys.settrace(None)

    return outputs, counts


def summarize_samples(values):
    """Return median and min/max/span range for numeric samples."""
    lo = min(values)
    hi = max(values)
    return {
        "samples": values,
        "median": statistics.median(values),
        "min": lo,
        "max": hi,
        "range_span": hi - lo,
    }


def run_scaling_benchmark(aif_mod):
    """Measure 5 repetitions across 3 sizes with fixed seeds and fresh inputs."""
    expected_value = independent_expected_str()
    per_size = []
    all_correct = True
    all_counts_exact = True

    with block_external_io():
        for size in SCALING_SIZES:
            wall_ns_samples = []
            cpu_ns_samples = []
            opcode_samples = []
            call_samples = []
            return_samples = []
            event_samples = []
            rep_correct = True
            rep_counts_ok = True

            for rep in range(REPETITIONS):
                timed_inputs = build_fresh_calls(size, FIXED_SEED + size * 10 + rep)
                outputs, wall_ns, cpu_ns = run_timed_repetition(aif_mod.aif_read, timed_inputs)
                # Correctness and non-mutation validated strictly outside timed interval.
                valid_outputs = (
                    len(outputs) == size
                    and all(
                        item == expected_value and type(item) is str
                        for item in outputs
                    )
                )
                valid_inputs = all(args == () and kwargs == {} for args, kwargs in timed_inputs)
                if not (valid_outputs and valid_inputs):
                    rep_correct = False
                    all_correct = False

                counted_inputs = build_fresh_calls(size, FIXED_SEED + size * 10 + rep + 1000)
                traced_outputs, counts = run_counted_repetition(aif_mod.aif_read, counted_inputs)
                traced_valid = (
                    len(traced_outputs) == size
                    and all(
                        item == expected_value and type(item) is str
                        for item in traced_outputs
                    )
                )
                counts_exact = (
                    counts["calls"] == size
                    and counts["lines"] == size
                    and counts["opcodes"] == OPCODES_PER_CALL * size
                    and counts["returns"] == size
                    and counts["total_events"] == 5 * size
                )
                if not traced_valid:
                    rep_correct = False
                    all_correct = False
                if not counts_exact:
                    rep_counts_ok = False
                    all_counts_exact = False

                wall_ns_samples.append(wall_ns)
                cpu_ns_samples.append(cpu_ns)
                opcode_samples.append(counts["opcodes"])
                call_samples.append(counts["calls"])
                return_samples.append(counts["returns"])
                event_samples.append(counts["total_events"])

            per_size.append({
                "size_N": size,
                "repetitions": REPETITIONS,
                "all_outputs_correct": rep_correct,
                "operation_counts_exact": rep_counts_ok,
                "opcodes": summarize_samples(opcode_samples),
                "calls": summarize_samples(call_samples),
                "returns": summarize_samples(return_samples),
                "total_trace_events": summarize_samples(event_samples),
                "wall_time_ns": summarize_samples(wall_ns_samples),
                "cpu_time_ns": summarize_samples(cpu_ns_samples),
            })

    return {
        "seed": FIXED_SEED,
        "repetitions_per_size": REPETITIONS,
        "sizes": list(SCALING_SIZES),
        "all_outputs_correct": all_correct,
        "all_operation_counts_exact": all_counts_exact,
        "wall_clock_threshold_used": False,
        "per_size": per_size,
    }


def run_explicit_checks(repo_root, aif_mod, stage_metadata, scaling, pytest_result):
    """Run all explicit expected-vs-actual contract, fixture, and scaling checks."""
    expected_str = independent_expected_str()
    checks = [
        evaluate_case(
            "flake8_style_and_newline",
            "static_style",
            "Verify .flake8 max-line-length=100, no trailing spaces, single newline",
            f"{TARGET_RELPATH}, {TEST_RELPATH}",
            {
                "max_line_length": 100,
                "files": {
                    TARGET_RELPATH: {
                        "offending_lines": [],
                        "trailing_whitespace_lines": [],
                        "ends_with_single_newline": True,
                    },
                    TEST_RELPATH: {
                        "offending_lines": [],
                        "trailing_whitespace_lines": [],
                        "ends_with_single_newline": True,
                    },
                },
            },
            lambda: check_flake8_style(repo_root),
        ),
        evaluate_case(
            "ast_source_line_preconditions",
            "static_ast",
            "Verify exact source lines aif.py#L4, #L5, #L6 establish preconditions",
            TARGET_RELPATH,
            {
                "verified": True,
                "line_4_def": "def aif_read():",
                "line_5_doc": '    """AIF file reading function mock"""',
                "line_6_ret": "    return 'Read from AIF file'",
                "no_imports": True,
            },
            lambda: check_aif_ast_preconditions(repo_root),
        ),
        evaluate_case(
            "native_focused_pytest",
            "native_pytest",
            "Run focused pytest tests on test_aif.py with nonzero test count",
            pytest_result["command"],
            {"passed": True, "nonzero_test_count": True, "failures": 0, "errors": 0, "skipped": 0},
            lambda: {
                "passed": pytest_result["passed"],
                "nonzero_test_count": pytest_result["nonzero_test_count"],
                "failures": pytest_result["failures"],
                "errors": pytest_result["errors"],
                "skipped": pytest_result["skipped"],
            },
        ),
        evaluate_case(
            "isolated_module_import_only_aif",
            "isolation",
            "Load only src/modules/sound_package/formats/aif.py with I/O mocked",
            TARGET_RELPATH,
            [],
            lambda: stage_metadata["unexpected_repo_modules"],
        ),
    ]

    with block_external_io():
        def _probe_io_guard():
            try:
                open("unmocked_probe.txt", "r", encoding="utf-8")
            except AssertionError as exc:
                return "Blocked unmocked external I/O call: builtins.open" in str(exc)
            return False

        checks.append(
            evaluate_case(
                "external_io_mock_guard_active",
                "mock_guard",
                "Confirm block_external_io() blocks unmocked builtins.open calls",
                "open('unmocked_probe.txt', 'r')",
                True,
                _probe_io_guard,
            )
        )

        arity_line = PRECONDITION_SOURCE_LINES["arity_zero"]["source_line"]
        checks.append(
            evaluate_case(
                "smallest_valid_input_fixture",
                "fixture_smallest",
                "Smallest valid input (aif.py#L4: args=(), kwargs={}) returns literal str",
                f"aif_read(*(), **{{}}) [precondition: {arity_line}]",
                expected_str,
                lambda: aif_mod.aif_read(
                    *SMALLEST_LITERAL_INPUT["args"],
                    **dict(SMALLEST_LITERAL_INPUT["kwargs"]),
                ),
            )
        )

        checks.append(
            evaluate_case(
                "ordinary_valid_input_fixture",
                "fixture_ordinary",
                "Ordinary valid input (5 fresh unpacked zero-arg calls, aif.py#L4/#L6)",
                f"5 x aif_read(*(), **dict()) [precondition: {arity_line}]",
                (expected_str,) * 5,
                lambda: tuple(
                    aif_mod.aif_read(
                        *ORDINARY_LITERAL_INPUT["args"],
                        **dict(ORDINARY_LITERAL_INPUT["kwargs"]),
                    )
                    for _ in range(ORDINARY_LITERAL_INPUT["repeat_count"])
                ),
            )
        )

        def _reject_positional():
            try:
                aif_mod.aif_read("sample.aif")
            except TypeError as exc:
                return "0 positional arguments" in str(exc)
            return False

        checks.append(
            evaluate_case(
                "precondition_l4_reject_positional",
                "precondition_rejection",
                "Positional argument violates aif.py#L4 def aif_read():",
                "aif_read('sample.aif') [precondition: aif.py#L4]",
                True,
                _reject_positional,
            )
        )

        def _reject_keyword():
            try:
                aif_mod.aif_read(path="sample.aif")
            except TypeError as exc:
                return "unexpected keyword argument" in str(exc)
            return False

        checks.append(
            evaluate_case(
                "precondition_l4_reject_keyword",
                "precondition_rejection",
                "Keyword argument violates aif.py#L4 def aif_read():",
                "aif_read(path='sample.aif') [precondition: aif.py#L4]",
                True,
                _reject_keyword,
            )
        )

        def _no_mutation():
            before_globals = dict(aif_mod.__dict__)
            sig = list(inspect.signature(aif_mod.aif_read).parameters)
            kw = {}
            out = aif_mod.aif_read(*(), **kw)
            return {
                "signature_params": sig,
                "kwargs_after": kw,
                "output": out,
                "globals_unchanged": dict(aif_mod.__dict__) == before_globals,
            }

        checks.append(
            evaluate_case(
                "pure_no_mutation_preservation",
                "mutation_check",
                "Verify aif_read preserves interface and mutates no globals or args",
                "signature + aif.__dict__ + fresh kwargs",
                {
                    "signature_params": [],
                    "kwargs_after": {},
                    "output": expected_str,
                    "globals_unchanged": True,
                },
                _no_mutation,
            )
        )

    checks.append(
        evaluate_case(
            "scaling_all_correctness_and_op_counts",
            "scaling_verification",
            "Verify all 3 sizes x 5 reps pass correctness and deterministic opcode counts",
            f"sizes={list(SCALING_SIZES)}, reps={REPETITIONS}, seed={FIXED_SEED}",
            {
                "all_outputs_correct": True,
                "all_operation_counts_exact": True,
                "median_opcodes_by_size": [2000, 20000, 200000],
            },
            lambda: {
                "all_outputs_correct": scaling["all_outputs_correct"],
                "all_operation_counts_exact": scaling["all_operation_counts_exact"],
                "median_opcodes_by_size": [
                    entry["opcodes"]["median"] for entry in scaling["per_size"]
                ],
            },
        )
    )

    checks.append(
        evaluate_case(
            "failure_propagation_negative_probe",
            "failure_propagation",
            "Confirm mismatch against wrong expected value fails check",
            "exact_match('Read from AIF file', 'Read from WAV file')",
            False,
            lambda: exact_match(aif_mod.aif_read(), "Read from WAV file"),
        )
    )

    return checks


def render_report_md(evidence):
    """Render concise human-readable markdown report in work/R30-T009/report.md."""
    tv = evidence["tool_versions"]
    py_res = evidence["native_pytest"]
    lines = [
        f"# Verification Report: {TASK_ID}",
        "",
        f"- **Timestamp (UTC):** {evidence['timestamp_utc']}",
        f"- **Overall Verdict:** {evidence['verdict']}",
        f"- **Target File:** `{TARGET_RELPATH}`",
        f"- **Test File:** `{TEST_RELPATH}`",
        "",
        "## Tool Versions & Native Pytest Run",
        "",
        f"- **`python3` (runner):** `{tv['python3_version']}` (`{tv['python3_executable']}`)",
        f"- **`pytest`:** `{tv['pytest_version_output']}` (`{tv['pytest_python_executable']}`)",
        f"- **Pytest Command:** `{py_res['command']}`",
        f"- **Pytest Result:** exit={py_res['returncode']}, tests={py_res['test_count']} "
        f"(failures={py_res['failures']}, errors={py_res['errors']}, skipped={py_res['skipped']})",
        f"- **`flake8` / `pylint` binaries:** `flake8={tv['flake8_executable']}`, "
        f"`pylint={tv['pylint_executable']}` (static `.flake8` max-line-length=100 checked)",
        "",
        "## Baseline Contract & Precondition Source Lines",
        "",
        f"- **Symbol:** `{BASELINE_CONTRACT['target_symbol']}`",
        f"- **Public Inputs:** {BASELINE_CONTRACT['public_inputs']}",
        f"- **Result:** {BASELINE_CONTRACT['result']}",
        f"- **Mutation Behavior:** {BASELINE_CONTRACT['mutation_behavior']}",
        f"- **External Dependencies:** {BASELINE_CONTRACT['external_dependencies']}",
        "",
        "| Precondition | Source Line | Statement | Rule |",
        "| --- | --- | --- | --- |",
    ]
    for key, info in PRECONDITION_SOURCE_LINES.items():
        lines.append(
            f"| `{key}` | `{info['source_line']}` | `{info['statement']}` | "
            f"{info['precondition']} |"
        )

    lines.extend([
        "",
        "## Stage Separation & Scaling Measurements",
        "",
        f"- **Compilation (excluded from call timings):** "
        f"`{evidence['stage_separation']['compile_only_ns']}` ns "
        f"(`{evidence['stage_separation']['co_code_bytes']}` bytecode bytes; "
        "`aif_read` = `RESUME`, `LOAD_CONST`, `RETURN_VALUE`).",
        f"- **Isolated Import (`{TARGET_RELPATH}` only, I/O mocked):** "
        f"`{evidence['stage_separation']['isolated_exec_module_ns']}` ns, "
        f"`unexpected_repo_modules={evidence['stage_separation']['unexpected_repo_modules']}`.",
        f"- **Algorithm Scaling:** Fixed seed `{FIXED_SEED}`, `{REPETITIONS}` repetitions per "
        "size, fresh inputs per rep, outputs checked outside timed/traced interval, zero "
        "wall-clock pass/fail thresholds.",
        "",
        "| Size `N` | Opcodes Median | Opcodes Range `[min, max]` (Span) | "
        "Wall Time Median (ns) | Wall Time Range `[min, max]` (ns) | Correctness |",
        "| ---: | ---: | --- | ---: | --- | --- |",
    ])
    for row in evidence["scaling"]["per_size"]:
        op = row["opcodes"]
        wt = row["wall_time_ns"]
        row_ok = row["all_outputs_correct"] and row["operation_counts_exact"]
        lines.append(
            f"| `{row['size_N']}` | `{op['median']}` | `[{op['min']}, {op['max']}]` "
            f"(span `{op['range_span']}`) | `{wt['median']}` | "
            f"`[{wt['min']}, {wt['max']}]` (span `{wt['range_span']}`) | "
            f"{'PASS' if row_ok else 'FAIL'} |"
        )

    cx = evidence["complexity_analysis"]
    lines.extend([
        "",
        "## Complexity Statement",
        "",
        f"- **Input-Size Variables:** `k` = {cx['input_size_variables']['k']} "
        f"`N` = {cx['input_size_variables']['N']}",
        f"- **Worst-Case Claims:** Single call: {cx['worst_case_claims']['single_call_time']} "
        f"Space: {cx['worst_case_claims']['single_call_space']} "
        f"Batch of `N` calls: {cx['worst_case_claims']['batch_time']}",
        f"- **Observations:** {cx['empirical_observations_note']}",
        "",
        "## Explicit Expected-vs-Actual Checks",
        "",
        f"Passed `{evidence['summary']['passed_checks']}/{evidence['summary']['total_checks']}` "
        "checks.",
        "",
        "| ID | Category | Inputs | Expected | Actual | Result |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for chk in evidence["checks"]:
        exp = f"`{chk['expected_repr']}` (`{chk['expected_type']}`)"
        act = f"`{chk['actual_repr']}` (`{chk['actual_type']}`)"
        lines.append(
            f"| `{chk['id']}` | `{chk['category']}` | `{chk['inputs']}` | "
            f"{exp} | {act} | {'PASS' if chk['passed'] else 'FAIL'} |"
        )
    lines.append("")
    return "\n".join(lines)


def main():
    """Execute focused pytest, scaling checks, and explicit checks; emit artifacts."""
    repo_root = Path(__file__).resolve().parents[2]
    out_dir = repo_root / "work" / TASK_ID
    out_dir.mkdir(parents=True, exist_ok=True)

    target_python, pytest_bin = resolve_target_python()
    env_probe = probe_python_environment(target_python)
    invocation = select_pytest_invocation(target_python, env_probe)
    tool_versions = collect_tool_versions(target_python, pytest_bin, env_probe, invocation)

    pytest_result = run_focused_pytest(invocation, repo_root)
    aif_mod, stage_metadata = load_only_aif_module(repo_root)
    scaling = run_scaling_benchmark(aif_mod)
    checks = run_explicit_checks(repo_root, aif_mod, stage_metadata, scaling, pytest_result)

    passed_count = sum(1 for chk in checks if chk["passed"])
    total_count = len(checks)
    all_passed = passed_count == total_count and pytest_result["passed"]

    evidence = {
        "task_id": TASK_ID,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "verdict": "PASS" if all_passed else "FAIL",
        "tool_versions": tool_versions,
        "baseline_contract": BASELINE_CONTRACT,
        "precondition_source_lines": PRECONDITION_SOURCE_LINES,
        "native_pytest": pytest_result,
        "stage_separation": stage_metadata,
        "scaling": scaling,
        "complexity_analysis": COMPLEXITY_ANALYSIS,
        "checks": checks,
        "summary": {
            "total_checks": total_count,
            "passed_checks": passed_count,
            "failed_checks": total_count - passed_count,
        },
    }

    (out_dir / "evidence.json").write_text(
        json.dumps(evidence, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "report.md").write_text(
        render_report_md(evidence),
        encoding="utf-8",
    )

    print(
        f"{TASK_ID}: {evidence['verdict']} "
        f"({passed_count}/{total_count} checks, "
        f"pytest={pytest_result['test_count']} tests)"
    )
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
