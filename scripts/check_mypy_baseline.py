"""Fail when Mypy adds diagnostics beyond the reviewed baseline."""

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import TypeAlias


ROOT = Path(__file__).resolve().parents[1]
BASELINE_PATH = ROOT / "mypy-baseline.json"
Diagnostic: TypeAlias = tuple[str, str, str]
DIAGNOSTIC_RE = re.compile(r"^(?P<path>.*?):\d+(?::\d+)?: error: (?P<detail>.*)$")
SUMMARY_RE = re.compile(
    r"^Found (?P<count>\d+) errors? in (?P<files>\d+) files? "
    r"\(checked (?P<checked>\d+) source files?\)$"
)
SUCCESS_RE = re.compile(r"^Success: no issues found in (?P<checked>\d+) source files?$")


class BaselineCheckError(Exception):
    """Raised when Mypy output is incomplete or cannot be compared safely."""


@dataclass(frozen=True)
class MypyRun:
    diagnostics: Counter[Diagnostic]
    checked_source_files: int


def _normalize_path(path: str) -> str:
    normalized = path.replace("\\", "/")
    if normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def _diagnostic_from_line(line: str) -> Diagnostic | None:
    match = DIAGNOSTIC_RE.match(line)
    if match is None:
        return None

    detail = match.group("detail").strip()
    code_match = re.search(r"\s+\[([^\]]+)\]$", detail)
    if code_match:
        message = detail[:code_match.start()].rstrip()
        code = code_match.group(1)
    else:
        message = detail
        code = ""
    return (_normalize_path(match.group("path")), code, message)


def parse_mypy_output(output: str, *, return_code: int, minimum_checked: int = 0) -> MypyRun:
    if return_code not in {0, 1}:
        raise BaselineCheckError(f"Mypy exited unexpectedly with status {return_code}.")
    if "internal error" in output.lower() or "traceback (most recent call last)" in output.lower():
        raise BaselineCheckError("Mypy crashed.")
    if "errors prevented further checking" in output.lower():
        raise BaselineCheckError("Mypy stopped early.")

    diagnostics: Counter[Diagnostic] = Counter()
    summary: tuple[int, int, int] | None = None
    successful_file_count: int | None = None

    for line in output.splitlines():
        diagnostic = _diagnostic_from_line(line)
        if diagnostic is not None:
            diagnostics[diagnostic] += 1
            continue

        summary_match = SUMMARY_RE.match(line)
        if summary_match:
            summary = (
                int(summary_match.group("count")),
                int(summary_match.group("files")),
                int(summary_match.group("checked")),
            )
            continue

        success_match = SUCCESS_RE.match(line)
        if success_match:
            successful_file_count = int(success_match.group("checked"))
            continue

        if ": error:" in line or line.startswith("error:"):
            raise BaselineCheckError(f"Unparsed Mypy error output: {line}")

    if summary is None and successful_file_count is None:
        raise BaselineCheckError("Mypy output has no completion summary; refusing partial results.")

    if summary is not None:
        reported_count, reported_files, checked_files = summary
        actual_files = len({diagnostic[0] for diagnostic in diagnostics})
        if reported_count != sum(diagnostics.values()) or reported_files != actual_files:
            raise BaselineCheckError(
                "Mypy summary does not match parsed diagnostics; refusing partial results."
            )
        if return_code != 1 or reported_count == 0:
            raise BaselineCheckError("Mypy exit status does not match its diagnostic summary.")
    else:
        checked_files = successful_file_count or 0
        if return_code != 0 or diagnostics:
            raise BaselineCheckError("Mypy success summary does not match its exit status.")

    if checked_files < minimum_checked:
        raise BaselineCheckError(
            f"Mypy checked only {checked_files} source files; baseline requires at least "
            f"{minimum_checked}."
        )

    return MypyRun(diagnostics=diagnostics, checked_source_files=checked_files)


