# Alternatives to agent-jail

Other tools can sandbox coding agents too. This compares them as of October 2026,
from their documentation and source code. Corrections are welcome.

## Which should I use?

| If you want... | Use |
|---|---|
| One command on Linux, with your home folder and git hooks protected | **agent-jail** |
| Protection from kernel bugs, or Docker and `sudo` for the agent | [Docker Sandboxes] |
| To sandbox any command, or build a sandbox into your own tool | [sandbox-runtime] |
| macOS and Linux, with a stricter network by default | [ai-jail] |

## At a glance

| | agent-jail | [ai-jail] | [sandbox-runtime] | [Docker Sandboxes] |
|---|---|---|---|---|
| **Made by** | Personal project | Community project | Anthropic | Docker |
| **Linux** | ✅ | ✅ | ✅ | ✅ Ubuntu 24.04+ |
| **macOS** | ❌ | ✅ | ✅ | ✅ Apple silicon |
| **Windows** | ❌ | ❌ | ⚠️ alpha | ✅ Windows 11 |
| **Own kernel (VM)** | ❌ | ❌ | ❌ | ✅ |
| **Licence** | MIT | GPL-3.0 | Apache-2.0 | Proprietary, free to use locally |
| **Status** | Small | Very active | Research preview | 0.x, active |

## What each protects by default

| | agent-jail | ai-jail | sandbox-runtime | Docker Sandboxes |
|---|---|---|---|---|
| **Home folder** | Not visible | Hidden, but the agent's real login folder is writable | Readable | Not visible |
| **Network** | Public internet; not your home network | Agent's API and package sites only | Nothing until you allow it | A default list of sites |
| **Allow only some sites** | ✅ `--allow-host` | ✅ | ✅ | ✅ also by path |
| **API keys** | Shell keys removed; the agent holds its own login | Agent gets its own key | Passed through unless you hide them | Never enter the VM |
| **`.env` files** | Hidden | Hidden if you list them | Readable unless you block them | In the project, so visible |
| **Git hooks** | Read-only | Writable, unless you use `--lockdown` | Read-only | Writable, unless you use a clone |

## What each needs

| Tool | Needs |
|---|---|
| **agent-jail** | bubblewrap, pasta, nftables; Node for most agents |
| **ai-jail** | Its own program and bubblewrap |
| **sandbox-runtime** | Node, bubblewrap, socat, ripgrep |
| **Docker Sandboxes** | Virtualisation (KVM on Linux) and a Docker account |

## Where agent-jail is weaker

- It shares your Linux kernel, so a kernel bug could break it.
- The agent can read its own login. Docker Sandboxes keeps keys out of its reach.
- By default the agent can reach the whole public internet.
- It works only on Linux.

## Related tools

- **[container-use]** gives each agent its own container and git branch, which is
  good for running several at once. The agent itself still runs on your computer.
- **[landrun]** limits files and ports for any command. It can't filter by website
  and knows nothing about agents.

None of agent-jail's code comes from these projects.

[ai-jail]: https://github.com/akitaonrails/ai-jail
[sandbox-runtime]: https://github.com/anthropic-experimental/sandbox-runtime
[Docker Sandboxes]: https://docs.docker.com/ai/sandboxes/
[container-use]: https://github.com/dagger/container-use
[landrun]: https://github.com/Zouuup/landrun
