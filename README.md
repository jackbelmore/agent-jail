<p align="center">
  <img src="docs/img/hero.svg" alt="agent-jail: an AI coding agent works inside a glowing box with your project folder, while your SSH keys, passwords, home network and other projects stay locked outside">
</p>

<p align="center">
  <a href="https://github.com/jackbelmore/agent-jail/actions/workflows/ci.yml"><img src="https://github.com/jackbelmore/agent-jail/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/platform-Linux-2dd4bf" alt="Platform: Linux">
  <img src="https://img.shields.io/badge/agents-9-38bdf8" alt="9 agents">
  <img src="https://img.shields.io/badge/licence-MIT-a78bfa" alt="Licence: MIT">
</p>

**agent-jail runs AI coding agents in a locked box on Linux.** The agent can work on the project folder you start it in. It can't see your SSH keys, passwords, other projects or home network, even if a malicious web page tricks it or you run it in "yolo" mode.

## What it protects

| | Inside the jail |
|---|---|
| 🔑 **Your personal files** | SSH keys, saved passwords, browser profiles and other projects aren't there at all |
| 🙈 **Secrets in the project** | `.env` files and private keys can't be opened |
| 🏠 **Your network** | The public internet works. Your router, other devices and apps on your computer don't |
| 🪤 **Git hooks and config** | Read-only, so the agent can't leave code that runs the next time you use git |
| 🖥️ **Your desktop** | No access to your screen, clipboard or GPU unless you allow it |

> [!IMPORTANT]
> It can't stop everything. Read [what it doesn't stop](#what-it-doesnt-stop) first.

## Quick start

**1. Install it**

```sh
curl -fL https://github.com/jackbelmore/agent-jail/releases/latest/download/agent-jail.tar.gz | tar xz
cd agent-jail && ./install.sh
```

The installer checks your setup. If a package is missing, it shows the command that installs it and asks before running it.

**2. Run it in a project**

```sh
cd ~/Projects/my-app
agent-jail
```

The first time, it asks if you want the clipboard and the GPU. Press Enter for no, the safer answer. You can change this later with `agent-jail --setup`.

Then pick an agent from the list. If it's an npm agent you don't have yet, agent-jail offers to install it, inside a jail of its own.

<p align="center">
  <img src="docs/picker.svg" alt="The agent-jail picker: nine coding agents, whether each is installed, and an offer to install Codex inside the jail">
</p>

Each run starts with a line that shows what is on, what is off, and the option that changes it:

```console
agent-jail: Clipboard: off (--wayland) · GPU: off (--gpu on) · Internet: public only
```

**Stuck?** See [Something isn't working](docs/TROUBLESHOOTING.md).

## Supported agents

| Agent | Start it | First login |
|---|---|---|
| Claude Code | `agent-jail claude` | Type `/login`, open the link, paste the code back |
| Codex | `agent-jail codex` | Run `agent-jail codex login --device-auth` |
| Antigravity CLI | `agent-jail agy` | Choose "Google OAuth", open the link, paste the code back |
| Qwen Code | `agent-jail qwen` | Inside the app |
| OpenCode | `agent-jail opencode` | Run `agent-jail opencode auth login` |
| Continue | `agent-jail continue` | Uses your `~/.continue/config.yaml` |
| Crush | `agent-jail crush` | Run `agent-jail crush login` |
| GitHub Copilot CLI | `agent-jail copilot` | Run `agent-jail copilot login --device-code` |
| ChatGPT desktop app | `agent-jail chatgpt` | In its own window |

You log in once, inside the jail. That login is separate from your normal one.

Antigravity and ChatGPT have to be installed first, from Google and OpenAI. See the [notes for each agent](docs/GUIDE.md#supported-agents).

## Common options

| I want to... | Command |
|---|---|
| Allow only certain sites | `agent-jail --allow-host api.anthropic.com claude` |
| Let it use Ollama on my computer | `agent-jail --host-port 11434 opencode` |
| Paste images and copy text | `agent-jail --wayland codex` |
| Use the GPU | `agent-jail --gpu on codex` |
| Look around inside the jail | `agent-jail shell` |
| Run something with no internet | `agent-jail --net none shell` |
| Check my setup | `agent-jail --check` |
| Change my clipboard and GPU answers | `agent-jail --setup` |
| Update my agents | `agent-jail --update` |

To make an option permanent, put it in `~/.config/agent-jail/config`:

```ini
wayland
gpu = on
```

See [all options](docs/GUIDE.md#all-options) and [config files](docs/GUIDE.md#config-files).

## What it doesn't stop

- **Bad code in your project.** Code the agent writes has full access to your computer when *you* run it outside the jail. Check `git diff` first.
- **Sending your project somewhere.** The agent can upload anything it can read. Limit this with `--allow-host` or `--net none`.
- **Damage inside the project.** It can change or delete your files there. Commit your work before you start.
- **Linux kernel bugs.** This is a sandbox, not a virtual machine.

The [threat model](docs/THREAT_MODEL.md) has the full list.

## How it compares

| | Agent's own settings | Docker | Virtual machine | **agent-jail** |
|---|:-:|:-:|:-:|:-:|
| Keeps your keys and other projects out | ⚠️ varies | ✅ with careful mounts | ✅ | ✅ |
| Blocks your home network and local apps | ⚠️ on/off only | ❌ | ⚠️ depends on setup | ✅ |
| Protects git hooks and config | ⚠️ varies | ❌ | ❌ if the folder is shared | ✅ |
| Holds up if the agent is tricked | ⚠️ partly | ✅ | ✅ | ✅ |
| Protects against kernel bugs | ❌ | ❌ | ✅ | ❌ |
| Setup | Per agent | Image and mounts | Full guest OS | One command |

See [alternatives](docs/ALTERNATIVES.md) for Docker Sandboxes, Anthropic's `sandbox-runtime` and `ai-jail`.

## Update or remove

To update agent-jail, run the two install commands again.

To remove it, run this in the `agent-jail` folder you downloaded:

```sh
./install.sh --uninstall
```

This keeps your agents and logins in `~/.local/share/agent-jail`, and your settings in `~/.config/agent-jail`. Delete those folders to remove them too.

## Learn more

- [Something isn't working](docs/TROUBLESHOOTING.md): common problems and fixes
- [Guide](docs/GUIDE.md): every option, notes for each agent, and how it works
- [Threat model](docs/THREAT_MODEL.md): what is and isn't protected
- [Alternatives](docs/ALTERNATIVES.md): how other tools compare
- For the curious: [the seccomp filter](docs/SECCOMP.md) and [`--allow-host`](docs/ALLOW_HOST.md)
- [Report a security problem](SECURITY.md)

## Licence

MIT
