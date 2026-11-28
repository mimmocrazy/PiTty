# 🟢 PiTty

**Pretty TTY** — a fast, fullscreen, fuzzy-searchable command cheatsheet for pentesters, built on
[`fzf`](https://github.com/junegunn/fzf) and two deeply-detailed Markdown playbooks (Linux and
Windows/Active Directory).

Stop grepping through old notes mid-engagement. Type a few letters — `sqlmap`, `bloodyAD`,
`dacledit`, `SeBackup`, `kerberoast` — get the exact command, a one-line explanation of *why* it
matters, and copy it to your clipboard in one keystroke.

```
  ❯ sqlmap
  ┌────────────────────────────────────────────────────────────────────────────────┐
  │ [Web-Exploit]  sqlmap — Automazione... · Shell SQL + os-shell                   │
  │ [Web-Exploit]  sqlmap — Automazione... · Dump mirato / tutto il DB             │
  │ [Web-Exploit]  sqlmap — Automazione... · Bypass WAF con tamper                 │
  └────────────────────────────────────────────────────────────────────────────────┘
  ╭─ 💻 Comando ─────────────────────────────────────────────────────────────────╮
  │  sqlmap -r req.txt --batch --os-shell                                        │
  ╰────────────────────────────────────────────────────────────────────────────────╯
  📖 Nota  `--os-shell` carica una webshell e dà RCE sul server: il salto da
           SQLi a shell di sistema
  ❯ ENTER copia · Ctrl-E editor · Ctrl-S switch OS · ESC esci
```

## Why

Every pentest cheatsheet eventually becomes an unsearchable wall of Markdown. PiTty keeps the
Markdown (so it's still readable, editable, versionable, and Obsidian-friendly) but puts a real
search engine and a premium terminal UI in front of it:

- **474 commands** across Linux and Windows/AD, organized by attack phase.
- **Fuzzy search over the whole command**, not just the heading — searching `nxc` or `dacledit`
  actually finds something.
- **Every command has a one-line "why"**, not just a title — so you remember *when* to reach for
  it six months later.
- **Instant, adaptive preview** — the box always fits your terminal width, however you resize it.
- **Zero network calls, zero telemetry.** It's a `fzf` wrapper over local Markdown files.

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/mimmocrazy/PiTty/main/install.sh | bash
```

This installs `git`, `python3` and `fzf` if missing (via `apt`/`brew`/`dnf`/`pacman`), clones the
repo into `~/.local/share/pitty`, and links the `pitty` command into `~/.local/bin`. Re-run the
same one-liner any time to update.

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
| type anything | fuzzy-search across category, title and the command itself |
| `ENTER` | copy the selected command to your clipboard |
| `Ctrl-S` | switch between the Linux and Windows/AD playbook |
| `Ctrl-E` | open the source Markdown at the exact line, in `$EDITOR` |
| `Ctrl-P` | toggle preview layout (bottom / right) |
| `ESC` | quit |

Export the variables a command expects (`$IP`, `$DOMAIN`, `$USER`, `$PASS`, `$TUN0`, `$LPORT`, …)
before copying — see the *"Definizione Variabili"* section of each playbook. Highlighted `$VAR`
tokens are things you export; highlighted `<placeholders>` are things you fill in by hand.

### Useful flags

```bash
pitty --stats           # entry count per playbook
pitty --rebuild-cache   # force a re-index (normally automatic on file change)
```

## What's inside

Two playbooks, written in Italian (commands and tool names stay in English where that's how
you'd actually type them), covering:

- **Linux**: recon & nmap pipelines, service triage (SMB/LDAP/SNMP/NFS/Redis/MySQL/…), full web
  exploitation (SQLi + sqlmap, command injection, SSRF, XSS, LFI/RFI + LFI2RCE, SSTI, XXE, file
  upload, JWT, insecure deserialization, Shellshock/Log4Shell), reverse shells & TTY
  stabilization, file transfer, internal enumeration, a 7-level privilege escalation ladder
  (GTFOBins, capabilities, cron/wildcard injection, NFS no_root_squash, docker/lxd, kernel CVEs),
  pivoting and password cracking.
- **Windows / Active Directory**: SMB/RPC/Kerberos/LDAP triage, foothold (MSSQL, SMB looting),
  shell access & Pass-the-Hash, a 6-level local privesc ladder (UAC bypass, potato family,
  unquoted services, AlwaysInstallElevated, LAPS), the full AD domain-dominance chain
  (BloodHound → ADCS/Certipy ESC1-ESC8 → RBCD → Shadow Credentials → gMSA → GPO abuse → DCSync),
  a BloodHound-edge-to-command map (`dacledit`, `owneredit`, `bloodyAD`, RBCD tooling), targeted
  Kerberoasting, and `SeBackupPrivilege`-based domain compromise.

Every multi-step block is split into individually searchable entries with their own explanation —
see a command's heading comment (`# 1. ...`) and its caption (`#> ...`) in the Markdown source if
you want to extend it yourself.

## Extending it

The playbooks are plain Markdown (`manuals/Linux.md`, `manuals/Windows.md`). Add a new fenced
` ```bash ` block under any heading; PiTty will pick it up next run (cache auto-invalidates on
file change). Convention:

```markdown
# 1. Short action title
#> One-line explanation: what it does / when to reach for it / what to look at
actual-command --here
```

Want your own fork of the playbooks without touching this repo? Point `PITTY_MANUALS_DIR` at your
own directory containing `Linux.md` and `Windows.md`.

## Disclaimer

For authorized security testing, CTF competitions (HackTheBox, OSCP-style labs, academic exams)
and defensive/educational use only. You are responsible for how you use the techniques in these
playbooks — only against systems you own or are explicitly authorized to test.

## License

MIT — see [`LICENSE`](LICENSE).
