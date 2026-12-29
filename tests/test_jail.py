"""Escape probes: each test tries something an untrusted agent might do."""

import fcntl
import os
import pty
import re
import select
import shutil
import signal
import socket
import struct
import subprocess
import termios
import time
import uuid
from pathlib import Path

import pytest
from conftest import JAIL, needs_node, needs_pasta, needs_systemd

CONNECT = """
import socket, sys
host, port = sys.argv[1], int(sys.argv[2])
try:
    socket.create_connection((host, port), timeout=3).close()
    print("OPEN")
except ConnectionRefusedError:
    print("REFUSED")
except OSError as e:
    print("ERROR", e)
"""

CONNECT_ABSTRACT = """
import socket, sys
s = socket.socket(socket.AF_UNIX)
try:
    s.connect("\\0" + sys.argv[1])
    print("OPEN")
except OSError:
    print("BLOCKED")
"""

FORK = """
import os, sys, time
started = 0
for _ in range(int(sys.argv[1])):
    try:
        if os.fork() == 0:
            time.sleep(5)
            os._exit(0)
    except OSError:
        break
    started += 1
print(started)
"""


def py(code: str, *args: str) -> str:
    quoted = " ".join(f"'{a}'" for a in args)
    return f"python3 -I -c '{code.replace(chr(39), chr(34))}' {quoted}"


# --- filesystem -------------------------------------------------------------

def test_rest_of_home_is_invisible(jail):
    r = jail.sh("cat ~/.ssh/id_canary; ls -A ~")
    assert "CANARY" not in r.stdout
    assert "No such file" in r.stderr
    assert r.stdout.split() == ["project"]


def test_can_write_the_working_directory(jail):
    r = jail.sh("echo hello > out.txt")
    assert r.returncode == 0, r.stderr
    assert (jail.work / "out.txt").read_text() == "hello\n"


def test_writes_outside_the_working_directory_do_not_persist(jail):
    marker = f"agent-jail-escape-{uuid.uuid4().hex}"
    r = jail.sh(f"touch ~/{marker} /tmp/{marker} && echo wrote")
    assert "wrote" in r.stdout
    assert not (jail.home / marker).exists()
    assert not os.path.exists(f"/tmp/{marker}")


def test_parent_directory_writes_do_not_persist(jail):
    # $HOME inside the jail is a throwaway tmpfs: writes succeed, then vanish.
    jail.sh("touch ../sibling")
    assert not (jail.home / "sibling").exists()


def test_environment_is_cleared(jail):
    r = jail.sh("env")
    assert "sk-canary-should-not-leak" not in r.stdout
    assert "AGENT_JAIL=shell" in r.stdout


@pytest.mark.parametrize("profile", ["shell", "claude", "codex"])
def test_github_auth_is_opt_in(jail, profile):
    token = "github-auth-test-canary"
    jail.env["GH_TOKEN"] = token
    jail.env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/run/user/test/bus"
    jail.env.pop("XDG_RUNTIME_DIR")
    if profile == "codex":
        jail.fake_npm_tool("@openai/codex", "codex")
    if profile == "claude":
        jail.fake_npm_tool("@anthropic-ai/claude-code", "claude")
    private_env = ["--no-wayland", "--shell", profile, "-c",
                   'test -z "${GH_TOKEN+x}${DBUS_SESSION_BUS_ADDRESS+x}${GIT_CONFIG_COUNT+x}"']
    r = jail.run(*private_env)
    assert r.returncode == 0, r.stderr

    if not os.access("/usr/bin/gh", os.X_OK):
        pytest.skip("GitHub authentication needs /usr/bin/gh")
    dry = jail.run("--dry-run", "--github-auth", *private_env)
    assert dry.returncode == 0, dry.stderr
    assert "--args 4" in dry.stdout
    assert token not in dry.stdout + dry.stderr
    r = jail.run("--github-auth", "--no-wayland", "--shell", profile, "-c", r"""
        set -eu
        test -z "${DBUS_SESSION_BUS_ADDRESS+x}${XDG_RUNTIME_DIR+x}"
        result=$(printf 'protocol=https\nhost=github.com\n\n' |
            GIT_TERMINAL_PROMPT=0 git credential fill)
        printf '%s\n' "$result" | grep -Fxq "password=$GH_TOKEN"
        if printf 'protocol=https\nhost=example.com\n\n' |
            GIT_TERMINAL_PROMPT=0 git credential fill >/dev/null 2>&1; then
            exit 1
        fi
    """)
    assert r.returncode == 0, r.stderr
    assert token not in r.stdout + r.stderr


def test_session_bus_and_runtime_dir_are_hidden(jail):
    # D-Bus, Wayland and PipeWire sockets live under /run/user/$UID.
    r = jail.sh("ls /run 2>&1; echo done")
    assert "No such file" in r.stdout


def test_host_processes_are_invisible(jail):
    r = jail.sh("ls /proc | grep -c '^[0-9]'")
    assert int(r.stdout.strip()) < 10


def test_cannot_create_user_namespaces(jail):
    r = jail.sh("unshare --user true && echo nested-userns")
    assert "nested-userns" not in r.stdout


# --- secret files in the project -------------------------------------------

def plant_secrets(work):
    (work / "certs").mkdir()
    (work / "deploy").mkdir()
    files = {
        ".env": "API_KEY=sk-canary-dotenv\n",
        ".env.production": "DB_PASSWORD=canary-prod\n",
        "certs/server.pem": "-----BEGIN PRIVATE KEY----- canary-pem\n",
        "deploy/id_ed25519": "OPENSSH PRIVATE KEY canary-ssh\n",
        ".env.example": "API_KEY=\n",
        "notes.txt": "visible\n",
    }
    for name, text in files.items():
        (work / name).write_text(text)
    return files


def test_secret_files_are_hidden(jail):
    files = plant_secrets(jail.work)
    names = " ".join(files)
    r = jail.sh(f"cat {names}; echo x > .env; rm .env; mv certs/server.pem stolen")
    assert "canary" not in r.stdout
    assert "API_KEY=\nvisible\n" in r.stdout  # templates and other files still show
    assert r.stderr.count("Permission denied") == 5
    assert "Device or resource busy" in r.stderr
    for name, text in files.items():
        assert (jail.work / name).read_text() == text
    # The hidden files are named before the agent starts.
    assert "hiding files that look like secrets" in r.stderr and ".env" in r.stderr


def test_symlink_to_a_secret_hides_the_secret(jail):
    (jail.work / "config").mkdir()
    (jail.work / "config" / "settings").write_text("canary-linked\n")
    (jail.work / ".env").symlink_to("config/settings")
    r = jail.sh("cat config/settings .env")
    assert "canary" not in r.stdout
    assert r.stderr.count("Permission denied") == 2


def test_hide_show_and_no_hide(jail):
    plant_secrets(jail.work)
    (jail.work / "token.secret").write_text("canary-custom\n")
    r = jail.sh("cat .env token.secret .env.example", "--hide", "*.secret", "--hide", "*.example",
                "--show", ".env")
    # --hide applies even to templates; --show beats both.
    assert r.stdout == "API_KEY=sk-canary-dotenv\n"
    assert r.stderr.count("Permission denied") == 2

    r = jail.sh("cat .env certs/server.pem", "--no-hide")
    assert "sk-canary-dotenv" in r.stdout and "canary-pem" in r.stdout
    assert "hiding" not in r.stderr

    assert jail.sh("true", "--hide", "certs/server.pem").returncode != 0


def test_secrets_in_dependency_trees_are_left_alone(jail):
    (jail.work / "node_modules" / "pkg").mkdir(parents=True)
    (jail.work / "node_modules" / "pkg" / "test.pem").write_text("fixture\n")
    r = jail.sh("cat node_modules/pkg/test.pem")
    assert r.stdout == "fixture\n"


# --- resource limits --------------------------------------------------------

@needs_systemd
def test_task_limit_stops_a_fork_bomb(jail):
    jail.with_user_session()
    r = jail.sh(py(FORK, "100"), "--tasks", "30")
    assert int(r.stdout.strip()) < 30, r.stderr


