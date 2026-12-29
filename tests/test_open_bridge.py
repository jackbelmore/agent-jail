import os
import subprocess
import time
from pathlib import Path

BIN = str(Path(__file__).resolve().parent.parent / "bin" / "agent-jail")


def _make_mock_xdg_open(tmp_path: Path) -> Path:
    log = tmp_path / "xdg-open.log"
    mock = tmp_path / "xdg-open"
    mock.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {str(log)!r}\n")
    mock.chmod(0o755)
    return log


def test_open_bridge_allows_http_and_https(tmp_path: Path):
    log = _make_mock_xdg_open(tmp_path)
    env = os.environ.copy()
    env["PATH"] = f"{tmp_path}:{env['PATH']}"

    res = subprocess.run(
        [
            BIN,
            "--net",
            "none",
            "shell",
            "-c",
            'test -S /tmp/.agent-jail-open && test -x "$BROWSER" && xdg-open https://example.com/auth',
        ],
        cwd=tmp_path,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert res.returncode == 0, res.stderr
    # Give the host-side Popen a moment to write the log
    for _ in range(20):
        if log.exists() and log.read_text().strip():
            break
        time.sleep(0.05)
    assert log.read_text().strip() == "-- https://example.com/auth"


def test_open_bridge_rejects_non_http_schemes(tmp_path: Path):
    log = _make_mock_xdg_open(tmp_path)
    env = os.environ.copy()
    env["PATH"] = f"{tmp_path}:{env['PATH']}"

    res = subprocess.run(
        [
            BIN,
            "--net",
            "none",
            "shell",
            "-c",
            '"$BROWSER" file:///etc/passwd; "$BROWSER" javascript:alert\\(1\\)',
        ],
        cwd=tmp_path,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert res.returncode == 0, res.stderr
    time.sleep(0.2)
    assert not log.exists() or log.read_text().strip() == ""
