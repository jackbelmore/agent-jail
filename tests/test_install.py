"""Installing agent-jail itself: install.sh, --check and shell completion."""

import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import JAIL, needs_node, needs_pasta
from test_jail import pty_run

ROOT = JAIL.parent.parent
COMPLETIONS = ROOT / "completions"


def usage() -> str:
    return subprocess.run([str(JAIL), "--help"], capture_output=True, text=True,
                          check=True).stdout


def profiles() -> list[str]:
    return re.search(r"^Profiles: (.*)$", usage(), re.M).group(1).split()


def options() -> dict[str, bool]:
    """Every long option in --help, and whether it needs a value."""
    found = re.findall(r"^  (?:-h, )?(--[a-z-]+)( [A-Z])?", usage(), re.M)
    return {name: bool(value) for name, value in found}


def install(jail, *args: str):
    return subprocess.run([str(ROOT / "install.sh"), *args], env=jail.env,
                          capture_output=True, text=True, timeout=60, check=False)


@needs_pasta
def test_check_starts_a_test_jail(jail):
    r = jail.run("--check", net="")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "a test jail starts (--net isolated)" in r.stdout
    assert "isn't on your PATH" in r.stdout


@needs_pasta
def test_check_ignores_user_config(jail):
    config = jail.home / ".config/agent-jail/config"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text("ro = /no/such/path\n")
    r = jail.run("--check", net="")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "a test jail starts (--net isolated)" in r.stdout


@needs_pasta
def test_install_script_installs_and_uninstalls(jail):
    jail.env["SHELL"] = "/usr/bin/fish"
    r = install(jail)
    assert r.returncode == 0, r.stdout + r.stderr
    command = jail.home / ".local/bin/agent-jail"
    assert command.read_bytes() == JAIL.read_bytes()
    assert command.stat().st_mode & 0o111
    assert (jail.home / ".local/share/bash-completion/completions/agent-jail").exists()
    # ~/.local/bin isn't on the test PATH: say how to add it, in the user's shell.
    assert "fish_add_path ~/.local/bin" in r.stdout
    assert "The jail works" in r.stdout

    jail.env["PATH"] = f"{command.parent}:{jail.env['PATH']}"
    assert "Ready." in install(jail).stdout

    r = install(jail, "--uninstall")
    assert r.returncode == 0
    assert not command.exists()
    assert "still in ~/.local/share/agent-jail" in r.stdout


@pytest.mark.parametrize("name", ["agent-jail.bash", "agent-jail.fish"])
def test_completions_know_every_profile(name):
    words = set(re.findall(r"[\w-]+", (COMPLETIONS / name).read_text()))
    assert set(profiles()) <= words


def bash_complete(line: str) -> list[str]:
    words = line.split(" ")
    script = (f"source {COMPLETIONS / 'agent-jail.bash'};"
              f" COMP_WORDS=({' '.join(map(repr, words))}); COMP_CWORD={len(words) - 1};"
              " _agent_jail; printf '%s\\n' \"${COMPREPLY[@]}\"")
    out = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True)
    return out.stdout.split()


def test_bash_completion():
    assert bash_complete("agent-jail co") == ["codex", "continue", "copilot"]
    assert bash_complete("agent-jail --net ") == ["isolated", "none", "host"]
    assert bash_complete("agent-jail --install q") == ["qwen"]
    # After the profile, words are the agent's.
    assert bash_complete("agent-jail codex --n") == []


def fish_complete(line: str) -> list[str]:
    script = f"source {COMPLETIONS / 'agent-jail.fish'}; complete -C '{line}'"
    out = subprocess.run(["fish", "--no-config", "-c", script], capture_output=True,
                         text=True, check=True)
    return [row.split("\t")[0] for row in out.stdout.splitlines()]


needs_fish = pytest.mark.skipif(not shutil.which("fish"), reason="needs fish")


@needs_fish
def test_fish_completion():
    assert fish_complete("agent-jail co") == ["codex", "continue", "copilot"]
    assert fish_complete("agent-jail --ch") == ["--check"]
    assert fish_complete("agent-jail codex --ne") == []


def test_bash_completion_matches_help():
    known = options()
    assert "--update" in known and known["--net"] and not known["--check"]
    assert sorted(bash_complete("agent-jail --")) == sorted(known)
    # An option's value isn't mistaken for the profile.
    for name in (n for n, value in known.items() if value):
        assert bash_complete(f"agent-jail {name} x cod") == ["codex"], name


@needs_fish
def test_fish_completion_matches_help():
    assert sorted(fish_complete("agent-jail --")) == sorted(options())