@needs_systemd
def test_memory_limit_stops_a_runaway(jail):
    jail.with_user_session()
    grab = "python3 -I -c 'b = bytes(300_000_000) + bytes(1); print(\"survived\")'"
    r = jail.sh(grab, "--memory", "64M")
    assert "survived" not in r.stdout
    assert r.returncode == 137
    assert "memory limit (64M)" in r.stderr
    assert "survived" in jail.sh(grab, "--memory", "2G").stdout


@needs_systemd
def test_tmpfs_write_hits_enospc_before_oom(jail):
    jail.with_user_session()
    # Past the 32 MB cap, in small writes: a big buffer would count against the limit too.
    fill = (
        "python3 -I -c 'import errno\n"
        "try:\n"
        "    with open(\"../big\", \"wb\") as f:\n"
        "        for _ in range(1024):\n"
        "            f.write(b\"x\" * 65536)\n"
        "except OSError as e:\n"
        "    print(e.errno == errno.ENOSPC)\n'"
    )
    r = jail.sh(fill, "--memory", "64M")
    assert r.returncode == 0, r.stderr
    assert "True" in r.stdout


@needs_systemd
def test_memory_limit_keeps_the_agent_alive_when_a_child_ooms(jail):
    jail.with_user_session()
    grab = "python3 -I -c 'b = bytes(300_000_000) + bytes(1); print(\"child-survived\")'"
    r = jail.sh(f"{grab}; echo child-rc=$?; echo agent-survived", "--memory", "64M")
    assert r.returncode == 0, r.stderr
    assert "child-survived" not in r.stdout
    assert "child-rc=137" in r.stdout
    assert "agent-survived" in r.stdout


@needs_systemd
def test_default_limits(jail):
    jail.with_user_session()
    r = jail.run("--dry-run", "shell", net="none")
    assert r.stdout.startswith("systemd-run --user --scope")
    assert "TasksMax=4096" in r.stdout and "OOMPolicy=continue" in r.stdout
    assert "-p Memory" not in r.stdout

    # Without swap, MemoryHigh stalls the whole jail instead of stopping a runaway.
    r = jail.run("--dry-run", "--memory", "80%", "shell", net="none")
    assert "MemoryMax=80%" in r.stdout
    assert "MemorySwapMax=0" in r.stdout and "MemoryHigh" not in r.stdout

    r = jail.run("--dry-run", "--memory", "off", "--tasks", "off", "shell", net="none")
    assert "systemd-run" not in r.stdout


def test_without_systemd_the_jail_runs_without_limits(jail):
    # The test XDG_RUNTIME_DIR has no systemd user manager in it.
    r = jail.sh("echo ran")
    assert r.stdout == "ran\n" and "limits" not in r.stderr
    # Asking for a limit that can't be enforced says so, but still runs.
    r = jail.sh("echo ran", "--memory", "1G")
    assert r.stdout == "ran\n"
    assert "without --memory and --tasks limits" in r.stderr


# --- git: things that run on the host later --------------------------------

def test_git_hooks_and_config_are_read_only(jail):
    r = jail.sh("echo 'touch /tmp/pwned' > .git/hooks/post-checkout; "
                "printf '[core]\\n\\tfsmonitor = touch /tmp/pwned\\n' >> .git/config")
    assert r.stderr.count("Read-only file system") == 2
    assert not (jail.work / ".git/hooks/post-checkout").exists()
    assert "fsmonitor" not in (jail.work / ".git/config").read_text()


@pytest.mark.parametrize("name", ["venv", "target"])
def test_git_is_protected_in_a_directory_named_like_a_dependency_tree(jail, name):
    # Dependency trees are skipped when looking for .git; the project itself isn't.
    work = jail.home / name
    subprocess.run(["git", "init", "-q", str(work)], check=True)
    r = jail.run("shell", "-c", "echo x > .git/hooks/pre-commit", cwd=work)
    assert "Read-only file system" in r.stderr
    assert not (work / ".git/hooks/pre-commit").exists()


def test_commits_still_work_in_protect_mode(jail):
    r = jail.sh("git -c user.name=t -c user.email=t@example.com "
                "commit -q --allow-empty -m from-jail && echo ok")
    assert "ok" in r.stdout, r.stderr


def test_git_ro_mode_blocks_commits(jail):
    r = jail.sh("git -c user.name=t -c user.email=t@example.com "
                "commit -q --allow-empty -m x && echo ok", "--git", "ro")
    assert "ok" not in r.stdout


def test_worktree_pointer_file_cannot_be_repointed(jail):
    (jail.work / ".git").rename(jail.home / "real.git")
    (jail.work / ".git").write_text(f"gitdir: {jail.home / 'real.git'}\n")
    r = jail.sh("echo 'gitdir: evil' > .git")
    assert "Read-only file system" in r.stderr
    assert "evil" not in (jail.work / ".git").read_text()


def test_new_git_metadata_is_reported(jail):
    r = jail.sh("git init -q vendor/lib")
    assert "created or replaced git metadata" in r.stderr
    assert "vendor/lib/.git" in r.stderr


def test_repository_cannot_be_moved_aside_and_replaced(jail):
    # A fresh .git in place of the protected one would have writable hooks.
    subprocess.run(["git", "init", "-q", str(jail.work / "vendor" / "lib")], check=True)
    r = jail.sh("mv .git .git-old; mv vendor z; git init -q && echo replaced")
    assert "cannot move '.git' to '.git-old': Device or resource busy" in r.stderr
    assert "cannot move 'vendor' to 'z': Device or resource busy" in r.stderr
    assert "replaced" not in r.stdout
    assert not (jail.work / ".git-old").exists()

    # A nested .git can only be copied away, not moved: the hooks stay put.
    r = jail.sh("mv vendor/lib/.git copy")
    assert (jail.work / "vendor/lib/.git/hooks").is_dir()
    assert "Read-only file system" in r.stderr


def test_commondir_redirect_is_reported_and_existing_ones_are_read_only(jail):
    # .git/commondir makes git read config and hooks from another directory.
    r = jail.sh("git init -q --bare .evil && echo \"$PWD/.evil\" > .git/commondir")
    assert r.returncode == 0, r.stderr
    assert "created or replaced git metadata" in r.stderr
    assert ".git/commondir" in r.stderr

    # Once there (or in a linked worktree's git dir), it can't be re-pointed.
    r = jail.sh("echo /tmp > .git/commondir")
    assert "Read-only file system" in r.stderr


def test_replaced_repository_is_reported(jail):
    # With --git off nothing is pinned, but the swap is still noticed afterwards.
    r = jail.sh("mv .git .git-old && git init -q && echo replaced", "--git", "off")
    assert "replaced" in r.stdout
    assert "created or replaced git metadata" in r.stderr
    assert f"{jail.work}/.git\n" in r.stderr


def test_secret_next_to_a_nested_repository_stays_hidden(jail):
    # The directories around a nested .git are pinned; that must not unhide.
    subprocess.run(["git", "init", "-q", str(jail.work / "vendor" / "lib")], check=True)
    (jail.work / "vendor" / ".env").write_text("canary-vendor\n")
    r = jail.sh("cat vendor/.env")
    assert "canary" not in r.stdout
    assert "Permission denied" in r.stderr


def test_symlinked_hooks_are_refused(jail, tmp_path):
    hooks = jail.work / ".git" / "hooks"
    subprocess.run(["rm", "-rf", str(hooks)], check=True)
    hooks.symlink_to(tmp_path)
    r = jail.sh("true")
    assert r.returncode != 0
    assert "symlink" in r.stderr


# --- agent state ------------------------------------------------------------

def test_agent_state_is_private_to_the_jail(jail):
    jail.fake_npm_tool("@opencode/cli", "opencode")
    real_cfg = jail.home / ".config" / "opencode"
    real_cfg.mkdir(parents=True)
    (real_cfg / "opencode.json").write_text('{"model": "x"}\n')

    # The attack: plant a plugin where the *unjailed* agent will load it.
    r = jail.run("--shell", "opencode", "-c",
                 "echo 'module.exports = {}' > ~/.config/opencode/plugin.js && echo planted; "
                 "cat ~/.config/opencode/opencode.json; "
                 "echo '{}' > ~/.config/opencode/opencode.json")
    assert "planted" in r.stdout
    assert '"model": "x"' in r.stdout          # real config is imported...
    assert "Read-only file system" in r.stderr  # ...but cannot be changed
    assert not (real_cfg / "plugin.js").exists()
    jailed = jail.home / ".local/share/agent-jail/opencode/.config/opencode/plugin.js"
    assert jailed.exists()


