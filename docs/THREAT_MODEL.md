# Threat model

What agent-jail protects, what it doesn't, and how.

**In short:** the agent is kept away from your personal files, home network and
desktop. It can still change your project, and send what it reads there to the
internet.

- [Who we defend against](#who-we-defend-against)
- [What is protected](#what-is-protected)
- [What is not protected](#what-is-not-protected)
- [How this is tested](#how-this-is-tested)

## Who we defend against

The agent itself. We assume it can run any command as your user and is actively
trying to get out. That could happen because:

- it read something malicious (a README, issue or web page) and followed it
- it made a mistake
- its package was compromised

## What is protected

### Your files

| What | How |
|---|---|
| Files outside the project: SSH keys, browser profiles, other projects | Not in the jail. It has an empty home folder, a read-only `/usr` and a few files from `/etc` |
| Secret files in the project: `.env`, private keys, `.netrc` | Found by name and covered with `/dev/null`. They can't be opened, replaced, renamed, deleted or hard-linked. A symlink with a secret's name hides the file it points to |
| API keys in your shell | The jail starts with a cleared environment. `--github-auth` is the exception: it gives `GH_TOKEN` to everything in the jail |
| Your normal agent settings | Each agent has private settings in the jail. If the jail uses your real config file, it is read-only |
| Your files while an agent installs | `npm install` runs in its own jail and can write only the new package. The agent can't change the installed package |

### Your next git command

Git can run hooks and commands from its config, so an agent could leave a trap
there.

- **Read-only:** `.git/hooks`, `.git/config`, `config.worktree`, `.git` pointer
  files and existing `commondir` files, including those of submodules and
  worktrees.
- **Can't be swapped:** each `.git` folder, and the folders above it, can't be
  moved aside and replaced.
- **Reported after the run:** new or replaced `.git` entries and new `commondir`
  files.
- **Refused:** the jail won't start if hooks or config are symlinks.

### Your network

| What | How |
|---|---|
| Apps on your computer: Ollama, databases, web UIs | The jail has its own network. Only ports you pass with `--host-port` get through |
| Your router, home network, Tailscale and cloud metadata | A firewall in the jail rejects private, link-local and multicast addresses, for IPv4 and IPv6. The one exception is the DNS forwarder |
| Sites you didn't list, with `--allow-host` | No direct network at all. A proxy on the host allows only the names and ports you listed, refuses IP addresses and names that lead to private ones, and connects to the exact address it checked |
| Connections into the jail | Automatic port forwarding is off. Only `--jail-port` opens one, on `127.0.0.1` |

### Your desktop and system

| What | How |
|---|---|
| Screen, clipboard, audio and D-Bus | Not in the jail. `--wayland`, `--blend` and `chatgpt` add the Wayland socket only. X11 can't be reached from the jail's separate network |
| Graphics driver | `/dev/dri`, NVIDIA devices and `/sys/devices` are there only with `--gpu on`, `--blend` or `chatgpt`, and never during an install |
| Other programs | The jail can't see them, has no special privileges and can't make nested user namespaces |
| Your terminal input | A [seccomp filter](SECCOMP.md) blocks typing into your terminal (`TIOCSTI`, `TIOCLINUX`). Without the filter, the agent runs in a separate session if the kernel still allows it |
| Your login keyring | The filter blocks `keyctl`, `add_key` and `request_key` |
| Fork bombs | At most 4096 processes and threads, if you have a systemd user session |

### The jail's own settings

A project's `.agent-jail` file can only make the jail stricter. Anything that
would loosen it is ignored with a warning. If the file is a symlink or can't be
read, the jail won't start.

Your own config file isn't in the jail, so the agent can't change it. The first-run
questions can turn on the clipboard and the GPU in it, but only if you answer yes.
The line at the start of each run shows what is on.

## What is not protected

Read this before you trust the jail with anything important.

### 1. Sending data out

The agent can send anything it can read to any public server: your project files
and its own API keys. Its model provider sees them by design. DNS lookups can
carry data out too.

`--allow-host` limits this to HTTPS to the names you list, with no DNS. But a
broad name such as `github.com` or `*.amazonaws.com` still allows a lot, and some
CDNs can pass a request on to another of their customers. See
[ALLOW_HOST.md](ALLOW_HOST.md).

### 2. Secrets we can't recognise

Files are hidden by name only. The agent can still read:

- a secret in a file with an ordinary name, such as `config.yaml`
- a secret committed to git (`git show HEAD:.env`)
- anything in a `.git`, `node_modules`, `venv`, `.venv` or `target` folder
- secret files created during the run
- a hidden file that a program on your computer replaces during the run. Many
  editors, and `sed -i`, save this way

### 3. The code it writes

Build files, `package.json` scripts, tests and editor tasks have full access when
*you* run them outside the jail. Review the diff first.

agent-jail **reports** changes to settings that can run commands, but doesn't
block them. It watches:

- **Agents:** `.claude/`, `.codex/`, `.gemini/`, `.agents/`, `.qwen/`,
  `.opencode/`, `.continue/`, `.crush/commands/`, `.crush/skills/`, `.claude-plugin/`, `.mcp.json`, `opencode.json`,
  `crush.json`, `crushrc`
- **Editors and other tools:** `.vscode/`, `.cursor/`, `.github/`, `.envrc`

Two git cases to know about:

- An editor that runs git *while the agent is running* could run a new
  repository's hooks before you see the warning.
- If the agent leaves a rebase unfinished, continuing it can run commands.

### 4. Your other projects, through the agent's settings

An agent uses the same jail settings folder in every project. A bad plugin or
instruction saved in one project loads in the next. For projects you don't trust,
set `AGENT_JAIL_HOME` to a separate folder.

### 5. Your terminal

The agent's output goes to your terminal, including special escape codes. Some
terminals let those write to your clipboard (OSC 52).

### 6. Kernel and bubblewrap bugs

The jail shares your Linux kernel, so a serious kernel bug can break it. The
seccomp filter blocks some common routes, not all. There is no filter with
`--seccomp off`, or on processors other than x86_64 and aarch64.

### 7. Using up your computer

- **Memory** has no limit unless you set `--memory`. Files in the jail's `/tmp`
  and home folder count towards it.
- **CPU and disk space** are never limited.
- **Memory and process limits** need a systemd user session. `agent-jail --check`
  tells you if you have one.

### 8. Your own public addresses

Only private addresses are blocked. A device with a public IPv6 address, or a
service on your computer's public address, can still be reached.

### 9. Options that remove protection

These loosen the jail on purpose: `--net host`, `--git off`, `--ro`, `--bin`,
`--force`, `--no-hide`, `--show`, `--seccomp off`, `--wayland`, `--gpu on`,
`--blend`, `--host-port`, `--jail-port`, `--share-tmp` and `--github-auth`.

### 10. The agents' own sandboxes

Codex, Copilot CLI and the ChatGPT app have sandboxes that can't run inside the
jail, so they are turned off. The jail replaces them. But if an agent's own
sandbox would have blocked something *inside* the project, that is now allowed.

### 11. Wayland and the GPU

**With Wayland,** the agent can use anything your desktop offers its apps. That
includes reading and changing your clipboard. On some desktops it also includes
screen capture or fake key presses. On desktops with data-control, it can read
the clipboard the whole time the jail runs.

**With the GPU,** the agent can reach the graphics driver, which is part of the
kernel, and see details of your hardware.

**`chatgpt` and `--blend` have both by default.** Use `--gpu off` for slower
software drawing. In the ChatGPT app, Chromium's own sandbox is off, so the jail
is all that stands between a bad web page and the rest of your system.

## How this is tested

The [tests](../tests/) start real jails and try to escape from them, using a
temporary home folder with fake secrets. They run on every push to `main` and on
every pull request.
