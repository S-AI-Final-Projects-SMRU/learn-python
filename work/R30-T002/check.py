"""Automated verification runner for coursework task R30-T002.

Executes the scoped pytest suite for src/functions/test_function_keyword_arguments.py,
verifies explicit expected-vs-actual boundary and contract cases with external I/O mocked,
writes structured evidence to work/R30-T002/, and exits non-zero if any check fails.
"""

import ast
from datetime import datetime, timezone
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch
import xml.etree.ElementTree as ET


TASK_ID = "R30-T002"
TARGET_TEST_RELPATH = "src/functions/test_function_keyword_arguments.py"

BASELINE_CONTRACT = {
    "target_file": TARGET_TEST_RELPATH,
    "target_symbol": (
        "parrot(voltage, state='a stiff', action='voom', parrot_type='Norwegian Blue')"
    ),
    "test_symbol": "test_function_keyword_arguments",
    "public_inputs_and_defaults": (
        "Required positional-or-keyword `voltage`; optional positional-or-keyword `state` "
        "('a stiff'), `action` ('voom'), and `parrot_type` ('Norwegian Blue')."
    ),
    "return_values": (
        "Returns `str`: \"This parrot wouldn't <action> if you put <str(voltage)> volts "
        "through it. Lovely plumage, the <parrot_type>. It's <state>!\""
    ),
    "observable_mutation": (
        "None. `parrot` uses immutable string defaults, performs no in-place argument "
        "mutation, and maintains no module or call-to-call state."
    ),
    "external_dependencies_and_io": (
        "None inside `parrot`; uses only `str()` and `+` concatenation (module imports `pytest`)."
    ),
}

BOUNDARY_TABLE = [
    {
        "dimension": "Positional / Keyword Arity",
        "valid_boundary": "Min 1 arg (parrot(0), parrot(1000), parrot(voltage=1000)); Max 4 args",
        "valid_interior": "2 or 3 args (parrot(voltage=1000000, action='VOOOOOM'))",
        "unsupported_boundary": "0 args (parrot()) or 5 positional args",
        "expected": "Valid -> formatted str; 0 or 5 args -> TypeError",
        "source_citation": "#L11-L16, #L37-L66, #L70-L73",
    },
    {
        "dimension": "Keyword Names & Duplicate Binding",
        "valid_boundary": "All 4 parameter names in any keyword order",
        "valid_interior": "Partial keyword overrides (state/action/parrot_type)",
        "unsupported_boundary": (
            "Unknown keyword (actor='John Cleese') or duplicate (110, voltage=220)"
        ),
        "expected": "Valid -> formatted str; Unknown or duplicate -> TypeError",
        "source_citation": "#L47-L50, #L78-L97",
    },
    {
        "dimension": "Positional-Before-Keyword Order",
        "valid_boundary": "All positional arguments precede all keyword arguments",
        "valid_interior": "1 positional + 1 keyword (parrot(1000, state='pushing up the daisies'))",
        "unsupported_boundary": "Positional argument after keyword (parrot(voltage=5.0, 'dead'))",
        "expected": "Valid -> formatted str; Misordered call -> SyntaxError",
        "source_citation": "#L60-L66, #L75-L76, #L87-L88",
    },
    {
        "dimension": "Smallest Supported Value Domain",
        "valid_boundary": "voltage=0, voltage=1, and empty optional strings ''",
        "valid_interior": "Anchors (1000, 1000000) & derived neighbors (1001, 1000001)",
        "unsupported_boundary": "No artificial sign/float rejection imposed beyond source contract",
        "expected": "Exact formatted str preserving str(voltage) and string concatenation",
        "source_citation": "#L11-L23, #L32-L48, #L76",
    },
]


def resolve_pytest_command():
    """Return the argv prefix needed to invoke pytest."""
    if importlib.util.find_spec("pytest") is not None:
        return [sys.executable, "-m", "pytest"]
    pytest_bin = shutil.which("pytest")
    if pytest_bin:
        return [pytest_bin]
    raise RuntimeError("Neither `python3 -m pytest` nor `pytest` on PATH is available.")


