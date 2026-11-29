# PiTty

Penetration Testing + TTY: a fast, fuzzy-searchable command reference for penetration testing,
built on [`fzf`](https://github.com/junegunn/fzf) over two Markdown playbooks (Linux and
Windows/Active Directory).

![PiTty showing a Linux privilege escalation entry with its command and explanation](docs/screenshot.png)

## Table of contents

- [Why](#why)
- [Features](#features)
- [Command coverage](#command-coverage)
- [Install](#install)
- [Usage](#usage)
- [Extending it](#extending-it)
- [Disclaimer](#disclaimer)
- [License](#license)

## Why

Pentest cheatsheets tend to end up as long Markdown files you grep through under time pressure.
PiTty keeps the Markdown (readable, editable, versionable) but puts a fuzzy search index and a
terminal UI in front of it, so a half-remembered tool name resolves straight to the exact
command, with a short explanation of when it applies.

## Features

- Fuzzy search across category, title and the full command text (searching `nxc`, `dacledit` or
  `sqlmap` finds the matching entries directly).
- Every command carries a one-line explanation of what it does and when to reach for it, not
  just a heading.
- Preview pane that adapts to the current terminal width.
- Copy the selected command to the clipboard on Enter.
- Open the source Markdown at the exact line with Ctrl-E.
- Switch between the Linux and Windows/AD playbook with Ctrl-S.
- Set up a new target with Ctrl-X: pick or name a target, enter its IP and domain, update
  `/etc/hosts`, optionally bring up your VPN, and create a `scans/files/exploits` workspace,
  all without leaving the picker.
- No network calls, no telemetry: it is a local `fzf` wrapper over Markdown files on disk.

## Command coverage

Two playbooks, written in Italian (tool names and command syntax stay in English, since that is
how you would actually type them), organized by attack phase.

**Linux**, in order:

1. Initial setup and workspace organization
2. Network reconnaissance and nmap pipelines
3. Service triage across common ports
4. Web recon and content discovery
5. Reverse shells, PTY stabilization and persistence
6. File transfer between attacker and target
7. Internal reconnaissance and lateral movement
8. Privilege escalation across multiple levels
9. Pivoting and port forwarding
10. Password cracking and post-exploitation loot
11. Web exploitation (injection, SSRF, XSS, file inclusion, deserialization and related classes)
12. Extended service enumeration and brute force
13. Extended privilege escalation (kernel, containers, credential hunting)

**Windows / Active Directory**, in order:

1. Initial setup and workspace organization
2. Network reconnaissance and nmap pipelines
3. Service triage across common Windows ports
4. Initial access and foothold, standalone and domain
5. Shell access, remote interaction and Pass-the-Hash
6. File transfer between attacker and target
7. Internal enumeration and credential hunting
8. Local privilege escalation across multiple levels
9. Active Directory domain escalation and domain dominance
10. Pivoting and port forwarding
11. Flags, persistence and reporting
12. ACL abuse, mapped from BloodHound edges to the matching tool command
13. Extended privilege escalation via backup/restore privileges and credential hunting

Every multi-step block is split into its own searchable entry with its own explanation; see a
command's heading comment (`# 1. ...`) and caption (`#> ...`) in the Markdown source.

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/mimmocrazy/PiTty/main/install.sh | bash
```

This installs `git`, `python3` and `fzf` if missing (via `apt`, `brew`, `dnf` or `pacman`),
clones the repo into `~/.local/share/pitty`, links the `pitty` command into `~/.local/bin`, and
asks which language you want the playbooks in (English or Italiano). The choice is saved to
`~/.config/pitty/lang` and only asked once; set `PITTY_LANG=en` or `PITTY_LANG=it` before running
the installer to skip the prompt. Re-running the same command later updates the installation.

### Manual install

```bash
git clone https://github.com/mimmocrazy/PiTty.git ~/.local/share/pitty
ln -sf ~/.local/share/pitty/commands.py ~/.local/bin/pitty
chmod +x ~/.local/share/pitty/commands.py
```

Requires `python3` and [`fzf`](https://github.com/junegunn/fzf) on your `PATH`.

## Usage

```bash
pitty
```

| Key | Action |
|---|---|
| type anything | fuzzy search across category, title and command |
| `ENTER` | copy the selected command to the clipboard |
| `Ctrl-X` | set up a new target (name, IP, domain, hosts file, workspace folders) |
| `Ctrl-S` | switch between the Linux and Windows/AD playbook |
| `Ctrl-E` | open the source Markdown at the exact line, in `$EDITOR` |
| `Ctrl-P` | toggle preview layout (bottom / right) |
| `ESC` | quit |

Ctrl-X suspends the picker and walks you through a short wizard: pick an existing target or name
a new one, confirm its IP (autofilled from `/etc/hosts` when it recognizes a `<name>.htb` entry)
and domain, and it updates `/etc/hosts` (asks for `sudo`), optionally brings up a VPN, and creates
`<workspace>/<target>/{scans,files,exploits}`.

Two environment variables control where it looks (set them in your `~/.bashrc` / `~/.zshrc`):

| Variable | Default | Purpose |
|---|---|---|
| `PITTY_WORKSPACE_DIR` | `~/pentest` | Where target folders are created |
| `PITTY_VPN_DIR` | `~/VPNs` | Folder scanned for VPN configs: `*.ovpn` (OpenVPN) and `*.conf` (WireGuard) |

If `PITTY_VPN_DIR` contains at least one config and no tunnel is up, the wizard shows a numbered
list and starts the one you pick with `sudo openvpn --config ... --daemon` (log in
`/tmp/pitty-vpn.log`) or `sudo wg-quick up ...`. If the folder is missing or empty, the VPN step
is skipped. Example:

```bash
export PITTY_VPN_DIR="$HOME/htb-vpns"
```

Export the variables a command expects (`$IP`, `$DOMAIN`, `$USER`, `$PASS`, `$TUN0`, `$LPORT`,
etc.) before copying; see the "Definizione Variabili" section at the top of each playbook.
Highlighted `$VAR` tokens are things you export; highlighted `<placeholders>` are things you fill
in by hand.

Useful flags:

```bash
pitty --stats           # entry count per playbook; offers to update if a new version exists
pitty --update          # git pull the latest playbooks and code, then re-index
pitty --rebuild-cache   # force a re-index (normally automatic on file change)
pitty --delete          # uninstall: removes the command, install folder, cache and config (asks first)
```

## Extending it

The playbooks are plain Markdown, one pair per language: `manuals/it/Linux.md` and
`manuals/it/Windows.md` (the source of truth) plus `manuals/en/Linux.md` and
`manuals/en/Windows.md` (an English translation, kept best effort, same structure). Add a new
fenced ` ```bash ` block under any heading and PiTty picks it up on the next run (the cache
auto-invalidates on file change). Convention:

```markdown
# 1. Short action title
#> One-line explanation: what it does, when to reach for it, what to look at
actual-command --here
```

To use your own fork of the playbooks without the language subfolders, point
`PITTY_MANUALS_DIR` at a directory containing your own `Linux.md` and `Windows.md`; this
overrides the language selection entirely.

## Disclaimer

For authorized security testing, CTF competitions (HackTheBox, OSCP-style labs, academic exams)
and defensive or educational use only. You are responsible for how you use the techniques in
these playbooks; only against systems you own or are explicitly authorized to test.

## License

MIT, see [`LICENSE`](LICENSE).