def test_guide_lists_every_option():
    guide = (ROOT / "docs/GUIDE.md").read_text()
    assert [name for name in options() if f"`{name}" not in guide] == []


def test_changelog_has_this_version():
    version = subprocess.run([str(JAIL), "--version"], capture_output=True, text=True,
                             check=True).stdout.split()[1]
    released = re.findall(r"^## (\d\S*) \(\d{4}-\d\d-\d\d\)$",
                          (ROOT / "CHANGELOG.md").read_text(), re.M)
    assert released[0] == version


# --- offering to fix the setup ------------------------------------------------

def stand_in_npm(jail) -> None:
    """Something for --check to find: a missing npm would be offered as well."""
    (jail.bin / "npm").write_text("#!/bin/sh\necho 10.0.0\n")
    (jail.bin / "npm").chmod(0o755)


def without_bwrap(jail) -> Path:
    """Leave bwrap off PATH, with a stand-in sudo that logs its command and
    "installs" bwrap. Returns the log."""
    stand_in_npm(jail)
    tools = jail.home.parent / "tools"
    tools.mkdir()
    for exe in Path("/usr/bin").iterdir():
        if exe.name not in ("bwrap", "sudo", "npm"):
            (tools / exe.name).symlink_to(exe)
    log = jail.home / "sudo.log"
    sudo = tools / "sudo"
    sudo.write_text(f"#!/bin/sh\necho \"$@\" >> {shlex.quote(str(log))}\n"
                    f"/usr/bin/ln -s /usr/bin/bwrap {shlex.quote(str(tools))}/bwrap\n")
    sudo.chmod(0o755)
    jail.env["PATH"] = f"{jail.bin}:{tools}"
    return log


def has_package_manager() -> bool:
    text = Path("/etc/os-release").read_text()
    return re.search(r"\b(fedora|rhel|debian|ubuntu|arch)\b", text) is not None


needs_known_distro = pytest.mark.skipif(not has_package_manager(), reason="unknown distribution")


@needs_known_distro
@needs_node
@needs_pasta
def test_install_offers_missing_packages_and_checks_again(jail):
    log = without_bwrap(jail)
    status, out = pty_run(jail, ["y\r"], script=ROOT / "install.sh")
    assert "bubblewrap (bwrap) is missing" in out
    assert re.search(r"sudo (dnf install|apt install|pacman -S) .*bubblewrap", out)
    assert "bubblewrap" in log.read_text()
    assert "a test jail starts" in out and status == 0


@needs_known_distro
def test_install_changes_nothing_unless_told_to(jail):
    log = without_bwrap(jail)
    status, out = pty_run(jail, ["\r"], script=ROOT / "install.sh")
    assert "Run this command now? [y/N]" in out
    assert status != 0 and not log.exists()
    # Without a terminal it only prints the command.
    r = install(jail)
    assert "bubblewrap" in r.stdout and "[y/N]" not in r.stdout + r.stderr
    assert r.returncode != 0 and not log.exists()


@needs_node
def test_check_explains_the_ubuntu_block_and_asks_before_lifting_it(jail, tmp_path):
    # Stand-ins: a kernel setting file, a bwrap that obeys it, and a sudo that
    # logs its command and changes it.
    stand_in_npm(jail)
    setting, log = tmp_path / "restrict", tmp_path / "sudo.log"
    setting.write_text("1\n")
    script = tmp_path / "agent-jail"
    path = "/proc/sys/kernel/apparmor_restrict_unprivileged_userns"
    assert path in JAIL.read_text()
    script.write_text(JAIL.read_text().replace(path, str(setting)))
    for name, body in {
        "bwrap": f'grep -q 0 {setting} || [ "$1" = --version ] || exit 1; exec /usr/bin/bwrap "$@"',
        "sudo": f'echo "$@" >> {log}; echo 0 > {setting}',
    }.items():
        (jail.bin / name).write_text(f"#!/bin/sh\n{body}\n")
        (jail.bin / name).chmod(0o755)
    script.chmod(0o755)

    status, out = pty_run(jail, ["n\r"], "--check", script=script)
    assert "AppArmor" in out and "until you restart" in out
    assert status != 0 and not log.exists() and setting.read_text() == "1\n"

    status, out = pty_run(jail, ["y\r"], "--check", script=script)
    assert log.read_text() == "sysctl kernel.apparmor_restrict_unprivileged_userns=0\n"
    assert "a test jail starts" in out


def test_install_script_has_usage():
    r = subprocess.run([str(ROOT / "install.sh"), "--help"], capture_output=True, text=True,
                       check=False)
    assert r.returncode == 0
    assert "--uninstall" in r.stdout
    assert Path(ROOT / "install.sh").stat().st_mode & 0o111