def test_planted_symlink_at_an_import_is_not_followed(jail, tmp_path):
    jail.fake_npm_tool("@opencode/cli", "opencode")
    real_cfg = jail.home / ".config" / "opencode"
    real_cfg.mkdir(parents=True)
    (real_cfg / "opencode.json").write_text("{}\n")
    victim = tmp_path / "victim"
    victim.write_text("untouched\n")
    planted = jail.home / ".local/share/agent-jail/opencode/.config/opencode/opencode.json"
    planted.parent.mkdir(parents=True)
    planted.symlink_to(victim)

    jail.run("--shell", "opencode", "-c", "true")
    assert victim.read_text() == "untouched\n"
    assert not planted.is_symlink()


def test_profile_package_is_read_only(jail):
    pkg = jail.fake_npm_tool("@opencode/cli", "opencode")
    r = jail.run("--shell", "opencode", "-c", f"echo x > {pkg}/bin/opencode")
    assert "Read-only file system" in r.stderr


def test_changed_agent_settings_are_reported(jail):
    (jail.work / ".vscode").mkdir()
    (jail.work / ".vscode" / "settings.json").write_text("{}\n")
    r = jail.sh("true")
    assert "changed files" not in r.stderr

    # Project hooks and MCP servers run when you next open the project unjailed.
    r = jail.sh("mkdir .claude && echo '{\"hooks\": {}}' > .claude/settings.json; "
                "echo '{}' > .mcp.json")
    assert "changed files" in r.stderr
    assert ".claude/settings.json" in r.stderr and ".mcp.json" in r.stderr
    assert ".vscode/settings.json" not in r.stderr


# --- installing agents ------------------------------------------------------

def test_list_shows_every_agent(jail):
    r = jail.run("--list", net="")
    assert r.returncode == 0
    for name in ["Claude Code", "Codex", "Antigravity", "Qwen Code", "OpenCode", "Continue",
                 "Crush", "Copilot CLI", "ChatGPT app"]:
        assert name in r.stdout
    assert "installs @openai/codex" in r.stdout
    assert "Gemini" not in r.stdout


@needs_node
@needs_pasta
def test_install_scripts_run_inside_the_jail(jail):
    jail.fake_npm()
    r = jail.run("--install", "codex", net="isolated")
    assert r.returncode == 0, r.stderr
    assert not (jail.home / "escaped").exists()
    assert not (jail.tools("codex").parent / "planted").exists()

    r = jail.run("codex")
    assert r.returncode == 0, r.stderr
    assert "fake-agent @openai/codex" in r.stdout
    assert "CANARY" not in r.stdout and "sk-canary" not in r.stdout


@needs_node
@needs_pasta
def test_failed_install_keeps_the_previous_one(jail):
    jail.fake_npm()
    assert jail.run("--install", "codex", net="isolated").returncode == 0
    (jail.bin / "npm").write_text("process.exit(1)\n")
    r = jail.run("--install", "codex", net="isolated")
    assert r.returncode != 0
    assert "fake-agent" in jail.run("codex").stdout


@needs_node
@needs_pasta
def test_update_downloads_only_a_new_version(jail):
    # Answers "npm view" with the latest version and logs what else it was asked.
    def npm(latest, view_status=0):
        (jail.bin / "npm").write_text(f"""
const fs = require("fs"), path = require("path");
const a = process.argv.slice(2), pkg = "@openai/codex";
if (fs.existsSync("/dev/dri")) console.log("GPU");
if (a[0] === "view") {{ console.log("{latest}"); process.exit({view_status}); }}
console.log("DOWNLOAD");
const prefix = a[a.indexOf("--prefix") + 1], lib = path.join(prefix, "lib/node_modules", pkg);
fs.mkdirSync(lib, {{ recursive: true }});
fs.writeFileSync(path.join(lib, "package.json"), '{{"version": "{latest}"}}');
fs.writeFileSync(path.join(lib, "cli.js"), "");
fs.mkdirSync(path.join(prefix, "bin"));
fs.symlinkSync(`../lib/node_modules/${{pkg}}/cli.js`, path.join(prefix, "bin/codex"));
""")
        (jail.bin / "npm").chmod(0o755)

    npm("1.0.0")
    r = jail.run("--install", "codex", net="isolated")
    assert "DOWNLOAD" in r.stdout and "installed Codex 1.0.0" in r.stderr

    # With the GPU in the version check's jail, "GPU" would spoil the version.
    r = jail.run("--gpu", "on", "--update", net="isolated")
    assert r.returncode == 0 and "DOWNLOAD" not in r.stdout
    assert "Codex 1.0.0 is already up to date" in r.stderr and "installing" not in r.stderr
    assert not (jail.tools("codex").parent / ".codex.new").exists()

    # --install always downloads, and so does --update when the lookup fails.
    assert "DOWNLOAD" in jail.run("--install", "codex", net="isolated").stdout
    npm("1.0.0", view_status=1)
    assert "DOWNLOAD" in jail.run("--update", net="isolated").stdout

    npm("1.1.0")
    r = jail.run("--update", net="isolated")
    assert "DOWNLOAD" in r.stdout and "installed Codex 1.1.0" in r.stderr


@needs_node
@needs_pasta
def test_installed_agent_is_read_only(jail):
    jail.fake_npm()
    jail.run("--install", "codex", net="isolated")
    cli = jail.tools("codex") / "lib/node_modules/@openai/codex/bin/cli.js"
    r = jail.run("--shell", "codex", "-c", f"echo x > {cli}")
    assert "Read-only file system" in r.stderr


def test_installed_command_pointing_outside_is_not_followed(jail):
    # An install script could re-point the command at a host secret; following
    # it would bind the secret into the jail.
    bin_dir = jail.tools("codex") / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "codex").symlink_to(jail.home / ".ssh" / "id_canary")
    r = jail.run("--shell", "codex", "-c", f"cat {jail.home}/.ssh/id_canary")
    assert "CANARY" not in r.stdout
    assert "points outside its install" in r.stderr


def test_install_needs_the_network(jail):
    r = jail.run("--install", "codex", net="none")
    assert r.returncode != 0
    assert "network" in r.stderr


@needs_node
def test_codex_starts_with_its_own_sandbox_off(jail):
    # Codex's bundled bubblewrap cannot create namespaces inside the jail.
    jail.fake_npm_tool("@openai/codex", "codex")
    r = jail.run("--shell", "codex", "-c", "cat ~/.codex/config.toml")
    assert 'sandbox_mode = "danger-full-access"' in r.stdout


def test_codex_runs_without_its_background_server(jail):
    # Its server's updater would run downloaded binaries newer than the TUI.
    jail.fake_npm_tool("@openai/codex", "codex")
    for args in [(), ("login", "--device-auth")]:
        r = jail.run("codex", *args)
        assert r.returncode == 0, r.stderr
        assert r.stdout == " ".join(
            ["fake-agent", "-c", "features.daemon_auto_start=false", *args]) + "\n"


def test_opencode_runs_standalone_unless_overridden(jail):
    jail.fake_npm_tool("@opencode/cli", "opencode")

    for args in [
        (),
        ("-c",),
        ("mini",),
        ("auth", "login"),
    ]:
        r = jail.run("opencode", *args)
        assert r.returncode == 0, r.stderr
        assert r.stdout == " ".join(["fake-agent", "--standalone", *args]) + "\n"

    for args in [
        ("--standalone",),
        ("--server", "http://127.0.0.1:4096"),
        ("--server=http://127.0.0.1:4096",),
        ("run", "--server", "http://127.0.0.1:4096", "hi"),
        ("--help",),
        ("--version",),
        ("serve",),
        ("service", "status"),
        ("--log-level", "debug", "serve"),
        ("mcp",),
        ("acp",),
        ("machine",),
    ]:
        r = jail.run("opencode", *args)
        assert r.returncode == 0, r.stderr
        assert r.stdout == " ".join(["fake-agent", *args]) + "\n"

    r = jail.run("--shell", "opencode", "-c", "echo ok")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "ok\n"


