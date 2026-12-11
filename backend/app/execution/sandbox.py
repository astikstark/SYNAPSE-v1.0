from __future__ import annotations

import ast
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SandboxResult:
    passed: bool
    exit_code: int
    stdout: str
    stderr: str
    blocked_reasons: list[str]


class ExecutionSandbox:
    """Isolated sandbox for validating code/patches before applying changes."""

    BLOCKED_PYTHON_CALLS = {"system", "popen", "rmtree", "remove", "unlink"}
    BLOCKED_MODULES = {"ctypes", "winreg"}

    def inspect_python_ast(self, code: str) -> list[str]:
        issues: list[str] = []
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return [f"SyntaxError at line {exc.lineno}: {exc.msg}"]

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in self.BLOCKED_MODULES:
                        issues.append(f"Blocked module import: {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if node.module and node.module.split(".")[0] in self.BLOCKED_MODULES:
                    issues.append(f"Blocked module import: {node.module}")
            elif isinstance(node, ast.Attribute):
                if node.attr in self.BLOCKED_PYTHON_CALLS:
                    issues.append(f"Potentially destructive attribute call: {node.attr}")
        return issues

    def run_python_isolated(self, code: str, timeout_seconds: int = 10) -> SandboxResult:
        issues = self.inspect_python_ast(code)
        if issues:
            return SandboxResult(passed=False, exit_code=-1, stdout="", stderr="; ".join(issues), blocked_reasons=issues)

        with tempfile.TemporaryDirectory(prefix="synapse_sandbox_") as tmpdir:
            script_path = Path(tmpdir) / "sandbox_task.py"
            script_path.write_text(code, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-I", str(script_path)],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            return SandboxResult(
                passed=proc.returncode == 0,
                exit_code=proc.returncode,
                stdout=proc.stdout.strip(),
                stderr=proc.stderr.strip(),
                blocked_reasons=[],
            )


execution_sandbox = ExecutionSandbox()
