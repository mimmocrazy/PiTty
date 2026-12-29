<p align="center"><img src="docs/logo.png" alt="PiTty logo" width="120"></p>
<h1 align="center">PiTty</h1>

**P**enetration **T**esting + **TTY**: a fuzzy-searchable pentest cheatsheet that lives in your terminal.
~470 commands for Linux and Windows/Active Directory, each with a one-line explanation. Type a few
letters, hit Enter, the command is in your clipboard.

![PiTty showing a Linux privilege escalation entry with its command and explanation](docs/screenshot.png)

[Install](#install) · [Keys](#keys) · [What's inside](#whats-inside) · [Configure](#configure) · [Extend](#extend)

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/mimmocrazy/PiTty/main/install.sh | bash
pitty
```

Installs `git`, `python3` and `fzf` if missing (apt, brew, dnf, pacman), clones to
`~/.local/share/pitty`, links `pitty` into `~/.local/bin` and asks once for the playbook language
(English or Italiano). Re-run the same line to update.

<details>
<summary>Manual install</summary>

```bash
git clone https://github.com/mimmocrazy/PiTty.git ~/.local/share/pitty
ln -sf ~/.local/share/pitty/commands.py ~/.local/bin/pitty
```

Needs `python3` and [`fzf`](https://github.com/junegunn/fzf) on your `PATH`.
</details>

## Keys

| Key | Action |
|---|---|
| type | fuzzy search over category, title and command (`sqlmap`, `dacledit`, `kerberoast`...) |
| `Enter` | copy the command |
| `Ctrl-X` | set up a target: name, IP, domain, `/etc/hosts`, VPN, workspace folders |
| `Ctrl-S` | switch Linux / Windows-AD |
| `Ctrl-E` | open the entry in `$EDITOR` at the exact line |
| `Ctrl-P` | move the preview (bottom / right) |
| `Esc` | quit |

Highlighted `$VAR` = export it first (`$IP`, `$DOMAIN`, `$USER`, `$PASS`, `$TUN0`, `$LPORT`...).
Highlighted `<placeholder>` = fill it in by hand.

```bash
pitty setup       # target setup wizard in your current shell, then launches pitty
pitty stats       # entry count, and offers to update when a new version exists
pitty update      # pull the latest playbooks and code
pitty clear       # unset $IP, $TARGET... in all terminals
pitty delete      # uninstall (asks first)
```

**Setup variables:** `pitty setup` (or `Ctrl-X` from inside pitty) asks for the target's name, IP, domain, folder
and VPN, then `$IP`, `$TARGET`, `$DOMAIN`, `$TUN0` and `$TARGET_DIR` are available in any terminal opened after
installing (the installer adds one line to your shell rc; if not, run `pitty install-shell`).

## What's inside

| Linux | Windows / Active Directory |
|---|---|
| Setup, nmap pipelines, service triage | Setup, nmap pipelines, service triage |
| Web recon and content discovery | Initial access, standalone and domain |
| Web exploitation: SQLi, SSRF, XSS, LFI/RFI, SSTI, XXE, upload, JWT, deserialization | Shells, remote access, Pass-the-Hash |
| Reverse shells, PTY, persistence | File transfer |
| File transfer, internal recon, lateral movement | Internal enumeration, credential hunting |
| Privilege escalation, 7 levels plus extended arsenal | Local privilege escalation, 6 levels |
| Pivoting, port forwarding | AD escalation: BloodHound, ADCS, RBCD, Shadow Credentials, DCSync |
| Password cracking, loot | BloodHound edge to tool command map (`dacledit`, `owneredit`, `bloodyAD`) |
| Service enumeration and brute force | `SeBackup`/`SeRestore`, flags and reporting |

Playbooks are in Italian and English; commands and tool names are always as you would type them.

## Configure

Press `Ctrl-E` on the first screen of the `Ctrl-X` setup to change language, workspace folder and VPN folder; they are saved to `~/.config/pitty/config`. Environment variables below do the same and take precedence.

| Variable | Default | Purpose |
|---|---|---|
| `PITTY_LANG` | `~/.config/pitty/lang` | `en` or `it` |
| `PITTY_WORKSPACE_DIR` | `~/pentest` | where `Ctrl-X` creates `<target>/{scans,files,exploits}` |
| `PITTY_VPN_DIR` | `~/VPNs` | folder with `*.ovpn` (OpenVPN) and `*.conf` (WireGuard); `Ctrl-X` lists them and starts the one you pick. No configs found, no VPN step |
| `PITTY_MANUALS_DIR` | bundled | your own folder with `Linux.md` and `Windows.md`, overrides the language |

```bash
export PITTY_VPN_DIR="$HOME/htb-vpns"   # in ~/.bashrc or ~/.zshrc
```

Copying uses `wl-copy` (Wayland), `xclip`/`xsel` (X11), `pbcopy` (macOS), `clip.exe` (WSL), tmux or
OSC52. If none works, PiTty says so and saves the command to `~/.cache/pitty/last_command.txt`.

## Extend

The playbooks are plain Markdown in `manuals/it/` and `manuals/en/` (Italian is the source, English
a best-effort translation). Add a `bash` block under any heading; PiTty re-indexes on the next run.

```markdown
# 1. Short action title
#> One line: what it does and when to use it
actual-command --here
```

## Disclaimer

For authorized security testing, CTFs (HackTheBox, OSCP-style labs, exams) and education only.
Use these techniques only on systems you own or have explicit permission to test.

## License

MIT, see [`LICENSE`](LICENSE).