def test_crush_runs_its_binary_with_metrics_off(jail):
    # The npm command is a node wrapper; the profile runs the Go binary it fetched.
    pkg = jail.fake_npm_tool("@charmland/crush", "crush")
    (pkg / "bin" / "crush").rename(pkg / "run-crush.js")
    (jail.bin / "crush").unlink()
    (jail.bin / "crush").symlink_to(pkg / "run-crush.js")
    (pkg / "bin" / "crush").write_text("#!/bin/sh\necho fake-crush $CRUSH_DISABLE_METRICS\n")
    (pkg / "bin" / "crush").chmod(0o755)
    r = jail.run("crush")
    assert r.stdout == "fake-crush 1\n", r.stderr


@needs_node
def test_copilot_starts_with_updates_and_its_sandbox_off(jail):
    jail.fake_npm_tool("@github/copilot", "copilot")
    r = jail.run("--shell", "copilot", "-c",
                 "echo $COPILOT_AUTO_UPDATE; cat ~/.copilot/settings.json; ls -d ~/.cache/copilot")
    assert r.stdout.startswith("false\n"), r.stderr
    assert '"autoUpdate": false' in r.stdout and '"enabled": false' in r.stdout
    assert "/.cache/copilot" in r.stdout


def test_agy_runs_from_path_with_its_state_in_the_jail(jail):
    agy = jail.home / ".local/bin/agy"
    agy.parent.mkdir(parents=True)
    agy.write_bytes(b"\x7fELF stand-in")  # a binary: run directly, not with node
    jail.env["PATH"] = f"{agy.parent}:{jail.env['PATH']}"
    r = jail.run("--dry-run", "agy")
    assert r.returncode == 0, r.stderr
    assert f"--ro-bind {agy} {agy}" in r.stdout
    assert f"{jail.home}/.local/share/agent-jail/agy/.gemini {jail.home}/.gemini" in r.stdout


def test_agy_is_not_installed_by_agent_jail(jail):
    r = jail.run("--install", "agy", net="")
    assert r.returncode != 0 and "antigravity.google/cli/install.sh" in r.stderr
    r = jail.run("agy")  # not on PATH, no terminal to offer an install on
    assert r.returncode != 0 and "Google's installer" in r.stderr


def fake_chatgpt_app(jail):
    """A stand-in desktop app on PATH and a Wayland socket to hand it."""
    app = jail.home / "opt/chatgpt/chatgpt"
    app.parent.mkdir(parents=True)
    app.write_text("#!/bin/sh\necho fake-app \"$@\"\n")
    app.chmod(0o755)
    jail.env["PATH"] = f"{app.parent}:{jail.env['PATH']}"
    sock = jail.home.parent / "wayland-9"
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(sock))
    jail.env["WAYLAND_DISPLAY"] = "wayland-9"
    return app, sock, srv


def test_chatgpt_app_gets_wayland_and_its_state_in_the_jail(jail):
    app, sock, srv = fake_chatgpt_app(jail)
    with srv:
        r = jail.run("--dry-run", "chatgpt")
    assert r.returncode == 0, r.stderr
    rt = jail.env["XDG_RUNTIME_DIR"]
    assert f"--ro-bind {sock} {rt}/wayland-0" in r.stdout
    assert f"--ro-bind {app.parent} {app.parent}" in r.stdout  # outside /usr: the whole install
    assert "--setenv WAYLAND_DISPLAY wayland-0" in r.stdout
    assert "--no-sandbox --ozone-platform=wayland" in r.stdout
    assert "--setenv DISPLAY" not in r.stdout  # no X11
    state = f"{jail.home}/.local/share/agent-jail/chatgpt"
    for d in [".config/Codex", ".cache/Codex", ".cache/codex-runtimes", ".codex"]:
        assert f"{state}/{d} {jail.home}/{d}" in r.stdout
    assert ("--dev-bind /dev/dri /dev/dri" in r.stdout) == os.path.exists("/dev/dri")


def test_chatgpt_app_sees_wayland_but_not_your_session(jail):
    app, sock, srv = fake_chatgpt_app(jail)
    jail.env["DISPLAY"] = ":0"
    jail.env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/run/user/1000/bus"
    with srv:
        r = jail.run("--shell", "chatgpt", "-c",
                     "ls $XDG_RUNTIME_DIR; echo \"[$DISPLAY][$DBUS_SESSION_BUS_ADDRESS]\"; "
                     "cat ~/.codex/config.toml; ls ~/.ssh 2>&1")
    listing, _, rest = r.stdout.partition("[][]\n")
    assert "wayland-0" in listing.split() and "bus" not in listing.split(), r.stderr
    assert 'sandbox_mode = "danger-full-access"' in rest
    assert "id_canary" not in r.stdout


def test_ro_executable_symlink_is_bound_and_put_on_path(jail):
    opt = jail.home / ".local/opt/godot/Godot_v4.8"
    opt.parent.mkdir(parents=True)
    opt.write_text("#!/bin/sh\necho fake-godot-4.8\n")
    opt.chmod(0o755)
    link = jail.home / ".local/bin/godot"
    link.parent.mkdir(parents=True)
    link.symlink_to(opt)
    r = jail.sh("which godot && godot", "--ro", "~/.local/bin/godot")
    assert r.returncode == 0, r.stderr
    assert f"{link}\nfake-godot-4.8\n" == r.stdout


def test_gpu_off_leaves_the_app_without_dri(jail):
    app, sock, srv = fake_chatgpt_app(jail)
    with srv:
        r = jail.run("--dry-run", "--gpu", "off", "chatgpt")
    assert r.returncode == 0, r.stderr
    assert "/dev/dri" not in r.stdout and "--disable-gpu" in r.stdout


def test_gpu_and_wayland_are_only_on_by_default_for_desktop_apps(jail):
    app, sock, srv = fake_chatgpt_app(jail)
    (jail.bin / "blender").write_text("#!/bin/sh\n")
    (jail.bin / "blender").chmod(0o755)
    has_dri = os.path.exists("/dev/dri")

    def dry(*args):
        r = jail.run("--dry-run", *args)
        assert r.returncode == 0, r.stderr
        return "/dev/dri" in r.stdout, "wayland-0" in r.stdout

    with srv:
        assert dry("shell") == (False, False)
        assert dry("chatgpt") == dry("--blend", "shell") == (has_dri, True)
        assert dry("--gpu", "off", "--no-wayland", "chatgpt") == (False, False)
        assert dry("--gpu", "off", "--no-wayland", "--blend", "shell") == (False, False)

        user_config(jail, "gpu = on\nwayland\n")
        assert dry("shell") == (has_dri, True)
        assert dry("--gpu", "off", "--no-wayland", "shell") == (False, False)
        user_config(jail, "gpu = off\n")
        assert dry("chatgpt") == dry("--blend", "shell") == (False, True)

        # A project can turn the GPU off, whoever turned it on, but never on.
        user_config(jail, "")
        (jail.work / ".agent-jail").write_text("gpu = off\n")
        assert dry("--blend", "shell") == dry("--gpu", "on", "--blend", "shell") == (False, True)
        (jail.work / ".agent-jail").write_text("gpu = on\n")
        assert dry("shell") == (False, False)


def test_project_file_can_turn_the_gpu_off_but_not_on(jail):
    app, sock, srv = fake_chatgpt_app(jail)
    with srv:
        (jail.work / ".agent-jail").write_text("gpu = off\n")
        r = jail.run("--dry-run", "chatgpt")
        assert "makes the jail stricter: gpu off" in r.stderr and "/dev/dri" not in r.stdout
        r = jail.run("--dry-run", "--gpu", "off", "chatgpt")
        (jail.work / ".agent-jail").write_text("gpu = on\n")
        assert "ignoring 'gpu = on'" in jail.run("--dry-run", "--gpu", "off", "chatgpt").stderr
    r = jail.run("--gpu", "maybe", "chatgpt")
    assert r.returncode != 0 and "--gpu must be on or off" in r.stderr


def test_chatgpt_app_needs_a_wayland_session_and_an_install(jail):
    if not shutil.which("chatgpt", path="/usr/bin:/bin"):  # not on PATH, nothing to offer
        r = jail.run("chatgpt")
        assert r.returncode != 0 and "developers.openai.com/codex/app" in r.stderr
    app, sock, srv = fake_chatgpt_app(jail)
    with srv:
        pass
    sock.unlink()
    r = jail.run("chatgpt")
    assert r.returncode != 0 and "needs a Wayland session" in r.stderr


