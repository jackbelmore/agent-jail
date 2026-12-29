# Something isn't working

Find your problem below. Most of them are the jail doing its job, and one option
fixes it.

**First, two quick checks**

- Look at the line agent-jail prints when it starts. It shows what is on, what is
  off, and the option that changes it:

  ```console
  agent-jail: Clipboard: off (--wayland) · GPU: off (--gpu on) · Internet: public only
  ```

- Run `agent-jail --check`. It finds missing programs and offers to install them.

**Problems**

- [Login won't finish](#login-wont-finish)
- [I can't paste or copy](#i-cant-paste-or-copy)
- [The agent can't read `.env`](#the-agent-cant-read-env)
- [The agent can't reach a server on my computer](#the-agent-cant-reach-a-server-on-my-computer)
- [I can't open the agent's web page in my browser](#i-cant-open-the-agents-web-page-in-my-browser)
- [`git push` fails](#git-push-fails)
- [The GPU isn't found](#the-gpu-isnt-found)
- [Permission error on Ubuntu](#permission-error-on-ubuntu)
- [`agent-jail: command not found`](#agent-jail-command-not-found)
- [It refuses to run in my folder](#it-refuses-to-run-in-my-folder)

Options go **before** the agent's name: `agent-jail --wayland codex`, not
`agent-jail codex --wayland`.

## Login won't finish

**Why:** some logins send your browser to `localhost`. The jail has its own
`localhost`, so your browser can't reach the agent.

**Fix:** use a login that shows a code.

| Agent | Do this |
|---|---|
| Claude Code | Type `/login`, open the link, paste the code back |
| Codex | `agent-jail codex login --device-auth` |
| Antigravity CLI | Choose "Google OAuth", open the link, paste the code back |
| Copilot CLI | `agent-jail copilot login --device-code` |

For the others, see [logging in](GUIDE.md#logging-in). Your normal login isn't used
in the jail, so you need to log in there once.

## I can't paste or copy

**Why:** the clipboard is off, because it can hold passwords.

**Fix:** turn it on for one run:

```sh
agent-jail --wayland codex
```

To keep it on, run `agent-jail --setup`, or add the line `wayland` to
`~/.config/agent-jail/config`. The agent can then read your clipboard while it runs.

- **"needs a Wayland session":** your desktop uses X11, or you are connected over
  SSH. The jail can't share an X11 clipboard. Add `--no-wayland` to run without it.
- **Only need screenshots?** Share the folder instead:
  `agent-jail --ro ~/Pictures/Screenshots codex`

## The agent can't read `.env`

**Why:** files that look like secrets are hidden. agent-jail lists them when it
starts.

**Fix:** if the agent really needs the file, show it by name:

```sh
agent-jail --show .env claude
```

The agent can then read what's in it, and could send it to the internet. A safer way
is a `.env.example` file with made-up values, which is never hidden.

`git add -A` can also fail while a tracked `.env` is hidden. Add files by name, or
run it outside the jail.

## The agent can't reach a server on my computer

**Why:** the jail can't see programs on your computer, such as Ollama or a database.

**Fix:** allow the port it uses. For Ollama:

```sh
agent-jail --host-port 11434 opencode
```

In the jail, the address is `127.0.0.1:11434`. This doesn't work together with
`--allow-host`. Other devices on your home network can't be reached, except with
`--net host`, which is unsafe.

## I can't open the agent's web page in my browser

**Why:** a server the agent starts runs on the jail's `localhost`, not yours.

**Fix:** open its port when you start the agent:

```sh
agent-jail --jail-port 3000 claude
```

Then open `http://127.0.0.1:3000`. If it still doesn't load, have the server listen
on `0.0.0.0`.

## `git push` fails

**Why:** your SSH keys and GitHub login aren't in the jail.

**Fix:** the safest way is to push from a normal terminal, after you check the
changes.

To let the agent push to GitHub:

```sh
agent-jail --github-auth claude
```

- It works with Claude Code, Codex and `shell`.
- You need the GitHub CLI, logged in with `gh auth login`.
- Everything in the jail can read your GitHub token. See
  [Push to GitHub](GUIDE.md#push-to-github) for a safer kind.
- The project must use an `https://` address. If `git remote -v` shows
  `git@github.com:`, change it **outside** the jail, because git's config is
  read-only inside:

  ```sh
  git remote set-url origin https://github.com/YOU/PROJECT.git
  ```

## The GPU isn't found

**Why:** the GPU is off, except for the ChatGPT app and `--blend`.

**Fix:** turn it on for one run:

```sh
agent-jail --gpu on claude
```

To keep it on, run `agent-jail --setup`, or add the line `gpu = on` to
`~/.config/agent-jail/config`.

- **The first line says "set by .agent-jail":** the project's own `.agent-jail` file
  turned it off. Remove `gpu = off` from that file if you trust the project.
- **The first line says "none found":** Linux doesn't see a GPU. Check your driver.
- **NVIDIA:** run `nvidia-smi` outside the jail. If it fails there too, the problem is
  your driver.

## Permission error on Ubuntu

**Why:** Ubuntu 24.04 has a security feature, AppArmor, that stops programs from
making the private space the jail runs in.

**Fix:** run `agent-jail --check`. It explains the problem and asks before it changes
anything. Or run the command yourself:

```sh
sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0
```

This lasts until you restart. To keep it:

```sh
echo 'kernel.apparmor_restrict_unprivileged_userns=0' | sudo tee /etc/sysctl.d/60-agent-jail.conf
```

> [!NOTE]
> This lifts the block for every program, not just agent-jail, so your system is a
> little less protected. To undo it, delete that file and restart.

## `agent-jail: command not found`

**Why:** your terminal doesn't look in `~/.local/bin`.

**Fix:** run `./install.sh` again. It shows the command that adds the folder. Then open
a new terminal.

## It refuses to run in my folder

**Why:** the agent can change everything in the folder you start it in, so agent-jail
won't start in your home folder or a private one.

**Fix:** go to your project's folder first:

```sh
cd ~/Projects/my-app
agent-jail
```

## Still stuck?

[Open an issue](https://github.com/jackbelmore/agent-jail/issues) with the command you
ran, what it printed, and the output of `agent-jail --check`. Remove anything private
first. If something got **out** of the jail, [report it privately](../SECURITY.md).