def diagnostics_over_baseline(
    current: Counter[Diagnostic],
    baseline: Counter[Diagnostic],
) -> Counter[Diagnostic]:
    return current - baseline


def _read_baseline(path: Path) -> tuple[str, int, Counter[Diagnostic]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        version = data["mypy_version"]
        checked_source_files = data["checked_source_files"]
        rows = data["diagnostics"]
        baseline: Counter[Diagnostic] = Counter()
        for row in rows:
            key = (
                _normalize_path(row["path"]),
                row["code"],
                row["message"],
            )
            count = row["count"]
            if not isinstance(count, int) or count < 1:
                raise ValueError("Diagnostic counts must be positive integers.")
            baseline[key] += count
        if not isinstance(checked_source_files, int) or checked_source_files < 1:
            raise ValueError("checked_source_files must be a positive integer.")
        return version, checked_source_files, baseline
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise BaselineCheckError(f"Cannot read Mypy baseline {path}: {error}") from error


def _write_baseline(path: Path, version: str, run: MypyRun) -> None:
    diagnostics = [
        {
            "path": path_name,
            "code": code,
            "message": message,
            "count": count,
        }
        for (path_name, code, message), count in sorted(run.diagnostics.items())
    ]
    data = {
        "mypy_version": version,
        "checked_source_files": run.checked_source_files,
        "diagnostics": diagnostics,
    }
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _run_mypy_version() -> str:
    result = subprocess.run(
        [sys.executable, "-m", "mypy", "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise BaselineCheckError(f"Could not determine Mypy version: {result.stderr.strip()}")
    match = re.match(r"mypy ([0-9][0-9.]*)", result.stdout.strip())
    if match is None:
        raise BaselineCheckError(f"Unexpected Mypy version output: {result.stdout.strip()}")
    return match.group(1)


def _run_mypy(minimum_checked: int) -> MypyRun:
    result = subprocess.run(
        [sys.executable, "-m", "mypy", "app"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    output = result.stdout + result.stderr
    try:
        return parse_mypy_output(
            output,
            return_code=result.returncode,
            minimum_checked=minimum_checked,
        )
    except BaselineCheckError:
        if output:
            print(output, file=sys.stderr, end="" if output.endswith("\n") else "\n")
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--update-baseline",
        action="store_true",
        help="Replace the checked-in baseline after a complete Mypy run.",
    )
    args = parser.parse_args()

    try:
        version = _run_mypy_version()
        minimum_checked = 0
        baseline: Counter[Diagnostic] = Counter()
        if not args.update_baseline:
            baseline_version, minimum_checked, baseline = _read_baseline(BASELINE_PATH)
            if version != baseline_version:
                raise BaselineCheckError(
                    f"Mypy version {version} does not match baseline version {baseline_version}."
                )

        run = _run_mypy(minimum_checked)
        if args.update_baseline:
            _write_baseline(BASELINE_PATH, version, run)
            print(
                f"Updated Mypy baseline for {sum(run.diagnostics.values())} diagnostics "
                f"across {run.checked_source_files} source files."
            )
            return 0

        added = diagnostics_over_baseline(run.diagnostics, baseline)
        if added:
            print("Mypy added diagnostics beyond the baseline:", file=sys.stderr)
            for (path_name, code, message), count in sorted(added.items()):
                code_label = f" [{code}]" if code else ""
                print(
                    f"  +{count} {path_name}: error: {message}{code_label}",
                    file=sys.stderr,
                )
            return 1

        current_count = sum(run.diagnostics.values())
        baseline_count = sum(baseline.values())
        print(
            f"Mypy baseline passed: {current_count} diagnostics "
            f"({baseline_count - current_count} fewer than baseline), "
            f"{run.checked_source_files} source files checked with Mypy {version}."
        )
        return 0
    except (BaselineCheckError, subprocess.TimeoutExpired) as error:
        print(f"Mypy baseline check failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