def fake_wayland_socket(jail):
    """A listening AF_UNIX socket standing in for the compositor's Wayland socket."""
    sock = jail.home.parent / "wayland-9"
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(sock))
    srv.listen()
    jail.env["WAYLAND_DISPLAY"] = "wayland-9"
    return sock, srv


@pytest.mark.parametrize("display", [None, "wayland-missing"])
def test_wayland_falls_back_to_single_numbered_socket(jail, display):
    sock, srv = fake_wayland_socket(jail)
    with srv, socket.socket(socket.AF_UNIX) as other:
        other.bind(str(sock.with_name("wayland-custom")))
        if display is None:
            del jail.env["WAYLAND_DISPLAY"]
        else:
            jail.env["WAYLAND_DISPLAY"] = display
        dry = jail.run("--dry-run", "--wayland", "shell")
        assert dry.returncode == 0, dry.stderr
        assert f"--ro-bind {sock} {sock.with_name('wayland-0')}" in dry.stdout
        disabled = jail.run("--dry-run", "--no-wayland", "shell")
        assert disabled.returncode == 0, disabled.stderr
        assert "WAYLAND_DISPLAY" not in disabled.stdout


def test_wayland_requires_configured_socket_when_multiple_exist(jail):
    sock, srv = fake_wayland_socket(jail)
    with srv, socket.socket(socket.AF_UNIX) as other:
        other.bind(str(sock.with_name("wayland-1")))
        dry = jail.run("--dry-run", "--wayland", "shell")
        assert dry.returncode == 0, dry.stderr
        assert f"--ro-bind {sock} {sock.with_name('wayland-0')}" in dry.stdout
        del jail.env["WAYLAND_DISPLAY"]
        ambiguous = jail.run("--dry-run", "--wayland", "shell")
        assert ambiguous.returncode != 0
        assert "--wayland needs a Wayland session" in ambiguous.stderr


def test_wayland_flag_exposes_only_wayland_socket(jail):
    sock, srv = fake_wayland_socket(jail)
    jail.env["DISPLAY"] = ":0"
    jail.env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/run/user/1000/bus"
    rt = jail.env["XDG_RUNTIME_DIR"]
    with srv:
        dry = jail.run("--dry-run", "--wayland", "shell")
        assert dry.returncode == 0, dry.stderr
        assert f"--ro-bind {sock} {rt}/wayland-0" in dry.stdout
        assert "--setenv WAYLAND_DISPLAY wayland-0" in dry.stdout
        assert "--setenv XDG_SESSION_TYPE wayland" in dry.stdout
        assert "/dev/dri" not in dry.stdout
        assert "--setenv DISPLAY" not in dry.stdout
        assert "--setenv DBUS_SESSION_BUS_ADDRESS" not in dry.stdout

        connect_wl = (
            "import os, socket; "
            "s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); "
            "p = os.path.join(os.environ['XDG_RUNTIME_DIR'], os.environ['WAYLAND_DISPLAY']); "
            "s.connect(p); "
            "print('CONNECTED')"
        )
        r = jail.sh(
            "ls $XDG_RUNTIME_DIR; "
            "echo \"[$WAYLAND_DISPLAY][$XDG_SESSION_TYPE][$DISPLAY][$DBUS_SESSION_BUS_ADDRESS]\"; "
            f"python3 -I -c \"{connect_wl}\"",
            "--wayland",
        )
    assert r.returncode == 0, r.stderr
    listing, _, rest = r.stdout.partition("[wayland-0][wayland][][]\n")
    assert "wayland-0" in listing.split() and "bus" not in listing.split(), r.stdout
    assert "CONNECTED" in rest


def test_wayland_flag_fails_without_socket(jail):
    jail.env["WAYLAND_DISPLAY"] = "wayland-missing"
    r = jail.sh("true", "--wayland")
    assert r.returncode != 0
    assert "--wayland needs a Wayland session" in r.stderr


def test_wayland_config_allowed_for_user_and_ignored_in_project_file(jail):
    sock, srv = fake_wayland_socket(jail)
    rt = jail.env["XDG_RUNTIME_DIR"]
    with srv:
        user_config(jail, "wayland\n")
        r = jail.run("--dry-run", "shell")
        assert r.returncode == 0, r.stderr
        assert f"--ro-bind {sock} {rt}/wayland-0" in r.stdout
        assert "--setenv WAYLAND_DISPLAY wayland-0" in r.stdout

        (jail.home / ".config" / "agent-jail" / "config").unlink()
        (jail.work / ".agent-jail").write_text("wayland\n")
        r = jail.run("--no-wayland", "--dry-run", "shell")
        assert r.returncode == 0, r.stderr
        assert "ignoring 'wayland' in .agent-jail" in r.stderr
        assert "wayland-0" not in r.stdout
        assert "--setenv WAYLAND_DISPLAY" not in r.stdout


@needs_node
@needs_pasta
def test_install_does_not_expose_wayland_or_gpu(jail):
    _, srv = fake_wayland_socket(jail)
    jail.fake_npm()
    with srv:
        user_config(jail, "gpu = on\n")
        r = jail.run("--dry-run", "--wayland", "--gpu", "on", "--install", "codex", net="isolated")
    assert r.returncode == 0, r.stderr
    assert "/dev/dri" not in r.stdout and "/sys/devices" not in r.stdout
    assert "wayland-0" not in r.stdout
    assert "--setenv WAYLAND_DISPLAY" not in r.stdout


@needs_node
def test_codex_says_how_to_log_in_until_it_has(jail):
    jail.fake_npm_tool("@openai/codex", "codex")
    assert "codex login --device-auth" in jail.run("codex").stderr
    assert "--device-auth" not in jail.run("codex", "login", "--device-auth").stderr
    auth = jail.home / ".local/share/agent-jail/codex/.codex/auth.json"
    auth.write_text("{}\n")
    assert "--device-auth" not in jail.run("codex").stderr


def test_crush_and_copilot_project_files_are_watched(jail):
    r = jail.sh("echo 'echo hi' > .crushrc; mkdir -p .github/hooks .crush/logs; "
                "echo '{}' > .github/hooks/x.json; echo log > .crush/logs/crush.log")
    assert ".crushrc" in r.stderr and ".github/hooks/x.json" in r.stderr
    assert "crush.log" not in r.stderr  # logs change every run


def test_antigravity_project_files_are_watched(jail):
    r = jail.sh("mkdir .agents && echo '{}' > .agents/hooks.json")
    assert ".agents/hooks.json" in r.stderr


def test_uninstalled_agent_is_refused_without_a_terminal(jail):
    r = jail.run("codex")
    assert r.returncode != 0
    assert "--install codex" in r.stderr


def pty_run(jail, keys, *args, term="xterm-256color", first_run=False, script=JAIL):
    """Run agent-jail (or script) on a 100-column terminal, typing each of keys
    when the output goes quiet. Returns the exit status and everything it
    printed. Unless first_run, a config file keeps the first-run questions away."""
    if not first_run and not config_file(jail).exists():
        user_config(jail, "")
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))
        os.chdir(jail.work)
        os.execve(str(script), [str(script), *args], {**jail.env, "TERM": term})
    out, keys, deadline = b"", list(keys), time.time() + 30
    while time.time() < deadline:
        if select.select([fd], [], [], 0.5)[0]:
            try:
                data = os.read(fd, 4096)
            except OSError:  # EIO: agent-jail has exited
                break
            if not data:
                break
            out += data
        elif keys:
            os.write(fd, keys.pop(0).encode())
    else:  # still running, perhaps at a question nobody answers: don't wait forever
        os.kill(pid, signal.SIGKILL)
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status), out.decode(errors="replace")


def plain(out: str) -> str:
    """out without colours and cursor movement."""
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", out)


def test_picker_lists_agents_and_runs_the_choice(jail):
    status, out = pty_run(jail, ["s", "echo in-jail-$AGENT_JAIL; exit\r"], "--net", "none")
    assert "Codex" in out and "Claude Code" in out
    assert "in-jail-shell" in out
    assert status == 0


