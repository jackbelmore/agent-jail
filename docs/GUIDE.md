# agent-jail guide

New here? Start with the [README](../README.md). This page has the details.

Stuck? See [Something isn't working](TROUBLESHOOTING.md).

**Using it**
- [Requirements](#requirements)
- [Supported agents](#supported-agents)
- [The first run](#the-first-run)
- [Installing and updating agents](#installing-and-updating-agents)
- [All options](#all-options)
- [Config files](#config-files)

**Common tasks**
- [Copy, paste and screenshots](#copy-paste-and-screenshots)
- [Use the GPU](#use-the-gpu)
- [Hide or show secret files](#hide-or-show-secret-files)
- [Limit which sites it can reach](#limit-which-sites-it-can-reach)
- [Push to GitHub](#push-to-github)
- [Limit memory and processes](#limit-memory-and-processes)

**How it works**
- [The basics](#the-basics)
- [What the agent can and can't reach](#what-the-agent-can-and-cant-reach)
- [Warnings after a run](#warnings-after-a-run)
- [What the agent is told](#what-the-agent-is-told)
- [Why these protections exist](#why-these-protections-exist)
- [Tests](#tests)
- [How this was built](#how-this-was-built)

## Requirements

- Linux
- [bubblewrap] 0.8 or newer
- `pasta` (in the `passt` package) and `nftables`, for networking
- Node.js and npm, for most agents
- `python3`, only for `--allow-host`

```sh
sudo dnf install bubblewrap passt nftables npm          # Fedora
sudo apt install bubblewrap passt nftables nodejs npm   # Debian, Ubuntu
```

`./install.sh` offers to install what is missing. So does `agent-jail --check`, which
you can run at any time. Both show the command and ask first.

> [!TIP]
> **Permission error on Ubuntu 24.04?** Ubuntu blocks the feature that bubblewrap
> needs (unprivileged user namespaces). This turns the block off for every program
> until you restart:
>
> ```sh
> sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0
> ```
>
> `agent-jail --check` offers to run it for you.
> [How to keep it after a restart](TROUBLESHOOTING.md#permission-error-on-ubuntu).

Memory and process limits also need a systemd user session, which most desktops
have. Without one, the jail still runs, but has no limits.

## Supported agents

| Agent | Command | Comes from |
|---|---|---|
| Claude Code | `agent-jail claude` | npm: `@anthropic-ai/claude-code` |
| Codex | `agent-jail codex` | npm: `@openai/codex` |
| Antigravity CLI | `agent-jail agy` | [Google's installer](https://antigravity.google/docs/getting-started?tab=cli) |
| Qwen Code | `agent-jail qwen` | npm: `@qwen-code/qwen-code` |
| OpenCode | `agent-jail opencode` | npm: `@opencode/cli` |
| Continue | `agent-jail continue` | npm: `@continuedev/cli` |
| Crush | `agent-jail crush` | npm: `@charmland/crush` |
| GitHub Copilot CLI | `agent-jail copilot` | npm: `@github/copilot` |
| ChatGPT desktop app | `agent-jail chatgpt` | [OpenAI's package](https://developers.openai.com/codex/app) |
| Ollama chat | `agent-jail ollama [MODEL]` | Ollama on your computer |
| A plain shell | `agent-jail shell` | Built in |

### Logging in

Log in once, inside the jail. Logins, settings and sessions are kept in
`~/.local/share/agent-jail/<agent>/`, apart from your normal ones.

> [!NOTE]
> **Logins that send your browser to `localhost` don't work**, because the jail
> has its own `localhost`. Use a login that shows a code instead.

| Agent | How to log in |
|---|---|
| Claude Code | `/login`, open the link, paste the code back |
| Codex | `agent-jail codex login --device-auth` |
| Codex, with an API key | `printenv OPENAI_API_KEY \| agent-jail codex login --with-api-key` |
| Antigravity CLI | Choose "Google OAuth", open the link, paste the code back |
| Qwen Code | Inside the app |
| OpenCode | `agent-jail opencode auth login` |
| Continue | Nothing to do: it reads your `~/.continue/config.yaml` |
| Crush | `agent-jail crush login`, or paste an API key when it starts. `crush login openai` doesn't work |
| Copilot CLI | `agent-jail copilot login --device-code` |
| ChatGPT app | In its window. Not tested in the jail yet |

### Notes for each agent

**Claude Code**
- Auto-update is off. Use `agent-jail --update`.

**Codex**
- Its own sandbox is off, because it can't run inside the jail. The jail replaces
  it. Codex still asks for approval as usual.
- Its background server is off, because it updates itself and stops matching the
  installed Codex.

**Antigravity CLI**
- Update it outside the jail with `agy update`.
- Its own terminal sandbox stays off.
- Its browser tool hasn't been tested in the jail yet.

**Qwen Code**
- Usage statistics and auto-update start turned off, and its statistics server is
  blocked.

**OpenCode**
- It reads your `~/.config/opencode/opencode.json` but can't change it.
- Auto-update and session sharing are off.
- Each jail runs its own server (`--standalone`), so several can run at once.

**Crush**
- It reads your `~/.config/crush/crush.json` and `crushrc` but can't change them.
- Usage statistics are off. It still checks GitHub for new versions.
- Its licence is FSL-1.1-MIT: the source is available, but it isn't open source yet.

**GitHub Copilot CLI**
- Auto-update and its own sandbox are off.
- Its login token is saved as plain text in the jail's folder.
- The first run unpacks about 240 MB.
- You can't turn off its usage statistics with a GitHub account. It is
  proprietary software.

**ChatGPT desktop app**
- It needs a Wayland desktop, and gets the GPU unless you use `--gpu off`.
- It can write only to the folder you start it in, whatever projects its window
  offers to open.
- It has no keyring, tray icon or X11. Its login token is saved in a file.
- Chromium's and Codex's own sandboxes are off, because they can't run inside the
  jail.

**Ollama**
- The model runs in Ollama on your computer. The jail can reach only that port
  (11434).

## The first run

The first time you run agent-jail in a terminal, it asks up to two questions:

| Question | If you say yes |
|---|---|
| Do you want to paste images and copy text? | The agent can read your clipboard while it runs |
| Does your project need the GPU? | The agent can use your graphics driver |

- Press Enter for no, the safer answer.
- It asks only about what your computer has. The clipboard question needs a Wayland
  desktop.
- Your answers are saved in `~/.config/agent-jail/config`, and it doesn't ask again.
- To answer again, run `agent-jail --setup`.
- If you already have a config file, it doesn't ask. `--setup` won't change a file you
  have edited. It tells you which lines to add.

Each run then starts with a line that shows what is on, what is off, and the option
that changes it:

```console
agent-jail: Clipboard: off (--wayland) · GPU: off (--gpu on) · Internet: public only
```

## Installing and updating agents

| I want to... | Command |
|---|---|
| See what's installed | `agent-jail --list` |
| Install or reinstall one agent | `agent-jail --install codex` |
| Update all agents | `agent-jail --update` |

- The install runs in a jail of its own, so a bad package can't read your files.
- Agents go in `~/.local/share/agent-jail/tools/`, not your global npm folder.
- If an install fails, the old version stays.
- `--update` downloads only agents that have a newer version.
- If you also have the agent installed yourself, agent-jail's copy is used first.

## All options

```
agent-jail [options] [AGENT [ARGS...]]
```

Options go **before** the agent's name. Anything after it goes to the agent:

```sh
agent-jail --memory 8G codex exec "fix the tests"
```

### Network

| Option | What it does |
|---|---|
| `--net isolated` | Public internet only **(default)** |
| `--net none` | No network. Agents that use an online model won't work |
| `--net host` | Your computer's full network. **Unsafe** |
| `--allow-host NAME` | Only this site, over HTTPS. Can be repeated |
| `--host-port PORT` | Let the jail use a port on your computer. Can be repeated |
| `--jail-port PORT` | Let your computer use a port in the jail. Can be repeated |

### Files

| Option | What it does |
|---|---|
| `--ro PATH` | Also show this path, read-only |
| `--bin PATH` | Also show this program, and put it on `PATH` |
| `--hide PATTERN` | Also hide files with names like this |
| `--show PATTERN` | Don't hide files with names like this |
| `--no-hide` | Hide nothing, not even `.env` |
| `--share-tmp` | Share your real `/tmp`. Weakens the jail |

### Git

| Option | What it does |
|---|---|
| `--git protect` | Hooks and config are read-only **(default)** |
| `--git ro` | All of `.git` is read-only, so no commits |
| `--git off` | No extra protection |
| `--github-auth` | Let the agent use your GitHub login. See [Push to GitHub](#push-to-github) |

### Desktop and GPU

| Option | What it does |
|---|---|
| `--wayland` | Allow the clipboard and windows |
| `--no-wayland` | Don't, even if your config file does |
| `--gpu on` / `--gpu off` | Allow or block the GPU |
| `--blend` | Start Blender in the jail, with its MCP server on port 9876 |

Both are off by default, except for `chatgpt` and `--blend`.

### Limits and safety

| Option | What it does |
|---|---|
| `--memory SIZE` | Memory limit, such as `8G` or `50%`. Default: `off` |
| `--tasks N` | Process and thread limit. Default: `4096` |
| `--seccomp off` | Turn off the system call filter, so debuggers work |
| `--force` | Run in a folder that is normally refused |

### Setup and information

| Option | What it does |
|---|---|
| `--list` | List the agents |
| `--check` | Check your setup, and offer to fix it |
| `--setup` | Ask the [first-run questions](#the-first-run) again |
| `--install NAME` | Install or reinstall an agent |
| `--update` | Update installed agents (same as `--install-all`) |
| `--shell` | Open bash in the agent's jail instead of the agent |
| `--dry-run` | Print the sandbox command without running it |
| `--print-seccomp [ARCH]` | Print the system call filter |
| `--agent-context` | Tell the agent it's in a jail **(default)** |
| `--no-agent-context` | Don't tell it |
| `--help`, `--version` | Show help or the version |

### Folders it won't run in

agent-jail won't start in your home folder, a top-level folder, the root of a
mounted drive, or private folders such as `~/.ssh` and `~/.config`. `--force`
overrides this.

## Config files

### Your settings

Put options you always want in `~/.config/agent-jail/config`, one per line,
without the dashes:

```ini
# ~/.config/agent-jail/config
wayland
gpu = on
memory = 8G
hide = *.secret
hide = terraform.tfstate
```

Options you type on the command line win. Options that can be repeated, such as
`hide`, `show`, `ro` and `host-port`, add up.

### A project's settings

A project can have its own `.agent-jail` file in the same format. It can only make
the jail **stricter**, because the agent, or a stranger, may have written it.

| Setting | When it counts |
|---|---|
| `hide`, `gpu = off`, `seccomp = on` | Always |
| `net`, `git` | If stricter than yours |
| `memory`, `tasks` | If lower than yours |
| `allow-host` | Only to narrow the list. If you both list sites, only sites on both lists work |
| Anything else | Never. You get a warning |

### Separate settings for projects you don't trust

An agent shares its logins and settings between all your projects. To keep a
project apart, use another folder:

```sh
AGENT_JAIL_HOME=~/jail-untrusted agent-jail claude
```

It starts empty, so you log in again there. Agents that agent-jail installed are
installed again too.

## Copy, paste and screenshots

```sh
agent-jail --wayland codex
```

This lets the agent paste images and copy text with `wl-copy`.

> [!WARNING]
> It can then also read your clipboard while it runs, including any password you
> copy. Some desktops also allow screen capture or fake key presses.

To share only screenshots, share the folder instead:

```sh
agent-jail --ro ~/Pictures/Screenshots codex
```

## Use the GPU

```sh
agent-jail --gpu on claude
```

To check that an NVIDIA card works:

```sh
agent-jail --gpu on shell -c nvidia-smi
```

If that fails, run `nvidia-smi` outside the jail. If it fails there too, the
problem is your driver, not the jail.

## Hide or show secret files

These files can't be opened in the jail:

| Type | Names |
|---|---|
| Settings | `.env`, `.env.*` |
| Keys and certificates | `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore` |
| SSH keys | `id_rsa`, `id_ed25519` and similar |
| Passwords | `.netrc`, `.git-credentials`, `.pgpass`, `*.kdbx` |

Templates such as `.env.example` stay visible. agent-jail tells you what it hid:

```console
$ agent-jail claude
agent-jail: hiding files that look like secrets (see --show): .env, certs/server.pem
```

Change what's hidden with `--hide '*.secret'`, `--show .env.test` or `--no-hide`.

**Good to know**
- It goes by file name only. A password in `config.yaml` is still readable.
- A secret already committed to git is still readable.
- `.git`, `node_modules`, `venv`, `.venv` and `target` folders aren't searched.
- `git add -A` fails while a tracked `.env` is hidden.

## Limit which sites it can reach

```sh
agent-jail --allow-host api.anthropic.com --allow-host '*.github.com' claude
```

The agent can then reach only those names, over HTTPS. Afterwards you see what was
blocked:

```console
agent-jail: warning: the --allow-host proxy refused:
    example.org:443 not on the --allow-host list
```

**Good to know**
- `*.github.com` doesn't include `github.com` itself. Add both if you need both.
- For another port, use `example.com:8443`.
- Plain `http://` and git over SSH don't work. Use `https://` for git remotes.
- Allowing a big site allows everything on it. `github.com` includes anyone's
  repositories.

See [how it works](ALLOW_HOST.md).

## Push to GitHub

```sh
agent-jail --github-auth claude
```

This works with Claude Code, Codex and `shell`. It needs `/usr/bin/gh`, and uses
`GH_TOKEN` if you have set it, or your `gh` login if you haven't.

> [!WARNING]
> Everything in the jail can read the token. Use a fine-grained token that can
> reach only the repository you need.

To have it on every time, add `github-auth` to your config file. It is skipped for
other agents, or when there is no token.

## Limit memory and processes

```sh
agent-jail --memory 8G --tasks 1000 claude
```

- **Processes:** 4096 by default, which stops a fork bomb.
- **Memory:** no limit by default, so a runaway build can slow down or freeze your
  computer.
- **At the memory limit,** Linux kills a process in the jail, usually the biggest.
  The rest keeps running.
- **Files in the jail's `/tmp` and home folder** are kept in memory, so they count
  too.

## The basics

<p align="center">
  <img src="img/how-it-works.svg" alt="How it works: four layers around the agent. Limits (systemd) cap memory and processes. Network (pasta and nftables) gives it its own connection that reaches only the public internet. Files (bubblewrap) give it its own view of the disk with only your project. Kernel rules (seccomp) refuse dangerous requests to the Linux kernel.">
</p>

Each time you start an agent, agent-jail builds a room for it:

- **Only what it needs is in the room.** It gets your project, its own settings and
  read-only system programs. Your keys and other projects aren't locked away in
  there. They aren't there at all.
- **The door to the internet has a guard.** Public sites are fine. Your computer
  and home network aren't.
- **It can't easily leave traps.** Git hooks and config are read-only, and you get
  a warning about other files that could run commands later.

Standard Linux tools do the work. agent-jail is a bash script that sets them up:

| Tool | Job |
|---|---|
| [bubblewrap] | Gives the agent its own view of files and processes |
| [pasta] | Gives it a separate network connection |
| nftables | Blocks private and local addresses |
| seccomp | Blocks risky requests to the Linux kernel ([details](SECCOMP.md)) |
| systemd | Limits memory and processes |

This is what it looks like from inside. The SSH key exists on the computer, but not
in the jail:

<p align="center">
  <img src="inside.svg" alt="A shell inside agent-jail: the home directory holds only the project, an SSH key outside the jail is missing, the router and the host's Ollama refuse connections, example.com answers, and a git hook can't be written">
</p>

## What the agent can and can't reach

### Files

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 330}}}%%
flowchart LR
    agent(["AI agent<br/>inside the jail"])
    agent -- "read + write" --> proj["Your project folder<br/>(the directory you started it in)"]
    agent -- "read + write" --> state["The jail's own settings and logins<br/>(kept in ~/.local/share/agent-jail)"]
    agent -. "read only" .-> cfg["Your real agent config file,<br/>and the agent's own program"]
    agent -. "read only" .-> usr["System programs and libraries (/usr)"]
    agent -- "not there at all" --x rest["Everything else in your home folder:<br/>~/.ssh, browser profiles, other projects,<br/>other agents' settings and logins"]
    classDef ok fill:#d3f2dc,stroke:#2f8f4e,color:#123d20
    classDef ro fill:#dde8f7,stroke:#4a6fa5,color:#1b2e4a
    classDef no fill:#f9dcdc,stroke:#b03a3a,color:#4a1010
    class proj,state ok
    class cfg,usr ro
    class rest no
```

### Network

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 330}}}%%
flowchart TB
    agent(["AI agent"]) --> net["Its own network connection (pasta)"]
    agent -- "no shared sockets" --x desktop["Your desktop session:<br/>X11, Wayland, D-Bus, audio"]
    net --> guard{{"Firewall inside the jail (nftables):<br/>where is this going?"}}
    guard -- "a public address" --> internet(["Model APIs, package<br/>registries, the web"])
    guard -- "a private address" --x lan["Your router, NAS, other<br/>devices, Tailscale peers"]
    guard -- "this computer" --x local["Ollama, web UIs, databases<br/>on your machine (unless you<br/>forward one with --host-port)"]
    classDef ok fill:#d3f2dc,stroke:#2f8f4e,color:#123d20
    classDef no fill:#f9dcdc,stroke:#b03a3a,color:#4a1010
    class internet ok
    class lan,local,desktop no
```

### In detail

| | In the jail |
|---|---|
| Your project | Read and write |
| The agent's settings and logins | Read and write, in the jail's own folder |
| Your real agent config file, for Continue, OpenCode and Crush | Read-only |
| The agent's program, and `/usr` | Read-only |
| The rest of your home folder | Not there |
| `/etc` | A few files that programs need |
| Secret files in the project | Listed, but can't be opened |
| Git hooks and config | Read-only |
| Environment variables, including API keys | Cleared, apart from basics such as `PATH` and `LANG` |
| Clipboard, screen, audio and D-Bus | Not there, unless you use `--wayland` (clipboard and windows only) |
| GPU | Not there, unless you use `--gpu on` |
| Other programs | Can't be seen |

The firewall checks the *type* of address, not which site it is. The agent can
still send your project to any public server. See the
[threat model](THREAT_MODEL.md).

## Warnings after a run

agent-jail warns you if the agent:

- created or replaced a `.git` folder or pointer file
- changed settings that can run commands, such as `.claude/`, `.mcp.json`,
  `.vscode/`, `.envrc` or `.github/`

**Check those files before you open the project in another tool,** because they
could run commands with full access to your computer.

## What the agent is told

agent-jail sets `AGENT_JAIL_CONTEXT`, a short message about what works in the jail,
so the agent doesn't waste time on a missing file or a failing tool. To read it:

```sh
agent-jail shell -c 'echo "$AGENT_JAIL_CONTEXT"'
```

Agents don't read it by themselves. Mention `$AGENT_JAIL_CONTEXT` in your
`CLAUDE.md` or `AGENTS.md`. To turn it off, use `--no-agent-context`.

## Why these protections exist

Each one closes a hole found in earlier versions:

| Hole | Fix |
|---|---|
| The agent could add a plugin to its real settings, which then ran outside the jail | Private settings for each agent |
| It could add a git hook that ran on your next git command | Git hooks and config are read-only, and `.git` can't be swapped |
| It could reach the X11 display and control windows | The jail has its own network, which cuts off X11 |
| It could reach local apps, the router and Tailscale | A firewall in the jail |

The [tests](../tests/test_jail.py) try each of these escapes.

## Tests

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -v
```

They start real jails with a temporary home folder and fake secrets, then try to
escape: reading keys, planting git hooks, reaching local services, getting past the
system call filter and more. GitHub runs them on every push to `main` and every
pull request.

[screenshot.py](screenshot.py) makes the terminal pictures from real runs.

**Making a release:** set `VERSION` in `bin/agent-jail`, date the changelog section,
write `docs/releases/vX.Y.Z.md` and push. Then, with that version:

```sh
git tag vX.Y.Z && git push origin vX.Y.Z
git archive --prefix=agent-jail/ -o agent-jail.tar.gz vX.Y.Z
gh release create vX.Y.Z agent-jail.tar.gz --title vX.Y.Z --notes-file docs/releases/vX.Y.Z.md
```

The README's install command downloads `agent-jail.tar.gz` from the newest release, so
keep that name.

**Adding an agent** takes one line in `AGENTS` and a short function. See
`profile_qwen` in [bin/agent-jail](../bin/agent-jail).

## How this was built

I built this with Claude Code in September and October 2026. I set the goal: agents
may read only the folder I run them in. Claude wrote most of the code and tests,
and found the holes listed above while reviewing and testing my first scripts. I
decided what to fix and publish, and reviewed the result.

[bubblewrap]: https://github.com/containers/bubblewrap
[pasta]: https://passt.top/
