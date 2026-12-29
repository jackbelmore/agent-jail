# Changelog

## 0.3.0 (2026-12-29)

### Changed

- **GPU and Wayland are off by default,** except for `chatgpt` and `--blend`. Turn
  them on with `--gpu on` and `--wayland`, or `gpu = on` and `wayland` in your config
  file. Installs never get either.
- **`--update` downloads only new versions.** `--install NAME` always downloads.
- **The docs are shorter and simpler,** with a new page for when
  [something isn't working](docs/TROUBLESHOOTING.md).
- **`--check` and `./install.sh` offer to install missing packages.** They show the
  command and ask first. On Ubuntu 24.04 they also explain the AppArmor block and offer
  to lift it.

### Added

**Getting started**
- The first run asks if you want the clipboard and the GPU, and saves your answers.
  `--setup` asks again.
- A line at the start of each run shows what is on, what is off, and the option that
  changes it.
- Tab completion knows every option.

**Agents**
- ChatGPT desktop app (`chatgpt`), Antigravity CLI (`agy`), Crush (`crush`) and
  GitHub Copilot CLI (`copilot`).
- `agent-jail codex` tells you how to log in until you have.

**Protection**
- Secret files in the project, such as `.env` and private keys, are hidden. Change
  this with `--hide`, `--show` and `--no-hide`.
- `--allow-host NAME` limits the network to the sites you list
  ([design](docs/ALLOW_HOST.md)).
- A system call filter, on by default ([design](docs/SECCOMP.md)). Turn it off with
  `--seccomp off`.
- A limit of 4096 processes, and an optional memory limit. Change them with `--tasks`
  and `--memory`.

**Options**
- Config files: your own `~/.config/agent-jail/config`, and a project's
  `.agent-jail`, which can only make the jail stricter.
- `--wayland` for the clipboard, and `--gpu on` for the GPU.
- `--blend` starts Blender inside the jail.
- `--bin PATH` adds a program, and `--jail-port PORT` opens a port into the jail.
- `AGENT_JAIL_CONTEXT` tells the agent what works in the jail. Turn it off with
  `--no-agent-context`.

### Removed

- Gemini CLI (`gemini`), which Google is retiring. Use `agent-jail agy`. An old
  install stays in `~/.local/share/agent-jail/tools/gemini` until you delete it.

### Fixed

- An agent could get its git hooks to run outside the jail by replacing `.git` or
  writing `.git/commondir`.
- Git hooks and config were writable if the project folder was named `venv`,
  `target` or `node_modules`.
- A jail close to its memory limit could freeze.
- `--check` didn't recognise your distribution, so it couldn't show the full command that
  installs missing packages.
- Codex could stop with "Background server has incompatible feature settings".

## 0.2.0 (2026-10-22)

### Added

- Run `agent-jail` with no profile to pick an agent from a list (arrow keys or
  numbers), with whether each is installed and what the jail will allow.
- Agents that aren't installed are installed for you: `--install NAME` (or the
  picker) puts the npm package in `~/.local/share/agent-jail/tools/NAME/`, with
  npm and the package's install scripts running inside a jail that can write only
  the new copy. `--list` prints the list.
- Profiles for Claude Code (`claude`), Codex (`codex`) and Gemini CLI (`gemini`).
  Codex's own sandbox starts turned off, because it needs the user namespaces the
  jail disables.
- `./install.sh` installs the command in `~/.local/bin` with tab completion for
  bash and fish, says how to put it on `PATH` for your shell, and checks the
  setup; `./install.sh --uninstall` removes it.
- `agent-jail --check` reports missing requirements with the command that
  installs them for your distribution, and starts a test jail.
- After the run, a warning when the agent created or changed project files that
  agents, editors or direnv run commands from (`.claude/`, `.codex/`, `.mcp.json`,
  `.vscode/`, `.envrc`, ...).

### Changed

- Profiles use an agent installed by `agent-jail` before one on `PATH`, and run
  native binaries directly and scripts with `node`.
- Gemini CLI and Qwen Code start with auto-update off: their packages are
  read-only inside the jail, so update with `--install` instead.

## 0.1.0 (2026-10-10)

First release: one bubblewrap launcher for OpenCode, Qwen Code and Continue, with
private agent state, read-only git hooks and config, and a pasta + nftables
network that reaches the public internet only, plus escape tests and CI.