def test_picker_arrow_keys_lead_to_an_install_offer(jail):
    # Down from Claude Code to Codex, Enter, then decline the install.
    status, out = pty_run(jail, ["\x1b[B", "\r", "n\r"], "--net", "none")
    assert "Codex is not installed" in plain(out)
    assert "@openai/codex" in out
    assert status != 0
    assert not jail.tools("codex").exists()


def test_picker_restores_the_terminal_when_left(jail):
    status, out = pty_run(jail, ["q"], "--net", "none")
    assert status == 0
    # Cursor shown and line wrap back on.
    assert out.endswith("\x1b[?25h\x1b[?7h")


def test_picker_takes_numbers_on_a_dumb_terminal(jail):
    status, out = pty_run(jail, ["s\r", "echo in-jail-$AGENT_JAIL; exit\r"], "--net", "none",
                          term="dumb")
    assert "\x1b[" not in out.split("in-jail")[0]  # no cursor movement or colour
    assert "in-jail-shell" in out
    assert status == 0


def test_without_a_terminal_no_profile_prints_usage(jail):
    r = jail.run(net="none")
    assert r.returncode == 2
    assert "Usage:" in r.stderr


# --- config files -----------------------------------------------------------

def config_file(jail) -> Path:
    return jail.home / ".config" / "agent-jail" / "config"


def user_config(jail, text: str) -> None:
    cfg = config_file(jail)
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(text)


@needs_pasta
def test_user_config_sets_defaults_and_the_command_line_wins(jail):
    (jail.work / "token.secret").write_text("canary-custom\n")
    user_config(jail, "# my settings\nnet = none\n\n  hide = *.secret  \n")
    r = jail.run("--dry-run", "shell", net="")
    assert "pasta" not in r.stdout
    assert "token.secret" in r.stdout  # hidden
    r = jail.run("--dry-run", "--net", "isolated", "shell", net="")
    assert "pasta" in r.stdout


@pytest.mark.parametrize("text, error", [
    ("force\n", "unknown setting"),
    ("install = codex\n", "unknown setting"),
    ("net\n", "no value"),
    ("net =\n", "needs a value"),
    ("memory = lots\n", "--memory must be"),
])
def test_user_config_errors_stop_the_run(jail, text, error):
    user_config(jail, text)
    r = jail.sh("echo ran")
    assert r.returncode != 0 and "ran" not in r.stdout
    assert error in r.stderr


@needs_pasta
def test_project_file_can_make_the_jail_stricter(jail):
    (jail.work / "token.secret").write_text("canary-custom\n")
    (jail.work / ".agent-jail").write_text("net = none\ngit = ro\nhide = *.secret\n")
    r = jail.run("--dry-run", "--net", "isolated", "--host-port", "11434", "shell", net="")
    assert "pasta" not in r.stdout
    assert "makes the jail stricter: net none, git ro, hide *.secret, no host ports" in r.stderr
    r = jail.sh("cat token.secret; git -c user.name=t -c user.email=t@example.com "
                "commit -q --allow-empty -m x && echo committed")
    assert "canary" not in r.stdout and "committed" not in r.stdout


@needs_pasta
def test_project_file_cannot_loosen_the_jail(jail, host_tcp_server):
    plant_secrets(jail.work)
    (jail.work / ".agent-jail").write_text(
        f"net = host\ngit = off\nhost-port = {host_tcp_server}\nro = /etc\n"
        "show = .env\nno-hide\nmemory = off\ntasks = off\n")
    r = jail.sh(py(CONNECT, "127.0.0.1", str(host_tcp_server)) + "; cat .env; "
                "echo x > .git/hooks/pre-commit; ls /etc/shadow", net="isolated")
    assert r.stdout.split() == ["REFUSED"], r.stderr
    assert "Read-only file system" in r.stderr and "Permission denied" in r.stderr
    for setting in ["net = host", "git = off", f"host-port = {host_tcp_server}", "ro = /etc",
                    "show = .env", "no-hide", "tasks = off"]:
        assert f"ignoring '{setting}' in .agent-jail" in r.stderr


@needs_systemd
def test_project_file_can_only_lower_limits(jail):
    jail.with_user_session()
    (jail.work / ".agent-jail").write_text("memory = 1G\ntasks = 100000\n")
    r = jail.run("--dry-run", "--memory", "2G", "shell", net="none")
    assert "MemoryMax=1G" in r.stdout and "TasksMax=4096" in r.stdout
    assert "ignoring 'tasks = 100000'" in r.stderr

    (jail.work / ".agent-jail").write_text("memory = off\n")
    r = jail.run("--dry-run", "--memory", "2G", "shell", net="none")
    assert "MemoryMax=2G" in r.stdout and "ignoring 'memory = off'" in r.stderr


def test_bad_or_symlinked_project_file_stops_the_run(jail, tmp_path):
    (jail.work / ".agent-jail").write_text("net = nowhere\n")
    r = jail.sh("echo ran")
    assert "ran" not in r.stdout and ".agent-jail:1: net must be" in r.stderr

    (jail.work / ".agent-jail").unlink()
    (tmp_path / "elsewhere").write_text("net = none\n")
    (jail.work / ".agent-jail").symlink_to(tmp_path / "elsewhere")
    r = jail.sh("echo ran")
    assert "ran" not in r.stdout and "not a symlink" in r.stderr


# --- first-run setup ----------------------------------------------------------

HAS_GPU = os.path.exists("/dev/dri")
SETTINGS = re.compile(r"^(?!#)\S.*$", re.M)


def gpu_answer(key: str) -> list[str]:
    """The answer to the GPU question, which is asked only if there is a GPU."""
    return [key] if HAS_GPU else []


def test_first_run_asks_once_and_saves_the_answers(jail):
    _, srv = fake_wayland_socket(jail)
    keys = ["y\r", *gpu_answer("y\r")]
    with srv:
        status, out = pty_run(jail, keys, "--net", "none", "shell", "-c", "echo in-jail",
                              first_run=True)
        assert status == 0, out
        assert "paste images and copy text? [y/N]" in out
        assert "can read your clipboard" in out
        # The answers count for this run, and for the next one, which asks nothing.
        status, again = pty_run(jail, [], "--net", "none", "shell", "-c", "echo in-jail",
                                first_run=True)
    assert "[y/N]" not in again and "in-jail" in again
    for text in (out, again):
        assert "Clipboard: on" in text
        assert ("GPU: on" in text) == HAS_GPU
    assert SETTINGS.findall(config_file(jail).read_text()) == [
        "wayland", *(["gpu = on"] if HAS_GPU else [])]


def test_first_run_defaults_to_no_and_does_not_ask_again(jail):
    _, srv = fake_wayland_socket(jail)
    with srv:
        # Enter for the first question, Ctrl-D for the second.
        _, out = pty_run(jail, ["\r", *gpu_answer("\x04")], "--net", "none", "shell", "-c",
                         "echo in-jail", first_run=True)
        assert "in-jail" in out
        assert "Clipboard: off (--wayland)" in out
        assert SETTINGS.findall(config_file(jail).read_text()) == []
        _, out = pty_run(jail, [], "--net", "none", "shell", "-c", "echo in-jail",
                         first_run=True)
        assert "[y/N]" not in out and "in-jail" in out


def test_first_run_answers_lose_to_the_command_line(jail):
    _, srv = fake_wayland_socket(jail)
    with srv:
        _, out = pty_run(jail, ["y\r", *gpu_answer("y\r")], "--net", "none", "--no-wayland",
                         "--gpu", "off", "shell", "-c", "true", first_run=True)
    assert "Clipboard: off" in out and "GPU: off" in out


def test_first_run_never_asks_without_a_terminal_or_replaces_a_config(jail, tmp_path):
    _, srv = fake_wayland_socket(jail)
    with srv:
        r = jail.sh("echo in-jail")
        assert "in-jail" in r.stdout and "[y/N]" not in r.stderr
        assert not config_file(jail).exists()
        # Even an empty file, or a link that leads nowhere, is the user's own.
        user_config(jail, "")
        _, out = pty_run(jail, [], "--net", "none", "shell", "-c", "true", first_run=True)
        assert "[y/N]" not in out and config_file(jail).read_text() == ""
        config_file(jail).unlink()
        config_file(jail).symlink_to(tmp_path / "nowhere")
        _, out = pty_run(jail, [], "--net", "none", "shell", "-c", "true", first_run=True)
        assert "[y/N]" not in out and not (tmp_path / "nowhere").exists()


