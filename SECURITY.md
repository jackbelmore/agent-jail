# Reporting a security problem

If something can escape the jail, I want to know.

**Please report it privately:** open the
[Security tab](https://github.com/jackbelmore/agent-jail/security) and choose
**Report a vulnerability**. Please don't open a public issue.

## What to include

- the command you ran, with its options
- your Linux distribution and kernel version
- your bubblewrap and pasta versions
- the steps that reach something the jail should block

## What counts

**Yes:** a process in the jail can read, write or connect to something listed
under [What is protected](docs/THREAT_MODEL.md#what-is-protected).

**No:** anything under
[What is not protected](docs/THREAT_MODEL.md#what-is-not-protected), or that only
works with `--net host`, `--git off`, `--force` or extra `--ro` paths.