def extract_error_summary(text):
    """Extract the final concise non-empty error line from command output."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def probe_package_versions(target_python):
    """Inspect installed pytest and py package versions without importing pytest."""
    if target_python == sys.executable:
        versions = {}
        for pkg in ("pytest", "py"):
            try:
                versions[pkg] = importlib.metadata.version(pkg)
            except importlib.metadata.PackageNotFoundError:
                versions[pkg] = None
        return versions

    script = (
        "import importlib.metadata as m, json\n"
        "pkgs = {}\n"
        "for n in ('pytest', 'py'):\n"
        "    try:\n"
        "        pkgs[n] = m.version(n)\n"
        "    except m.PackageNotFoundError:\n"
        "        pkgs[n] = None\n"
        "print(json.dumps(pkgs))\n"
    )
    proc = subprocess.run(
        [target_python, "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        try:
            return json.loads(proc.stdout.strip())
        except json.JSONDecodeError:
            pass
    return {"pytest": None, "py": None}


def collect_tool_versions(pytest_base_cmd):
    """Collect python3, pytest, and installed pytest/py metadata."""
    version_proc = subprocess.run(
        pytest_base_cmd + ["--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    combined_output = (version_proc.stdout or version_proc.stderr).strip()
    pytest_python = None
    if pytest_base_cmd[0] != sys.executable:
        candidate = Path(pytest_base_cmd[0])
        if candidate.is_file():
            first_line = candidate.read_text(encoding="utf-8", errors="replace").splitlines()[0]
            if first_line.startswith("#!"):
                pytest_python = first_line[2:].strip()

    target_python = pytest_python or sys.executable
    pkg_versions = probe_package_versions(target_python)
    if version_proc.returncode == 0:
        pytest_version_display = combined_output
        pytest_version_error = None
    else:
        summary = extract_error_summary(combined_output) or f"exit code {version_proc.returncode}"
        pytest_version_display = f"<import/startup failed: {summary}>"
        pytest_version_error = combined_output

    return {
        "python3_version": platform.python_version(),
        "python3_executable": sys.executable,
        "pytest_version_output": pytest_version_display,
        "pytest_version_error": pytest_version_error,
        "installed_pytest_version": pkg_versions.get("pytest"),
        "installed_py_version": pkg_versions.get("py"),
        "pytest_command_prefix": pytest_base_cmd,
        "pytest_python_shebang": pytest_python,
        "pytest_target_python": target_python,
        "compatibility_note": (
            "requirements.txt pins py==1.5.4 (and pytest==3.7.2) for Python 3.6; on Python "
            "3.12+/3.14 run with pytest>=8.0 and uninstall legacy py (`pip uninstall -y py`)."
        ),
    }


def diagnose_pytest_startup_error(returncode, stderr, stdout, tool_versions):
    """Build an explicit diagnostic when pytest crashes before running any tests."""
    if returncode == 0:
        return None
    combined = "\n".join(part for part in (stderr, stdout) if part).strip()
    summary = extract_error_summary(combined) or f"exit code {returncode}"
    inst_pytest = tool_versions.get("installed_pytest_version") or "unknown"
    inst_py = tool_versions.get("installed_py_version") or "not installed"
    py_ver = tool_versions.get("python3_version")
    py_conflict = (
        "__spec__" in combined
        or "apipkg" in combined
        or inst_py.startswith("1.5")
    )
    legacy_pytest = (
        "No module named 'imp'" in combined
        or inst_pytest.startswith("3.")
    )
    if legacy_pytest:
        return (
            f"Pinned-dependency conflict: pytest=={inst_pytest} and py=={inst_py} from "
            f"requirements.txt target Python 3.6 and crash on Python {py_ver} ({summary}). "
            "Run `pip install -U pytest && pip uninstall -y py` before running the check."
        )
    if py_conflict:
        return (
            f"Pinned-dependency conflict: requirements.txt pins legacy py=={inst_py}, which "
            f"breaks modern pytest (pytest={inst_pytest}) on Python {py_ver} ({summary}). "
            "Run `pip uninstall -y py` before executing the check."
        )
    return f"Pytest exited with code {returncode} before collecting any tests ({summary})."


def parse_junit_summary(junit_path):
    """Parse test counts and individual test case records from pytest JUnit XML."""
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
            failure = case.find("failure")
            error = case.find("error")
            skipped = case.find("skipped")
            status = "passed"
            detail = None
            if failure is not None:
                status = "failed"
                detail = (failure.attrib.get("message") or failure.text or "").strip()
            elif error is not None:
                status = "error"
                detail = (error.attrib.get("message") or error.text or "").strip()
            elif skipped is not None:
                status = "skipped"
                detail = (skipped.attrib.get("message") or skipped.text or "").strip()
            cases.append({
                "classname": case.attrib.get("classname", ""),
                "name": case.attrib.get("name", ""),
                "status": status,
                "detail": detail,
            })

    totals["cases"] = cases
    return totals


def run_scoped_pytest(pytest_base_cmd, repo_root, tool_versions):
    """Run pytest targeting only src/functions/test_function_keyword_arguments.py."""
    with tempfile.TemporaryDirectory() as tmpdir:
        junit_path = Path(tmpdir) / "junit.xml"
        cmd = pytest_base_cmd + ["-v", f"--junitxml={junit_path}", TARGET_TEST_RELPATH]
        proc = subprocess.run(
            cmd,
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        summary = parse_junit_summary(junit_path)

    nonzero_count = summary["tests"] > 0
    startup_error = None
    if proc.returncode != 0 and not nonzero_count:
        startup_error = diagnose_pytest_startup_error(
            proc.returncode, proc.stderr, proc.stdout, tool_versions
        )
    target_test_executed = any(
        case["name"] == "test_function_keyword_arguments" and case["status"] == "passed"
        for case in summary["cases"]
    )
    passed = (
        proc.returncode == 0
        and nonzero_count
        and target_test_executed
        and summary["failures"] == 0
        and summary["errors"] == 0
    )
    return {
        "command": shlex.join(cmd),
        "command_argv": cmd,
        "cwd": str(repo_root),
        "external_io_mocking": (
            "In-process contract checks patch builtins.open, builtins.input, and "
            "builtins.print to fail on any unexpected I/O call."
        ),
        "returncode": proc.returncode,
        "test_count": summary["tests"],
        "nonzero_test_count": nonzero_count,
        "target_test_executed": target_test_executed,
        "failures": summary["failures"],
        "errors": summary["errors"],
        "skipped": summary["skipped"],
        "startup_error": startup_error,
        "cases": summary["cases"],
        "passed": passed,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def load_target_module(repo_root):
    """Load only the target test module without modifying global sys.path."""
    target_path = repo_root / TARGET_TEST_RELPATH
    spec = importlib.util.spec_from_file_location("target_keyword_args_module", target_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {target_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_parrot_without_pytest(repo_root):
    """Extract and compile only `def parrot(...)` via AST without importing pytest."""
    target_path = repo_root / TARGET_TEST_RELPATH
    source = target_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(target_path))
    parrot_nodes = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "parrot"
    ]
    if len(parrot_nodes) != 1:
        raise RuntimeError(f"Expected 1 top-level parrot function in {target_path}")
    isolated_ast = ast.Module(body=parrot_nodes, type_ignores=[])
    ast.fix_missing_locations(isolated_ast)
    namespace = {"__name__": "isolated_parrot_module"}
    exec(compile(isolated_ast, str(target_path), "exec"), namespace)  # pylint: disable=exec-used
    return namespace["parrot"]


def invoke_with_mocked_io(fn):
    """Execute fn while failing immediately if external I/O builtins are touched."""
    def fail_io(*_args, **_kwargs):
        raise AssertionError("Unexpected external I/O call during target evaluation")

    with patch("builtins.open", side_effect=fail_io), \
         patch("builtins.input", side_effect=fail_io), \
         patch("builtins.print", side_effect=fail_io):
        return fn()


def evaluate_value_case(case_id, category, description, inputs_repr, expected, fn):
    """Evaluate one value-returning contract check with mocked I/O."""
    try:
        actual = invoke_with_mocked_io(fn)
        matched = isinstance(actual, type(expected)) and actual == expected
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
            "actual_repr": "<exception>",
            "actual_type": type(exc).__name__,
            "passed": False,
            "error": f"{type(exc).__name__}: {exc}",
        }


def evaluate_exception_case(
    case_id, category, description, inputs_repr, expected_exc_cls, expected_substr, fn
):
    """Evaluate one unsupported-boundary check expecting an exact exception type."""
    expected_label = f"{expected_exc_cls.__name__}('{expected_substr}')"
    try:
        actual = invoke_with_mocked_io(fn)
        return {
            "id": case_id,
            "category": category,
            "description": description,
            "inputs": inputs_repr,
            "expected": expected_label,
            "expected_repr": repr(expected_label),
            "expected_type": expected_exc_cls.__name__,
            "actual": actual,
            "actual_repr": repr(actual),
            "actual_type": type(actual).__name__,
            "passed": False,
            "error": f"Expected {expected_exc_cls.__name__}, but call returned {actual!r}",
        }
    except Exception as exc:  # pylint: disable=broad-except
        matched = isinstance(exc, expected_exc_cls) and (expected_substr in str(exc))
        error = None if matched else (
            f"Expected {expected_exc_cls.__name__} containing {expected_substr!r}, "
            f"got {type(exc).__name__}: {exc}"
        )
        return {
            "id": case_id,
            "category": category,
            "description": description,
            "inputs": inputs_repr,
            "expected": expected_label,
            "expected_repr": repr(expected_label),
            "expected_type": expected_exc_cls.__name__,
            "actual": f"{type(exc).__name__}: {exc}",
            "actual_repr": repr(f"{type(exc).__name__}: {exc}"),
            "actual_type": type(exc).__name__,
            "passed": matched,
            "error": error,
        }


def run_explicit_contract_checks(parrot):
    """Execute explicit input/expected/actual checks across all boundary partitions."""
    msg_1000 = (
        "This parrot wouldn't voom if you put 1000 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!"
    )
    msg_1000000_vooooom = (
        "This parrot wouldn't VOOOOOM if you put 1000000 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!"
    )
    msg_1001 = (
        "This parrot wouldn't voom if you put 1001 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!"
    )
    msg_1000_vooooom = (
        "This parrot wouldn't VOOOOOM if you put 1000 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!"
    )
    msg_1000001_vooooom = (
        "This parrot wouldn't VOOOOOM if you put 1000001 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!"
    )
    msg_0 = (
        "This parrot wouldn't voom if you put 0 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!"
    )
    msg_1 = (
        "This parrot wouldn't voom if you put 1 volts through it. "
        "Lovely plumage, the Norwegian Blue. It's a stiff!"
    )
    msg_empty_opts = (
        "This parrot wouldn't  if you put 0 volts through it. "
        "Lovely plumage, the . It's !"
    )
    msg_full_4 = (
        "This parrot wouldn't fly if you put 1000 volts through it. "
        "Lovely plumage, the Macaw. It's resting!"
    )

    value_specs = [
        ("anchor_pos_1000", "source_anchor", "1 positional arg anchor",
         "parrot(1000)", msg_1000, lambda: parrot(1000)),
        ("anchor_kw_1000", "source_anchor", "1 keyword arg anchor",
         "parrot(voltage=1000)", msg_1000, lambda: parrot(voltage=1000)),
        ("anchor_kw_1000000_vooooom", "source_anchor", "2 keyword args anchor",
         "parrot(voltage=1000000, action='VOOOOOM')", msg_1000000_vooooom,
         lambda: parrot(voltage=1000000, action="VOOOOOM")),
        ("neighbor_pos_1001", "derived_neighbor", "Derived neighbor voltage=1001 pos",
         "parrot(1001)", msg_1001, lambda: parrot(1001)),
        ("neighbor_kw_1001", "derived_neighbor", "Derived neighbor voltage=1001 kw",
         "parrot(voltage=1001)", msg_1001, lambda: parrot(voltage=1001)),
        ("neighbor_kw_1000_vooooom", "derived_neighbor", "Anchor voltage=1000 + action=VOOOOOM",
         "parrot(voltage=1000, action='VOOOOOM')", msg_1000_vooooom,
         lambda: parrot(voltage=1000, action="VOOOOOM")),
        ("neighbor_kw_1000001_vooooom", "derived_neighbor", "Neighbor voltage=1000001 + VOOOOOM",
         "parrot(voltage=1000001, action='VOOOOOM')", msg_1000001_vooooom,
         lambda: parrot(voltage=1000001, action="VOOOOOM")),
        ("interior_3_args_parrot_type", "valid_interior", "3 args overriding parrot_type",
         "parrot(1000, action='chirp', parrot_type='Macaw')",
         "This parrot wouldn't chirp if you put 1000 volts through it. "
         "Lovely plumage, the Macaw. It's a stiff!",
         lambda: parrot(1000, action="chirp", parrot_type="Macaw")),
        ("boundary_min_arity_0_pos", "valid_boundary", "Min arity 1 with voltage=0 positional",
         "parrot(0)", msg_0, lambda: parrot(0)),
        ("boundary_min_arity_0_kw", "valid_boundary", "Min arity 1 with voltage=0 keyword",
         "parrot(voltage=0)", msg_0, lambda: parrot(voltage=0)),
        ("boundary_unit_voltage", "valid_boundary", "Unit voltage=1 boundary",
         "parrot(1)", msg_1, lambda: parrot(1)),
        ("boundary_empty_optional_strs", "valid_boundary", "Empty string optional arguments",
         "parrot(0, state='', action='', parrot_type='')", msg_empty_opts,
         lambda: parrot(0, state="", action="", parrot_type="")),
        ("boundary_max_arity_4_pos", "valid_boundary", "Max arity 4 all positional",
         "parrot(1000, 'resting', 'fly', 'Macaw')", msg_full_4,
         lambda: parrot(1000, "resting", "fly", "Macaw")),
        ("boundary_max_arity_4_mixed", "valid_boundary", "Max arity 4 mixed pos + kw",
         "parrot(1000, 'resting', action='fly', parrot_type='Macaw')", msg_full_4,
         lambda: parrot(1000, "resting", action="fly", parrot_type="Macaw")),
        ("boundary_max_arity_4_kw_order", "valid_boundary", "Max arity 4 reordered keywords",
         "parrot(parrot_type='Macaw', action='fly', state='resting', voltage=1000)", msg_full_4,
         lambda: parrot(parrot_type="Macaw", action="fly", state="resting", voltage=1000)),
        ("boundary_empty_unpacking", "valid_boundary", "Empty *() and **{} unpacking on parrot",
         "parrot(1000, *(), **{})", msg_1000,
         lambda: parrot(1000, *(), **{})),
    ]
    results = [evaluate_value_case(*spec) for spec in value_specs]

    exception_specs = [
        ("unsupported_0_args", "unsupported_boundary", "Missing required voltage",
         "parrot()", TypeError, "voltage", lambda: parrot()),
        ("unsupported_5_pos_args", "unsupported_boundary", "Excess positional arguments",
         "parrot(1000, 'a stiff', 'voom', 'Norwegian Blue', 'extra')",
         TypeError, "positional arguments",
         lambda: parrot(1000, "a stiff", "voom", "Norwegian Blue", "extra")),
        ("unsupported_duplicate_voltage", "unsupported_boundary", "Duplicate voltage binding",
         "parrot(110, voltage=220)", TypeError, "multiple values",
         lambda: parrot(110, voltage=220)),
        ("unsupported_duplicate_state", "unsupported_boundary", "Duplicate optional binding",
         "parrot(1000, 'sleeping', state='awake')", TypeError, "multiple values",
         lambda: parrot(1000, "sleeping", state="awake")),
        ("unsupported_unknown_kw_only", "unsupported_boundary", "Unknown keyword only",
         "parrot(actor='John Cleese')", TypeError, "unexpected keyword argument",
         lambda: parrot(actor="John Cleese")),
        ("unsupported_unknown_kw_with_req", "unsupported_boundary", "Unknown kw with voltage",
         "parrot(1000, actor='John Cleese')", TypeError, "unexpected keyword argument",
         lambda: parrot(1000, actor="John Cleese")),
        ("unsupported_pos_after_kw", "unsupported_boundary", "Positional after keyword syntax",
         "compile(\"parrot(voltage=5.0, 'dead')\", '<string>', 'eval')",
         SyntaxError, "positional argument follows keyword argument",
         lambda: compile("parrot(voltage=5.0, 'dead')", "<string>", "eval")),
    ]
    results.extend(evaluate_exception_case(*spec) for spec in exception_specs)

    def mutation_probe():
        initial_defaults = parrot.__defaults__
        voltage_val = 1000
        action_val = "VOOOOOM"
        out = parrot(voltage=voltage_val, action=action_val)
        final_defaults = parrot.__defaults__
        return [
            list(initial_defaults) if initial_defaults is not None else None,
            out,
            voltage_val,
            action_val,
            list(final_defaults) if final_defaults is not None else None,
        ]

    results.append(
        evaluate_value_case(
            "mutation_isolation",
            "mutation_check",
            "Verify immutable defaults and caller bindings remain unchanged",
            "defaults -> parrot(voltage=1000, action='VOOOOOM') -> bindings & defaults",
            [["a stiff", "voom", "Norwegian Blue"], msg_1000_vooooom, 1000, "VOOOOOM",
             ["a stiff", "voom", "Norwegian Blue"]],
            mutation_probe,
        )
    )
    return results


def format_markdown_report(evidence):
    """Build a concise markdown report from structured evidence."""
    tools = evidence["tool_versions"]
    pytest_res = evidence["pytest_run"]
    cases = evidence["contract_checks"]
    passed_cases = sum(1 for item in cases if item["passed"])

    lines = [
        f"# Verification Report: {evidence['task_id']}",
        "",
        f"- **Timestamp (UTC):** {evidence['timestamp_utc']}",
        f"- **Overall Verdict:** {'PASS' if evidence['overall_passed'] else 'FAIL'}",
        f"- **Target File:** `{evidence['baseline_contract']['target_file']}`",
        "",
        "## Tool Versions & Command",
        "",
        f"- **`python3`:** `{tools['python3_version']}` (`{tools['python3_executable']}`)",
        f"- **`pytest`:** `{tools['pytest_version_output']}` "
        f"(installed: `pytest=={tools.get('installed_pytest_version') or 'missing'}`, "
        f"`py=={tools.get('installed_py_version') or 'none'}`)",
        f"- **Command Executed:** `{pytest_res['command']}`",
        f"- **Exit Code:** `{pytest_res['returncode']}`",
        f"- **Tests Executed:** `{pytest_res['test_count']}` "
        f"(failures={pytest_res['failures']}, errors={pytest_res['errors']}, "
        f"skipped={pytest_res['skipped']})",
        f"- **External I/O Mocking:** {pytest_res['external_io_mocking']}",
        f"- **Contract Check Mode:** {evidence.get('contract_check_mode', 'module_import')}",
        f"- **Compatibility Note:** {tools.get('compatibility_note', '')}",
        "",
    ]
    if pytest_res.get("startup_error"):
        lines.extend([
            "## Pytest Startup / Import Diagnostic",
            "",
            f"- **Diagnostic:** {pytest_res['startup_error']}",
            "",
        ])
    lines.extend([
        "## Baseline Contract",
        "",
        f"- **Public Inputs & Defaults:** "
        f"{evidence['baseline_contract']['public_inputs_and_defaults']}",
        f"- **Return Values:** {evidence['baseline_contract']['return_values']}",
        f"- **Observable Mutation:** {evidence['baseline_contract']['observable_mutation']}",
        f"- **External Dependencies / I/O:** "
        f"{evidence['baseline_contract']['external_dependencies_and_io']}",
        "",
        "## Boundary Table (Source Contract)",
        "",
        "| Dimension | Valid Boundary | Valid Interior | Unsupported Boundary | "
        "Expected | Citation |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for row in evidence["boundary_table"]:
        lines.append(
            f"| {row['dimension']} | `{row['valid_boundary']}` | `{row['valid_interior']}` | "
            f"`{row['unsupported_boundary']}` | {row['expected']} | `{row['source_citation']}` |"
        )

    lines.extend([
        "",
        "## Explicit Contract Checks",
        "",
        f"Passed `{passed_cases}/{len(cases)}` explicit checks.",
        "",
        "| ID | Category | Inputs | Expected | Actual | Result |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for item in cases:
        status = "PASS" if item["passed"] else f"FAIL ({item['error']})"
        lines.append(
            f"| `{item['id']}` | `{item['category']}` | `{item['inputs']}` | "
            f"`{item['expected_repr']}` (`{item['expected_type']}`) | "
            f"`{item['actual_repr']}` (`{item['actual_type']}`) | {status} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_evidence(work_dir, evidence):
    """Persist structured JSON and markdown evidence files into work/R30-T002/."""
    work_dir.mkdir(parents=True, exist_ok=True)
    json_path = work_dir / "evidence.json"
    md_path = work_dir / "report.md"
    json_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(format_markdown_report(evidence), encoding="utf-8")
    return json_path, md_path


def run_contract_checks_with_fallback(repo_root):
    """Load parrot via module import, or via AST isolation if pytest import fails."""
    try:
        target_module = load_target_module(repo_root)
        return run_explicit_contract_checks(target_module.parrot), "module_import", None
    except Exception as exc:  # pylint: disable=broad-except
        parrot_fn = load_parrot_without_pytest(repo_root)
        return (
            run_explicit_contract_checks(parrot_fn),
            "ast_isolated_without_pytest",
            f"{type(exc).__name__}: {exc}",
        )


def execute_contract_checks(repo_root, tool_versions):
    """Run explicit contract checks in-process or via the pytest interpreter when needed."""
    pytest_python = tool_versions.get("pytest_python_shebang")
    if importlib.util.find_spec("pytest") is None and pytest_python:
        proc = subprocess.run(
            [pytest_python, str(Path(__file__).resolve()), "--contract-only"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            raise RuntimeError(f"Contract check subprocess failed: {detail}")
        payload = json.loads(proc.stdout)
        return payload["checks"], payload["mode"], payload["import_error"]

    return run_contract_checks_with_fallback(repo_root)


def main():
    """Execute pytest and explicit contract checks, save evidence, and return status code."""
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]

    if "--contract-only" in sys.argv[1:]:
        checks, mode, import_error = run_contract_checks_with_fallback(repo_root)
        print(json.dumps({"checks": checks, "mode": mode, "import_error": import_error}))
        return 0

    pytest_base_cmd = resolve_pytest_command()
    tool_versions = collect_tool_versions(pytest_base_cmd)
    pytest_run = run_scoped_pytest(pytest_base_cmd, repo_root, tool_versions)

    contract_check_mode = "error"
    module_import_error = None
    try:
        contract_checks, contract_check_mode, module_import_error = execute_contract_checks(
            repo_root, tool_versions
        )
    except Exception as exc:  # pylint: disable=broad-except
        error_msg = f"{type(exc).__name__}: {exc}"
        if pytest_run.get("startup_error"):
            error_msg = (
                f"Target module imports pytest, which crashed on import ({error_msg}). "
                f"{pytest_run['startup_error']}"
            )
        contract_checks = [{
            "id": "module_load",
            "category": "setup",
            "description": "Load target module and parrot symbol",
            "inputs": TARGET_TEST_RELPATH,
            "expected": "loadable parrot callable",
            "expected_repr": "'loadable parrot callable'",
            "expected_type": "callable",
            "actual": None,
            "actual_repr": "<exception>",
            "actual_type": type(exc).__name__,
            "passed": False,
            "error": error_msg,
        }]

    all_cases_passed = all(item["passed"] for item in contract_checks)
    overall_passed = pytest_run["passed"] and all_cases_passed

    evidence = {
        "task_id": TASK_ID,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "overall_passed": overall_passed,
        "contract_check_mode": contract_check_mode,
        "module_import_error": module_import_error,
        "tool_versions": tool_versions,
        "baseline_contract": BASELINE_CONTRACT,
        "boundary_table": BOUNDARY_TABLE,
        "pytest_run": pytest_run,
        "contract_checks": contract_checks,
    }
    json_path, md_path = write_evidence(work_dir, evidence)

    print(f"[{TASK_ID}] python3={tool_versions['python3_version']} | "
          f"{tool_versions['pytest_version_output']}")
    print(f"[{TASK_ID}] Command: {pytest_run['command']}")
    print(f"[{TASK_ID}] Pytest: returncode={pytest_run['returncode']}, "
          f"tests={pytest_run['test_count']}, failures={pytest_run['failures']}, "
          f"errors={pytest_run['errors']}")
    print(f"[{TASK_ID}] Contract checks mode: {contract_check_mode}")
    if module_import_error:
        print(f"[{TASK_ID}] Module import fallback reason: {module_import_error}")
    if pytest_run.get("startup_error"):
        print(f"[{TASK_ID}] Pytest Startup Error: {pytest_run['startup_error']}",
              file=sys.stderr)
    for item in contract_checks:
        tag = "PASS" if item["passed"] else "FAIL"
        print(f"  [{tag}] {item['category']} | {item['inputs']} -> "
              f"expected={item['expected_repr']} ({item['expected_type']}), "
              f"actual={item['actual_repr']} ({item['actual_type']})")
        if item["error"]:
            print(f"         error: {item['error']}")
    print(f"[{TASK_ID}] Evidence saved to {json_path} and {md_path}")

    if not overall_passed:
        print(f"[{TASK_ID}] VERIFICATION FAILED", file=sys.stderr)
        return 1
    print(f"[{TASK_ID}] VERIFICATION PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