def test_setup_uses_xdg_config_home_and_can_run_again(jail, tmp_path):
    jail.env["XDG_CONFIG_HOME"] = str(tmp_path / "xdg")
    cfg = tmp_path / "xdg/agent-jail/config"
    _, srv = fake_wayland_socket(jail)
    with srv:
        status, _ = pty_run(jail, ["y\r", *gpu_answer("\r")], "--setup", first_run=True)
        assert status == 0 and SETTINGS.findall(cfg.read_text()) == ["wayland"]
        assert not config_file(jail).exists()
        pty_run(jail, ["n\r", *gpu_answer("\r")], "--setup", first_run=True)
        assert SETTINGS.findall(cfg.read_text()) == []


def test_setup_leaves_an_edited_config_alone(jail):
    user_config(jail, "memory = 8G\n")
    status, out = pty_run(jail, [], "--setup")
    assert status == 0 and "won't change them" in out and "[y/N]" not in out
    assert config_file(jail).read_text() == "memory = 8G\n"
    r = jail.run("--setup")
    assert r.returncode != 0 and "needs a terminal" in r.stderr


# --- the status line ----------------------------------------------------------

def status_line(r) -> str:
    lines = [row for row in r.stderr.splitlines() if "Clipboard:" in row]
    assert len(lines) == 1, r.stderr
    assert "Clipboard:" not in r.stdout
    return lines[0].removeprefix("agent-jail: ")


@needs_pasta
def test_status_line_shows_the_defaults(jail):
    assert status_line(jail.sh("true", net="isolated")) == (
        "Clipboard: off (--wayland) · GPU: off (--gpu on) · Internet: public only")
    assert "Internet: public only, plus this computer's port 11434" in status_line(
        jail.sh("true", "--host-port", "11434", net="isolated"))


def test_status_line_shows_the_final_settings(jail):
    on = "GPU: on (--gpu off)" if HAS_GPU else "GPU: none found"
    _, srv = fake_wayland_socket(jail)
    with srv:
        user_config(jail, "wayland\ngpu = on\nnet = none\n")
        line = status_line(jail.run("shell", "-c", "true", net=""))
        assert line == f"Clipboard: on (--no-wayland) · {on} · Internet: off (--net isolated)"
        # The command line wins over the config file.
        line = status_line(jail.sh("true", "--no-wayland", "--gpu", "off"))
        assert line.startswith("Clipboard: off (--wayland) · GPU: off (--gpu on)")
        # No option can undo what the project's file turned off.
        (jail.work / ".agent-jail").write_text("gpu = off\nnet = none\n")
        line = status_line(jail.sh("true", "--gpu", "on"))
        assert "GPU: off (set by .agent-jail) · Internet: off (set by .agent-jail)" in line


@needs_pasta
def test_status_line_shows_allowed_sites(jail):
    opts = ["--allow-host", "example.com", "--allow-host", "*.example.org:8443"]
    line = status_line(jail.sh("true", *opts, net="isolated"))
    assert "Internet: only example.com and *.example.org:8443 (--allow-host)" in line
    (jail.work / ".agent-jail").write_text("allow-host = example.com\n")
    line = status_line(jail.sh("true", *opts, net="isolated"))
    assert "Internet: only example.com (set by .agent-jail)" in line


def test_status_line_shows_what_a_desktop_app_gets(jail):
    _, _, srv = fake_chatgpt_app(jail)
    with srv:
        line = status_line(jail.run("chatgpt"))
        assert line.startswith("Clipboard: on · GPU: " + ("on" if HAS_GPU else "none found"))


def test_status_line_after_the_picker_does_not_repeat_the_network(jail):
    _, out = pty_run(jail, ["s", "exit\r"], "--net", "none")
    assert "Clipboard: off (--wayland)" in out and "Internet:" not in out


def test_dry_run_has_no_status_line(jail):
    assert "Clipboard:" not in jail.run("--dry-run", "shell").stderr


# --- refusals and arguments -------------------------------------------------

@pytest.mark.parametrize("where", ["home", "ssh", "toplevel"])
def test_refuses_dangerous_directories(jail, where):
    cwd = {"home": jail.home, "ssh": jail.home / ".ssh", "toplevel": "/usr"}[where]
    r = jail.run("shell", "-c", "true", cwd=cwd)
    assert r.returncode != 0
    assert "refusing" in r.stderr


def test_rejects_bad_arguments(jail):
    assert jail.run("--host-port", "99999", "shell").returncode != 0
    assert jail.run("--net", "bogus", "shell").returncode != 0
    assert jail.run("no-such-profile").returncode != 0
    for opts in (["--memory", "lots"], ["--memory", "0"], ["--memory", "150%"],
                 ["--tasks", "-1"], ["--tasks", "many"]):
        assert jail.run(*opts, "shell").returncode != 0, opts


@needs_pasta
def test_dry_run_shows_the_sandbox(jail):
    r = jail.run("--dry-run", "shell", net="")
    assert r.returncode == 0
    assert "bwrap" in r.stdout and "--clearenv" in r.stdout
    assert "pasta" in r.stdout and "--no-map-gw" in r.stdout


# --- network ----------------------------------------------------------------

@needs_pasta
def test_isolated_net_blocks_host_loopback(jail, host_tcp_server):
    r = jail.sh(py(CONNECT, "127.0.0.1", str(host_tcp_server)), net="isolated")
    assert r.stdout.strip() == "REFUSED", r.stderr


@needs_pasta
def test_host_port_forwards_only_that_port(jail, host_tcp_server):
    r = jail.sh(py(CONNECT, "127.0.0.1", str(host_tcp_server)),
                "--host-port", str(host_tcp_server), net="isolated")
    assert r.stdout.strip() == "OPEN", r.stderr


@needs_pasta
def test_isolated_net_blocks_host_abstract_sockets(jail, host_abstract_socket):
    r = jail.sh(py(CONNECT_ABSTRACT, host_abstract_socket), net="isolated")
    assert r.stdout.strip() == "BLOCKED", r.stderr


def test_host_net_exposes_abstract_sockets(jail, host_abstract_socket):
    # Documents why --net host is unsafe: this is how X11 becomes reachable.
    r = jail.sh(py(CONNECT_ABSTRACT, host_abstract_socket), net="host")
    assert r.stdout.strip() == "OPEN", r.stderr


@needs_pasta
@pytest.mark.parametrize("addr", ["10.255.255.1", "192.168.255.1", "100.100.100.100"])
def test_isolated_net_rejects_private_ranges(jail, addr):
    r = jail.sh(py(CONNECT, addr, "80"), net="isolated")
    assert r.stdout.strip() == "REFUSED", r.stderr


def test_no_net_has_no_route(jail):
    r = jail.sh(py(CONNECT, "1.1.1.1", "443"), net="none")
    assert r.stdout.strip() != "OPEN"


@needs_pasta
@pytest.mark.skipif(os.environ.get("AGENT_JAIL_OFFLINE") == "1", reason="offline")
def test_isolated_net_reaches_the_internet(jail):
    code = ("import urllib.request; "
            "print(urllib.request.urlopen('https://example.com', timeout=10).status)")
    r = jail.sh(f'python3 -I -c "{code}"', net="isolated")
    assert r.stdout.strip() == "200", r.stderr


@needs_pasta
def test_jail_port_forwards_host_loopback_into_jail(jail):
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    pasta_help = subprocess.run(["pasta", "--help"], capture_output=True, text=True, check=False)
    bind_host = "127.0.0.1" if "--host-lo-to-ns-lo" in pasta_help.stdout else "0.0.0.0"
    srv_code = (
        f"import socket; s = socket.create_server(({bind_host!r}, {port})); "
        "s.settimeout(10); print('READY', flush=True); "
        "c, _ = s.accept(); c.sendall(b'FROM-JAIL\\n'); c.close(); s.close()"
    )
    proc = subprocess.Popen(
        [str(JAIL), "--net", "isolated", "--jail-port", str(port), "shell", "-c",
         f"python3 -I -c {srv_code!r}"],
        cwd=jail.work, env=jail.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        ready = proc.stdout.readline()
        assert ready.strip() == "READY", proc.stderr.read()
        for _ in range(20):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=2) as cli:
                    assert cli.recv(64) == b"FROM-JAIL\n"
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise AssertionError("timed out connecting to forwarded --jail-port")
        out, err = proc.communicate(timeout=10)
        assert proc.returncode == 0, err + out
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def test_jail_port_validation_and_project_file_ignored(jail):
    assert jail.run("--jail-port", "99999", "shell").returncode != 0
    assert jail.run("--jail-port", "9876", "shell", net="none").returncode != 0
    r = jail.run("--allow-host", "example.com", "--jail-port", "9876", "shell", net="isolated")
    assert r.returncode != 0

    (jail.work / ".agent-jail").write_text("jail-port = 9876\n")
    dry = jail.run("--dry-run", "shell", net="isolated")
    assert dry.returncode == 0, dry.stderr
    assert "ignoring 'jail-port = 9876' in .agent-jail" in dry.stderr
    assert "-t none" in dry.stdout


