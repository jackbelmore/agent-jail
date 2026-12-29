# agent-jail: the full guide

The [README](../README.md) explains what `agent-jail` is for in plain terms. This
guide has the details: every agent's quirks, exactly what the jail contains, the
options and config files, and the holes each defence closes.

- [Supported agents](#supported-agents)
- [How it works](#how-it-works-in-simple-terms)
- [What the agent gets](#what-the-agent-gets)
- [Why these particular defences](#why-these-particular-defences)
- [Requirements](#requirements)
- [Usage](#usage) and [config files](#config-files)
- [Tests](#tests)
- [How this was built](#how-this-was-built)

Also: [THREAT_MODEL.md](THREAT_MODEL.md) (what it does and doesn't protect
against), [ALTERNATIVES.md](ALTERNATIVES.md), [SECCOMP.md](SECCOMP.md) and
[ALLOW_HOST.md](ALLOW_HOST.md).

## Supported agents

| Agent | Run | Installs | Logging in, inside the jail |
|---|---|---|---|
| Claude Code | `agent-jail claude` | `@anthropic-ai/claude-code` | `/login`, then open the link it prints and paste the code back |
| Codex | `agent-jail codex` | `@openai/codex` | `agent-jail codex login --device-auth`, or `printenv OPENAI_API_KEY \| agent-jail codex login --with-api-key` |
| Antigravity CLI | `agent-jail agy` | not by agent-jail: Google's installer, `curl -fsSL https://antigravity.google/cli/install.sh \| bash` | "Google OAuth" prints a link; sign in and paste the code back |
| Qwen Code | `agent-jail qwen` | `@qwen-code/qwen-code` | From inside `agent-jail qwen` |
| OpenCode | `agent-jail opencode` | `@opencode/cli` | `agent-jail opencode auth login` |
| Continue | `agent-jail continue` | `@continuedev/cli` | Through `~/.continue/config.yaml`, which the jail reads but can't change |
| Crush | `agent-jail crush` | `@charmland/crush` | `agent-jail crush login` (Charm Hyper), `crush login copilot` or `crush login grok` print a device code; or paste a provider API key when it starts. Not `crush login openai`, which waits for a `localhost` callback |
| GitHub Copilot CLI | `agent-jail copilot` | `@github/copilot` | `agent-jail copilot login --device-code`, or `/login` and choose "Sign in with a device code". Its default browser login waits for a `localhost` callback |
| ChatGPT desktop app | `agent-jail chatgpt` | not by agent-jail: OpenAI's package ([developers.openai.com/codex/app](https://developers.openai.com/codex/app)), which puts the app under `/usr` | In the app's own window; see the note below |
| A shell | `agent-jail shell` | built in | Nothing to log in to: it's for seeing what an agent would see |

Each agent keeps its logins, sessions and settings in
`~/.local/share/agent-jail/<profile>/`, apart from its usual config, so log in once
inside the jail. API keys in your shell don't reach the agent (the environment is
cleared), and a login that waits for your browser to come back to `localhost`
can't finish, because the jail's localhost isn't your browser's. That's why the
table uses device-code and paste-the-code logins.

Per agent:

- **Codex: its own sandbox is off inside the jail.** Codex runs every command it
  makes in its own bubblewrap sandbox, which needs the user namespaces the jail
  disables, so each command would fail. The jail's copy of `config.toml` starts
  with `sandbox_mode = "danger-full-access"`: the jail is the sandbox. Codex still
  asks for approval as its approval policy says. The jail also runs Codex
  without its background app server (`-c features.daemon_auto_start=false`):
  that server would update itself into the jail's state and stop matching the
  Codex that starts it. Pasting clipboard images in
  Codex (and other TUI agents) needs `--wayland` (or `--ro ~/Pictures/Screenshots`
  to pass screenshot files without exposing Wayland).
- **Claude Code**: all of its state, including `.claude.json`, is in the jail's
  `~/.claude`, and its auto-updater is off.
- **Antigravity CLI** (`agy`) replaces Gemini CLI, which Google is retiring. It
  isn't an npm package, so `agent-jail` runs the `agy` that Google's installer put
  in `~/.local/bin`, read-only; update it with `agy update` outside the jail. Its
  logins, settings and conversations are in the jail's `~/.gemini`, not yours, and
  a project's `.agents/` folder (hooks, MCP servers, plugins) is watched. Its own
  terminal sandbox needs user namespaces and stays off. Not yet tried in the jail:
  its browser tool, which starts a bundled Chrome.
- **ChatGPT desktop app** (the Codex app) is the one profile with a window, so
  it needs a Wayland session. `agent-jail` runs the app that your package manager
  installed, and hands it the compositor's Wayland socket and, unless `--gpu off`,
  `/dev/dri` with the read-only `/sys` entries Mesa needs; with `--gpu off` it
  draws in software. It gets no D-Bus (so no keyring, tray icon or desktop
  portals) and no X11. Start it in a project folder, `cd ~/code/app && agent-jail
  chatgpt`: that folder is the only one it can write, however many projects its
  window offers to open. Its settings and sign-in are in the jail's
  `~/.config/Codex`, `~/.cache/Codex` and `~/.codex`, and the sign-in token is kept
  in a file (`--password-store=basic`). Chromium's own sandbox and Codex's need the
  user namespaces the jail disables, so both are off (`--no-sandbox` and
  `sandbox_mode = "danger-full-access"`): the jail is the sandbox. Not yet tried
  in the jail: signing in. A login that waits for your browser to come back to
  `localhost` can't finish there.
- **Qwen Code** starts with usage statistics and auto-update off, and its
  telemetry host is blocked.
- **OpenCode** reads your `~/.config/opencode/opencode.json` but can't change it;
  auto-update and session sharing are off. It runs with `--standalone` so each
  jail uses its own private server rather than fighting other jails over the
  shared `~/.local/state/opencode/service.json` across separate network
  namespaces.
- **Crush** reads your `~/.config/crush/crush.json` and `crushrc` but can't
  change them, and keeps logins and API keys in the jail. Its metrics are off,
  and their host is blocked as well. It still checks GitHub for a newer release
  when it starts (a notice only; there is no switch for it). Its npm package
  downloads the Go binary from Crush's GitHub release while installing, and
  checks it against the hash in the package; the jail runs that binary directly.
  Crush is source-available under the FSL-1.1-MIT licence.
- **GitHub Copilot CLI**: auto-update is off (`COPILOT_AUTO_UPDATE=false` and
  its settings), and so is its own bubblewrap sandbox, which, like Codex's,
  can't start inside the jail. With no keyring in the jail, its login token is
  kept in plain text in the jail's `~/.copilot`. On first run it unpacks itself,
  about 240 MB, into the jail's `~/.cache/copilot`. Its usage telemetry can't
  be turned off while you use it with a GitHub account. Copilot CLI is
  proprietary software.

### Installing agents

When you pick an agent that isn't installed, or run `agent-jail --install NAME`,
`agent-jail` installs its npm package into `~/.local/share/agent-jail/tools/NAME/`
rather than your global npm folder. `npm install` runs in a jail of its own that
can write only the new copy, so a package's install scripts can't read your files
or plant anything outside it. The agent then runs from that copy, which it can't
modify. Running `--install` again updates it; if the update fails, the old copy
stays. `agent-jail --update` updates every agent installed this way, and downloads
only those with a newer version on npm.

An agent installed this way is used before one on your `PATH`; otherwise
`agent-jail` runs the one on your `PATH`. `agent-jail --list` prints the list
without asking anything.

## How it works, in simple terms

<p align="center">
  <img src="img/how-it-works.svg" alt="How it works: four layers around the agent. Limits (systemd) cap memory and processes. Network (pasta and nftables) gives it its own connection that reaches only the public internet. Files (bubblewrap) give it its own view of the disk with only your project. Kernel rules (seccomp) refuse dangerous requests to the Linux kernel.">
</p>

Think of the jail as a room that is built for the agent each time you start it.

- **Only what the agent needs is in the room.** Your project folder, which it
  can change; a private folder for its own settings and logins, which it can
  change and which is kept between runs; and the system's programs, which it can
  only read. Your SSH keys, browser profiles and other projects aren't behind a
  permission check that a clever prompt could talk its way past. They simply
  aren't in the room.
- **The room has its own door to the internet, with a guard on it.** The agent
  can reach model APIs and the public web, but anything addressed to your own
  computer, your home network or your tailnet is turned away.
- **Nothing it leaves behind runs later outside the room.** The places where a
  file can make code run automatically later (git hooks, git config, the agent's
  own plugin folder) are read-only or private to the jail, and you're told if it
  creates new git metadata or changes the settings other tools run commands from.

Here is a real session in the jail's shell. `~/.ssh/id_ed25519` exists outside
the jail:

<p align="center">
  <img src="inside.svg" alt="A shell inside agent-jail: the home directory holds only the project, an SSH key outside the jail is missing, the router and the host's Ollama refuse connections, example.com answers, and a git hook can't be written">
</p>

Three standard Linux tools do the work; `agent-jail` is a bash script that sets
them up together.

| Tool | What it does here |
|---|---|
| [bubblewrap] | Builds the room: the agent's own view of the filesystem and process list, no privileges, a cleared environment |
| [pasta] | Gives the room its own network connection, separate from your computer's |
| nftables | The guard: a firewall inside the room that rejects private and local addresses |

### What the agent can see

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

### Where it can connect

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

The guard checks what *kind* of address a connection goes to; it is not a list
of approved sites. So the agent can still send anything it can read to any
public server. That and the other limits are listed in
[THREAT_MODEL.md](THREAT_MODEL.md).

### Only the hosts you list

`--allow-host` swaps the guard for a list of names:

```console
$ agent-jail --allow-host api.anthropic.com --allow-host '*.github.com' claude
```

The jail then has no network connection of its own at all. Its only way out
is a proxy that `agent-jail` runs on your machine and passes in as a Unix
socket; inside, `HTTPS_PROXY` points at it. The proxy lets through HTTPS
connections (`CONNECT`) to the names on the list, on port 443 unless you name
another (`example.com:8443`), and only when every address the name resolves to
is public. A name that resolves to your router, `localhost` or a cloud metadata
address is refused even if you listed it. There is no DNS inside the jail
either, so DNS can't carry data out. After the run, `agent-jail` lists what the
proxy refused:

```console
agent-jail: warning: the --allow-host proxy refused:
    example.org:443 not on the --allow-host list
```

It needs `python3`, which runs the proxy and a small forwarder inside the jail.
Programs that ignore `HTTPS_PROXY`, plain `http://` URLs and git over SSH can't
connect; use `https://` remotes. A broad name is a broad permission:
`github.com` includes anyone's gists. The design is in
[ALLOW_HOST.md](ALLOW_HOST.md).

### What happens when you run it

```mermaid
sequenceDiagram
    actor You
    participant AJ as agent-jail
    participant N as pasta + nftables
    participant B as bubblewrap
    participant A as AI agent
    You->>AJ: agent-jail (in ~/Projects/my-app)
    AJ->>AJ: Refuse unsafe places ($HOME, ~/.ssh, /)
    AJ-->>You: List the agents
    You->>AJ: Pick one
    opt It isn't installed
        AJ->>AJ: npm install, in a jail that can<br/>write only the new copy
    end
    AJ->>AJ: Prepare the jail's private settings folder<br/>and a minimal /etc
    AJ->>N: Create a separate network<br/>and load the firewall rules
    N->>B: Build the agent's view of the files,<br/>clear the environment, drop privileges
    B->>A: Start the agent
    A-->>You: You work with the agent as usual
    A->>AJ: The agent exits
    AJ->>You: Warn about new git metadata and<br/>changed agent or editor settings
```

## What the agent gets

| | Inside the jail |
|---|---|
| Current directory | read/write |
| Agent's own config, sessions, cache | read/write, but in `~/.local/share/agent-jail/<profile>/`, **not** the agent's normal directories |
| Your real agent config file | read-only (you keep one config; the agent can't edit it) |
| The agent's program | read-only, whether it's on your `PATH` or installed by `agent-jail` |
| Rest of `$HOME` (`~/.ssh`, browser profiles, other projects, other agents) | invisible (`$HOME` is an empty tmpfs) |
| `/usr` | read-only |
| `/etc` | `passwd`, `group`, TLS roots, timezone and a generated `hosts`/`resolv.conf` only |
| Files in the project that look like secrets (`.env`, `.env.*`, `*.pem`, `*.key`, `id_ed25519`, ...) | still listed, but can't be read, changed, renamed or deleted |
| `.git/hooks`, `.git/config` | read-only (commits still work; `--git ro` blocks those too) |
| Agent and editor settings in the project (`.claude/`, `.codex/`, `.mcp.json`, `.vscode/`, `.envrc`, ...) | read/write, but any change is reported after the run |
| Environment | cleared (API keys and tokens in your shell don't leak in) |
| `/run/user` (D-Bus, Wayland, PipeWire) | absent, except the Wayland socket with `--wayland`, `--blend` or the `chatgpt` profile |
| GPU (`/dev/dri`, NVIDIA devices) | absent, except with `--gpu on`, `--blend` or the `chatgpt` profile |
| Network (`--net isolated`, the default) | own network namespace via [pasta]; nftables rejects loopback, RFC 1918, CGNAT/Tailscale, link-local and multicast; public internet works |
| Processes | own PID namespace; can't create user namespaces; no capabilities |
| System calls | a seccomp filter refuses terminal injection (`TIOCSTI`), `ptrace`, the kernel keyring, `io_uring`, `bpf` and others agents don't need ([SECCOMP.md](SECCOMP.md)) |
| Memory and processes | at most 4096 processes and threads (`--tasks`), and no memory limit unless you set one (`--memory`), through a systemd scope |

### Telling the agent it is sandboxed

Unless you pass `--no-agent-context`, agent-jail sets `AGENT_JAIL_CONTEXT` inside the jail to a short message, so the agent doesn't guess the wrong reason when a file is missing or a tool fails:

> You are running inside agent-jail, a sandbox. You can only read and write the current project folder; your real home directory (~/.ssh, other projects, browser profiles) is not available here, and files in the project that look like secrets are unreadable. If a file seems missing, it may be outside this folder or hidden as a secret. Nested sandboxes do not work here: bwrap, unshare, podman and other user-namespace tools fail on purpose, so run programs directly. The kernel log (journalctl -k, dmesg) is not readable. The host display and clipboard are not available; a headless compositor (cage, sway) needs its own mode-0700 XDG_RUNTIME_DIR, set only for that command.

When the jail has the Wayland socket, the last sentence instead says where it is mounted and how to run a nested compositor beside it.

The message is intentionally vague about how the jail is built (bubblewrap, nftables, seccomp, mount paths): a prompt-injected agent shouldn't get a roadmap for probing the boundary.

`AGENT_JAIL_CONTEXT` is just an environment variable, so how the agent reads it depends on the agent: reference `$AGENT_JAIL_CONTEXT` in a CLAUDE.md, AGENTS.md, or the agent's instruction settings. To turn it off per run use `--no-agent-context`, or put it in your config file:

```ini
# ~/.config/agent-jail/config
no-agent-context
```

### NVIDIA GPU checks

From the host project directory, start a fresh GPU-enabled jail to check the
same telemetry a GPU gate uses:

```sh
agent-jail --gpu on shell -c 'nvidia-smi --query-gpu=driver_version,utilization.gpu,memory.used,memory.total --format=csv,noheader'
```

On NVIDIA driver 620.73.04, NVML checks `/sys/module/nvidia/initstate`.
Hiding that file can make `nvidia-smi` exit 17 even when the GPU device nodes
are accessible. With GPU access enabled, the launcher exposes the file
read-only when present. Restart an existing jail to pick up the mount.

If the query still fails, run the same `nvidia-smi` command on the host.
If only the jailed query fails, use the project's GPU gate on the host for
preflight. For jobs that require a GPU reservation, use the gate's command
mode, if available, to hold the reservation for the entire jailed command.
Headless jobs can use the project's headless lane inside the jail.

### Secret files in the project

Before the agent starts, `agent-jail` looks through the project for files whose
names mark them as secrets and puts `/dev/null` over each one, so opening it fails
with "Permission denied". It prints what it hid:

```console
$ agent-jail claude
agent-jail: hiding files that look like secrets (see --show): .env, certs/server.pem
```

The names hidden by default are `.env`, `.env.*`, `*.pem`, `*.key`, `*.p12`,
`*.pfx`, `*.jks`, `*.keystore`, `.netrc`, `.git-credentials`, `.pgpass`, `*.kdbx`
and OpenSSH's key names (`id_rsa`, `id_ed25519`, ...). Templates such as
`.env.example`, `*.sample`, `*.template` and `*.dist` stay visible. `.git`,
`node_modules` and virtualenvs aren't searched. A symlink with a secret's name
hides the file it points to.

- `--hide '*.secret'` hides more (a pattern matches file names, as in `find -name`)
- `--show .env.test` keeps a file visible, even one you hid with `--hide`
- `--no-hide` hides nothing; `--hide` after it starts a list of your own

This only goes by file name. A secret in `config.yaml`, or one committed to git
(the agent can run `git show HEAD:.env`), is still readable. Git also can't stage a
hidden file, so `git add -A` fails while a tracked `.env` is hidden.

### After the run

After the agent exits, `agent-jail` warns about any **new** `.git` directory or
pointer file it created, because git runs hooks and `core.fsmonitor` commands from
those the next time you type `git status` on the host. It also warns when the
agent created or changed a project file that another tool runs commands from:
Claude Code hooks in `.claude/settings.json`, MCP servers in `.mcp.json` or
`.codex/config.toml`, VS Code tasks, `.envrc`, Crush's `crushrc` and
`crush.json`, and anything under `.github/` (Copilot's hooks and extensions, and
CI workflows). Opening the project with that tool
outside the jail would run them with all of your access.

### Memory and process limits

The jail runs in a systemd scope, which caps the number of processes and threads
(4096 by default), so a fork bomb runs out of processes inside the jail. Memory
isn't limited by default: the jail can use as much as any other program, so a
runaway build can slow down or freeze your desktop.

Set a memory limit with `--memory 8G` or `--memory 25%`, or `memory = 8G` in the
config file. The jail then gets no swap, and when it reaches the limit the kernel
kills a process in it, usually the largest, while the rest keeps running
(`OOMPolicy=continue`). Files the agent writes to `/tmp` and its home directory
are held in memory, so they count too. Change the process limit with
`--tasks 1000`, or turn it off with `--tasks off`. While the agent
runs, `systemctl --user status` lists the scope as, for example,
`agent-jail claude in ~/Projects/my-app`.

This needs a systemd user session. Without one the jail still starts, and
`agent-jail --check` says that limits are off.

What it does **not** protect against (exfiltration of what's in the directory, code
you later run, kernel bugs, CPU and disk exhaustion, DNS tunnelling) is listed in
[THREAT_MODEL.md](THREAT_MODEL.md).

## Why these particular defences

Each one closes a hole found in earlier versions of these scripts, which used
`bwrap --share-net` and bound the agent's real config directories.

The first two holes are the same trick. A sandbox only helps if nothing the agent
writes inside it gets run later outside it:

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 330}}}%%
flowchart LR
    A["Jailed agent<br/>(say, prompt-injected)"] -- "Step 1: writes a plugin or a git hook<br/>somewhere shared" --> F["~/.config/opencode/<br/>.git/hooks/"]
    F -- "Step 2: runs later, outside the jail,<br/>via plain opencode or your next git command" --> H["Code running with<br/>all of your access"]
    classDef no fill:#f9dcdc,stroke:#b03a3a,color:#4a1010
    class H no
```

`agent-jail` breaks step 1: the shared places are either private to the jail or
read-only.

The four holes:

1. **Persistence through the agent's own config.** The jailed agent could write
   `~/.config/opencode/`, which the *unjailed* `opencode` also reads (including its
   `node_modules/` plugins). A prompt-injected session could plant a plugin that
   runs outside the jail next time. Fixed by giving each profile private state and
   importing the real config read-only.
2. **Persistence through git.** `.git/hooks/` and `.git/config` were writable.
   Fixed by binding them read-only, re-binding worktree pointer files read-only, and
   reporting new git metadata after the run. Two later ways around that are closed
   too: moving `.git` aside and running `git init` (each `.git`, and the directories
   above it, is now a mount point that can't be renamed), and writing
   `.git/commondir`, which makes git take hooks and config from another directory
   (reported after the run, and read-only when it already exists).
3. **The X server.** With `--share-net`, the jail shares the host's network
   namespace, and abstract Unix sockets (such as Xwayland's `@/tmp/.X11-unix/X0`)
   belong to the network namespace, not the filesystem. On the machine this was
   written on, the X server accepts any process of the same user
   (`SI:localuser`), so a "jailed" process could open an X11 connection and, from
   there, read and inject input into X11 windows. Fixed by giving the jail its own
   network namespace.
4. **Localhost, the LAN and the tailnet.** `--share-net` also exposed every
   service on `127.0.0.1` (an unauthenticated Ollama API, web UIs). Moving to pasta
   alone was not enough: pasta opens outbound connections from the host on the
   jail's behalf, so the router's admin page and the host's own Tailscale address
   were still reachable. Fixed by an nftables egress filter applied inside the
   jail's namespace, and by turning off pasta's default automatic port forwarding
   in all four directions.

Every one of these has a regression test in [tests/test_jail.py](../tests/test_jail.py)
that attempts the escape.

## Requirements

- Linux with unprivileged user namespaces and a merged `/usr`
- [bubblewrap] 0.8 or newer
- `pasta` (package `passt`) and `nft` (package `nftables`), for the default
  `--net isolated`
- Node.js and npm, to install and run the npm-packaged agents

```sh
sudo dnf install bubblewrap passt nftables npm          # Fedora
sudo apt install bubblewrap passt nftables nodejs npm   # Debian, Ubuntu
```

Ubuntu 24.04 restricts unprivileged user namespaces with AppArmor. If bubblewrap
fails there with a permission error, allow it, for example with
`sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0` (which is what CI
does).

`--allow-host` needs `python3`.

Memory and process limits need a systemd user session (`systemd-run --user`),
which most desktop distributions have. Without one, the jail runs without them.

`agent-jail --check` checks all of this at any time, and `./install.sh` runs it
for you.

To update, `git pull` and run `./install.sh` again. To remove the command and the
completions, run `./install.sh --uninstall`; the agents' logins and installs stay
in `~/.local/share/agent-jail` until you delete that folder.

## Usage

```
agent-jail [options] [PROFILE [ARGS...]]

  (no PROFILE)               pick an agent from a list, installing it if needed
  --list                     list the agents and whether they are installed
  --check                    check that everything agent-jail needs is installed
  --install NAME             install or update an agent's npm package, in a jail
  --net isolated|none|host   network mode (default isolated; host is unsafe)
  --allow-host NAME          reach only NAME over HTTPS, e.g. *.github.com (repeatable)
  --host-port PORT           expose 127.0.0.1:PORT from the host (repeatable)
  --jail-port PORT           expose 127.0.0.1:PORT from the jail to the host (repeatable)
  --git protect|ro|off       git protection (default protect)
  --github-auth              pass GH_TOKEN for GitHub HTTPS Git access in shell, claude or codex
  --ro PATH                  expose an extra path read-only
  --bin PATH                 expose an executable read-only and put it on PATH
  --hide PATTERN             also hide project files named like PATTERN
  --show PATTERN             don't hide files named like PATTERN
  --no-hide                  hide no files, not even .env and keys
  --seccomp on|off           the seccomp filter (default on; off lets debuggers work)
  --wayland                  expose the Wayland socket (for clipboard paste; no GPU, X11 or D-Bus); on by default only for chatgpt and --blend
  --no-wayland               don't expose the Wayland socket, even if the config file turns it on
  --blend                    start Blender inside the jail (Wayland + GPU) with MCP on 127.0.0.1:9876
  --agent-context            set AGENT_JAIL_CONTEXT inside the jail so the agent knows it is sandboxed (default)
  --no-agent-context         don't set AGENT_JAIL_CONTEXT
  --gpu on|off               GPU access (default off, but on for chatgpt and --blend)
  --memory SIZE|PERCENT|off  memory limit (default off)
  --tasks N|off              process and thread limit (default 4096)
  --shell                    run bash with the profile's sandbox instead
  --force                    run in a directory that is normally refused
  --dry-run                  print the pasta/bwrap command line
```

Options go before the profile, and also apply to the picker: `agent-jail --net
none` lists the agents and runs the one you choose without a network. ARGS go to
the agent, so `agent-jail codex exec "fix the tests"` works as you'd expect.

### GitHub HTTPS authentication

With `/usr/bin/gh` installed on the host and `GH_TOKEN` already exported, opt
in from a trusted project's directory:

```sh
agent-jail --github-auth shell -c 'GIT_TERMINAL_PROMPT=0 git ls-remote origin HEAD'
agent-jail --github-auth claude
agent-jail --github-auth codex
```

The flag configures Git's credential helper for `https://github.com` for that
run. Without `GH_TOKEN` it uses the token of the host's `gh` login
(`gh auth token`). To have it on for every shell, Claude Code and Codex run,
put `github-auth` on a line of `~/.config/agent-jail/config`; there it is
skipped for other agents and when there is no token. The host's Git configuration
and desktop keyring stay outside the jail. Every process inside the opted-in
jail can read the token. For fetching, use a fine-grained token with read
access to the target repository and keep the opt-in limited to runs that
need it.

### Config files

Options you always want can go in `~/.config/agent-jail/config` (or under
`$XDG_CONFIG_HOME`), one per line, named as on the command line without the
dashes:

```ini
# ~/.config/agent-jail/config
host-port = 11434
hide = *.secret
hide = terraform.tfstate
memory = 8G
```

Options on the command line win over the file. `net`, `git`, `gpu`,
`memory` and `tasks` take the last value given; `host-port`, `ro`, `hide` and `show` add up.

A project can have its own `.agent-jail` file in the same format, but it can only
make the jail **stricter**, because whoever wrote the project (or the agent, in an
earlier run) wrote that file too:

| In `.agent-jail` | Counts when |
|---|---|
| `net = none`, `net = isolated` | it's stricter than the network you chose (`host` < `isolated` < `none`) |
| `git = ro`, `git = protect` | it's stricter (`off` < `protect` < `ro`) |
| `hide = PATTERN` | always: it hides more |
| `seccomp = on` | always (`seccomp = off` is ignored) |
| `gpu = off` | always (`gpu = on` is ignored) |
| `memory = SIZE`, `tasks = N` | it's lower than your limit |
| `allow-host = NAME` | always, to narrow: if you didn't list hosts, its list applies; if you did, only hosts on both lists |
| `host-port`, `jail-port`, `ro`, `bin`, `show`, `no-hide`, `wayland`, `blend` | never: these loosen the jail, so they're ignored with a warning |

`agent-jail` says what the project's file changed before the agent starts. A file
it can't read as settings, or a symlink in place of one, stops the run.

It refuses to start in `$HOME` or any directory above it, in top-level and
mount-root directories, and inside `~/.ssh`, `~/.config`, `~/.local` and similar.
Set `AGENT_JAIL_HOME` to keep the jail's state somewhere other than
`~/.local/share/agent-jail`, for example a separate one for projects you don't
trust.

Adding an agent is a line in `AGENTS` and a short shell function: see
`profile_qwen` in [bin/agent-jail](../bin/agent-jail).

## Tests

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -v
```

The tests run against a throwaway `$HOME`, start real sandboxes, and try each
escape: reading a canary SSH key, reading a `.env` or private key in the project,
leaking an environment variable, writing a git
hook or `core.fsmonitor`, re-pointing a worktree's `.git` file, planting a plugin
in the agent's config, following a symlink planted at an import path, an npm
install script reading secrets or writing outside its new package, changing a
project's Claude Code hooks or MCP servers, reaching a host TCP service and a host
abstract socket, connecting to private address ranges, and calling `ptrace`,
`keyctl`, `io_uring` and `TIOCSTI` past the seccomp filter, whose numbers are also
checked against the kernel headers and whose program is run through a small BPF
interpreter for both architectures. Others drive the picker
on a real pseudo-terminal. CI runs them on Ubuntu 24.04 together with shellcheck,
ruff and gitleaks.

The terminal pictures in the README and this guide are drawn from real runs by
[screenshot.py](screenshot.py).

## How this was built

The original `cn-jail`, `qwen-jail` and `opencode-jail` scripts came out of Claude
Code sessions in September and October 2026. I set the requirement (third-party
agents may only ever read the directory I run them in, and cloud models always go
through the jail); Claude wrote the bubblewrap invocations, probed from inside what
was still visible, and found and blocked a telemetry endpoint in one agent's
package.

This repository merges and hardens them. In October 2026 I asked Claude (Opus, in
Claude Code) to review my scripts before publishing them. That review found holes
1 and 2 above. While redesigning the network side, Claude tested and found 3 and 4
on my own machine and proposed the pasta + nftables design. Claude wrote most of
the code and the tests; I decided what to fix and publish and reviewed the result.
Commits carry `Co-Authored-By` trailers.

Later that month I asked Claude to make it work with Codex and to list and install
agents for me. Claude added the picker, the jailed installer, the Claude Code, Codex
and Gemini CLI profiles and the check for changed agent settings, and found while
testing that Codex's own sandbox can't start inside the jail.

[bubblewrap]: https://github.com/containers/bubblewrap
[pasta]: https://passt.top/