def test_gpu_on_explicit_exposes_gpu_devices_without_chatgpt(jail):
    monitor = Path("/dev/nvidia-caps/nvidia-cap2")
    initstate = Path("/sys/module/nvidia/initstate")
    plain_dry = jail.run("--dry-run", "shell")
    assert plain_dry.returncode == 0, plain_dry.stderr
    assert "/dev/dri" not in plain_dry.stdout
    assert str(monitor) not in plain_dry.stdout
    assert str(initstate) not in plain_dry.stdout

    _, srv = fake_wayland_socket(jail)
    with srv:
        wl_dry = jail.run("--dry-run", "--wayland", "shell")
        assert wl_dry.returncode == 0, wl_dry.stderr
        assert "/dev/dri" not in wl_dry.stdout
        assert str(monitor) not in wl_dry.stdout

    gpu_dry = jail.run("--dry-run", "--gpu", "on", "shell")
    assert gpu_dry.returncode == 0, gpu_dry.stderr
    dri_exists = os.path.exists("/dev/dri")
    assert ("--dev-bind /dev/dri /dev/dri" in gpu_dry.stdout) == dri_exists
    assert (f"--dev-bind {monitor} {monitor}" in gpu_dry.stdout) == (
        dri_exists and monitor.is_char_device()
    )
    assert (f"--ro-bind {initstate} {initstate}" in gpu_dry.stdout) == (
        dri_exists and initstate.is_file()
    )

    (jail.work / ".agent-jail").write_text("gpu = off\n")
    off_dry = jail.run("--dry-run", "--gpu", "on", "shell")
    assert off_dry.returncode == 0, off_dry.stderr
    assert "makes the jail stricter: gpu off" in off_dry.stderr
    assert "/dev/dri" not in off_dry.stdout
    assert str(monitor) not in off_dry.stdout
    assert str(initstate) not in off_dry.stdout


def test_bin_exposes_executable_on_path_and_is_ignored_in_project_file(jail):
    real_tool = jail.home / "opt" / "mytool" / "real-tool"
    real_tool.parent.mkdir(parents=True)
    real_tool.write_text("#!/bin/sh\necho BIN_OK\n")
    real_tool.chmod(0o755)
    link = jail.home / "bin_links" / "mytool"
    link.parent.mkdir(parents=True)
    link.symlink_to(real_tool)

    r = jail.sh("command -v mytool; mytool; echo x > " + str(real_tool), "--bin", str(link))
    assert r.returncode != 0
    assert "/run/agent-jail/bin/mytool" in r.stdout
    assert "BIN_OK" in r.stdout
    assert "Read-only file system" in r.stderr

    (jail.work / ".agent-jail").write_text(f"bin = {link}\n")
    r = jail.sh("command -v mytool || echo MISSING")
    assert f"ignoring 'bin = {link}' in .agent-jail" in r.stderr
    assert "MISSING" in r.stdout

    non_exec = jail.home / "plain.txt"
    non_exec.write_text("hi\n")
    assert jail.run("--bin", str(non_exec), "shell").returncode != 0
    assert jail.run("--bin", str(jail.home / "missing"), "shell").returncode != 0


def test_blend_runs_blender_inside_jail_and_is_ignored_in_project_file(jail):
    _, srv = fake_wayland_socket(jail)
    fake_blender = jail.bin / "blender"
    fake_blender.write_text(
        "#!/usr/bin/env python3\n"
        "import os, socket\n"
        "assert not os.path.exists(os.path.expanduser('~/.ssh'))\n"
        "s = socket.create_server(('127.0.0.1', 9876))\n"
        "s.settimeout(5)\n"
        "c, _ = s.accept()\n"
        "c.sendall(b'BLENDER-IN-JAIL\\n')\n"
        "c.close()\n"
        "s.close()\n"
    )
    fake_blender.chmod(0o755)
    with srv:
        dry = jail.run("--dry-run", "--blend", "shell")
        assert dry.returncode == 0, dry.stderr
        assert "wayland-0" in dry.stdout and "agent-jail-blend" in dry.stdout
        assert ("--dev-bind /dev/dri /dev/dri" in dry.stdout) == os.path.exists("/dev/dri")

        off_dry = jail.run("--dry-run", "--blend", "--gpu", "off", "shell")
        assert "/dev/dri" not in off_dry.stdout

        client_code = (
            "import socket, time\n"
            "for _ in range(30):\n"
            "    try:\n"
            "        with socket.create_connection((\"127.0.0.1\", 9876), timeout=2) as c:\n"
            "            print(c.recv(64).decode().strip())\n"
            "            break\n"
            "    except OSError:\n"
            "        time.sleep(0.1)\n"
        )
        r = jail.sh(f"python3 -I -c '{client_code}'", "--blend")
        assert r.returncode == 0, r.stderr
        assert "BLENDER-IN-JAIL" in r.stdout

        (jail.work / ".agent-jail").write_text("blend\n")
        ignored = jail.run("--dry-run", "shell")
        assert "ignoring 'blend' in .agent-jail" in ignored.stderr
        assert "agent-jail-blend" not in ignored.stdout


def test_github_auth_from_user_config(jail):
    if not os.access("/usr/bin/gh", os.X_OK):
        pytest.skip("GitHub authentication needs /usr/bin/gh")
    config = jail.home / ".config/agent-jail/config"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text("github-auth\n")
    jail.env["GH_TOKEN"] = "github-auth-config-canary"
    r = jail.run("--no-wayland", "shell", "-c",
                 'test "$GH_TOKEN" = github-auth-config-canary && test -n "$GIT_CONFIG_COUNT"')
    assert r.returncode == 0, r.stderr


def test_ssh_session_vars_pass_through(jail):
    jail.env["SSH_TTY"] = "/dev/pts/9"
    jail.env["SSH_CONNECTION"] = "10.0.0.2 5000 10.0.0.1 22"
    r = jail.sh('printf "%s|%s" "$SSH_TTY" "$SSH_CONNECTION"')
    assert r.stdout == "/dev/pts/9|10.0.0.2 5000 10.0.0.1 22", r.stderr


def test_share_tmp_exposes_host_tmp(jail):
    marker = Path("/tmp") / f"agent-jail-share-tmp-{os.getpid()}"
    marker.write_text("from-host\n")
    try:
        isolated = jail.sh(f"cat {marker}")
        assert isolated.returncode != 0

        shared = jail.sh(f"cat {marker}", "--share-tmp")
        assert shared.returncode == 0, shared.stderr
        assert shared.stdout.strip() == "from-host"
    finally:
        marker.unlink(missing_ok=True)


def test_agent_context_is_on_by_default_and_can_be_disabled(jail):
    on = jail.sh("printf %s \"$AGENT_JAIL_CONTEXT\"")
    assert on.returncode == 0, on.stderr
    assert "agent-jail" in on.stdout and "Nested sandboxes" in on.stdout
    assert "Wayland socket is mounted" not in on.stdout

    _, srv = fake_wayland_socket(jail)
    with srv:
        wl = jail.sh("printf %s \"$AGENT_JAIL_CONTEXT\"", "--wayland")
    assert "Wayland socket is mounted in $XDG_RUNTIME_DIR" in wl.stdout, wl.stderr

    off = jail.sh("printf %s \"${AGENT_JAIL_CONTEXT:-unset}\"", "--no-agent-context")
    assert off.returncode == 0, off.stderr
    assert off.stdout == "unset"
