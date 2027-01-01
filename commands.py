#!/usr/bin/env python3
"""
==============================================================================
:: PiTty: Penetration Testing + TTY cheatsheet for pentesters
Dual-Pane Interactive Cheatsheet powered by fzf & Markdown Playbooks
------------------------------------------------------------------------------
Architettura:
  - I manuali Markdown (manuals/Linux.md, manuals/Windows.md, bundlati accanto
    a questo script) vengono parsati UNA sola volta e indicizzati in una cache
    (~/.cache/pitty), rigenerata solo quando cambia l'mtime di un manuale.
  - Le anteprime fzf sono renderizzate al volo da un piccolo JSON per voce
    (niente re-parse del markdown): istantaneo, adattivo alla larghezza reale
    del pannello fzf.
  - Il corpo del comando resta ricercabile (è nella colonna visibile), i badge
    di categoria sono digitabili per filtrare (es. "Web", "PrivEsc", "AD").
  - Portabile: i manuali vengono cercati accanto allo script (dir "manuals/<lang>/",
    lingua scelta da PITTY_LANG o da ~/.config/pitty/lang, default "it"),
    override diretto possibile con la variabile d'ambiente PITTY_MANUALS_DIR.
==============================================================================
"""

import sys
import os
import re
import json
import shutil
import time
import getpass
import subprocess

# ----------------------------------------------------------------------------
# Palette "HTB Premium" (truecolor 24-bit) — verde firma HackTheBox + viola/rosso
# ----------------------------------------------------------------------------
def _fg(h):
    return f"\033[38;2;{int(h[1:3],16)};{int(h[3:5],16)};{int(h[5:7],16)}m"


def _bg(h):
    return f"\033[48;2;{int(h[1:3],16)};{int(h[3:5],16)};{int(h[5:7],16)}m"


# Emoji a doppia cella usati nel box (per calcolare la larghezza visibile reale)
_WIDE = {"💻", "🐧", "🪟", "📖"}
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def vlen(s):
    """Larghezza visibile (ignora ANSI, conta gli emoji a doppia cella come 2)."""
    s = _ANSI_RE.sub("", s)
    return sum(2 if ch in _WIDE else 1 for ch in s)


# Tavolozza base (hex HackTheBox)
HTB_GREEN   = "#9FEF00"   # verde firma HTB
HTB_GREEN_HI= "#C5F467"   # verde acceso (match / flags)
NAVY        = "#111927"   # testo scuro sui chip
TEXT        = "#DBDEE9"   # testo primario
TEXT_DIM    = "#A4B1CD"   # testo secondario / note
MUTED       = "#7187A8"   # preview comando in lista
DIMMER      = "#44506B"   # separatori / info
AZURE       = "#5CB2FF"
TEAL        = "#2EE7B6"
PURPLE      = "#9F8FFF"
RED         = "#FF5C7C"
ORANGE      = "#FFAF5C"
GOLD        = "#FFD36E"

NC   = "\033[0m"
BOLD = "\033[1m"
ITAL = "\033[3m"

# Alias semantici (riusati da tutte le funzioni di rendering)
C_HEADER = BOLD + _fg(AZURE)        # hint tasti secondari (Ctrl-S/Ctrl-P)
C_ACCENT = BOLD + _fg(HTB_GREEN)    # accento primario (💻, 📖, label)
C_TITLE  = _fg(TEXT)                # testo titoli
C_SUCC   = BOLD + _fg(HTB_GREEN)    # ENTER / successo
C_WARN   = _fg(GOLD)
C_DANGER = BOLD + _fg(RED)          # ESC
C_MUTED  = _fg(DIMMER)              # separatori
C_SUBTLE = _fg(TEXT_DIM)            # note / contesto
C_DIM    = _fg(MUTED)               # preview comando in lista / meta
C_CODE   = _fg(TEAL)

# --- Syntax highlighting (anteprima comandi) ---
CMD_BASE = _fg(TEXT)                # corpo comando
HL_TOOL  = BOLD + _fg(HTB_GREEN)    # nome del tool (primo token) -> verde HTB
HL_VAR   = _fg(TEAL)               # $IP, $USER, ${VAR}  (valori da esportare)
HL_PLACE = _fg(ORANGE)             # <TARGET>, <DB>  (da riempire a mano)
HL_COMM  = ITAL + _fg(MUTED)       # commenti
HL_PIPE  = _fg(PURPLE)             # pipe e redirezioni | > >> && ;

# --- Colore per categoria (badge in lista & chip in anteprima), hex HTB ---
CAT_COLORS = {
    "Setup": "#8698BD", "Recon": "#5CB2FF", "Triage": "#2EE7B6",
    "Web": "#9F8FFF", "Web-Exploit": "#C58FFF", "Enum": "#4A9EFF",
    "Shells": "#9FEF00", "Foothold": "#7BE05F", "Transfer": "#FFD36E",
    "Internal": "#38D9C0", "Credentials": "#5CE1E6", "PrivEsc": "#FF5C7C",
    "AD-Attacks": "#FFAF5C", "AD-ACL": "#FF8A5C", "Pivoting": "#B18AFF",
    "Cracking": "#FF6AC1", "Flags": "#C5F467",
}


def cat_color(badge):
    return CAT_COLORS.get(badge.strip(), PURPLE)


def badge_tag(badge_padded):
    """Badge testuale colorato per la lista (allineato)."""
    return f"{BOLD}{_fg(cat_color(badge_padded))}[{badge_padded}]{NC}"


def badge_chip(badge):
    """Chip con sfondo colorato (testo navy) per l'header dell'anteprima."""
    return f"{_bg(cat_color(badge))}{_fg(NAVY)}{BOLD} {badge.strip()} {NC}"


def _color_seg(seg, is_first=True, is_comment=False):
    """Colora un singolo segmento (già tagliato a larghezza) di comando."""
    if is_comment:
        return f"{HL_COMM}{seg}{NC}"
    s = seg
    # placeholder <...> (prima, così eventuali $ interni restano arancioni)
    s = re.sub(r"(<[^<>\s][^<>]*>)", lambda m: f"{HL_PLACE}{m.group(1)}{CMD_BASE}", s)
    # variabili $VAR / ${VAR}
    s = re.sub(r"(\$\{?[A-Za-z_][A-Za-z0-9_]*\}?)", lambda m: f"{HL_VAR}{m.group(1)}{CMD_BASE}", s)
    # pipe/redirezioni
    s = re.sub(r"(\s(?:\|\||&&|\||>>|>|;)\s)", lambda m: f"{HL_PIPE}{m.group(1)}{CMD_BASE}", s)
    # nome del tool = primo token (dopo eventuale sudo) -> verde HTB, solo sul 1° segmento
    if is_first:
        s = re.sub(
            r"^(\s*)(sudo\s+)?([A-Za-z0-9_][\w./-]*)",
            lambda m: f"{m.group(1)}{(HL_TOOL + 'sudo ' + CMD_BASE) if m.group(2) else ''}{HL_TOOL}{m.group(3)}{CMD_BASE}",
            s, count=1,
        )
    return f"{CMD_BASE}{s}{NC}"


def highlight_cmd(line):
    """Colora un'intera riga di comando (senza wrapping)."""
    s = line.rstrip("\n")
    return _color_seg(s, is_first=True, is_comment=s.strip().startswith("#"))


def _wrap_cmd(text, width):
    """Word-wrap a `width` colonne, con hard-break per token troppo lunghi."""
    if width < 8:
        width = 8
    words = text.split(" ")
    lines, cur = [], ""
    for w in words:
        while len(w) > width:
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(w[:width])
            w = w[width:]
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= width:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur or not lines:
        lines.append(cur)
    return lines

USER = getpass.getuser()

# Percorso reale dello script (risolve eventuali symlink, es. ~/.local/bin/pitty
# -> .../PiTty/commands.py), così "manuals/" si trova sempre accanto al
# repository reale indipendentemente da come il comando è stato invocato.
SCRIPT_PATH = os.path.realpath(__file__)
SCRIPT_DIR = os.path.dirname(SCRIPT_PATH)

STATE_FILE = f"/tmp/pitty_os_{USER}.txt"

LANG_CONFIG_FILE = os.path.expanduser("~/.config/pitty/lang")


def _detect_lang():
    """Lingua dei manuali: PITTY_LANG > file di config scritto da install.sh > 'it'."""
    env_lang = os.environ.get("PITTY_LANG", "").strip().lower()
    if env_lang in ("it", "en"):
        return env_lang
    try:
        with open(LANG_CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg_lang = f.read().strip().lower()
            if cfg_lang in ("it", "en"):
                return cfg_lang
    except OSError:
        pass
    return "it"


LANG = _detect_lang()

# UI chrome (hints, labels, errori): segue la lingua dei manuali.
_STRINGS = {
    "it": {
        "note_label": "Nota", "cmd_label": "Comando",
        "copy": "copia", "quit": "esci", "editor": "editor", "layout": "layout",
        "switch_os": "switch OS", "copied": "Copiato negli appunti!",
        "var_hint": 'export prima (vedi sez. "Definizione Variabili")',
        "place_hint": "da riempire a mano",
        "fzf_required": "'fzf' è richiesto per PiTty. Installa fzf (https://github.com/junegunn/fzf).",
        "entry_not_found": "Entry {id} non trovata.",
        "read_error": "Errore lettura {id}.",
        "cache_rebuilt": "Cache rigenerata in {dir}",
        "entries_word": "voci",
        "setup": "setup",
        "opts_label": "Opzioni",
        "copy_failed": "Nessun appunti disponibile: installa wl-clipboard o xclip. Comando salvato in {path}",
    },
    "en": {
        "note_label": "Note", "cmd_label": "Command",
        "copy": "copy", "quit": "quit", "editor": "editor", "layout": "layout",
        "switch_os": "switch OS", "copied": "Copied to clipboard!",
        "var_hint": 'export first (see the "Variable Definitions" section)',
        "place_hint": "fill in by hand",
        "fzf_required": "'fzf' is required for PiTty. Install fzf (https://github.com/junegunn/fzf).",
        "entry_not_found": "Entry {id} not found.",
        "read_error": "Error reading {id}.",
        "cache_rebuilt": "Cache rebuilt in {dir}",
        "entries_word": "entries",
        "setup": "setup",
        "opts_label": "Options",
        "copy_failed": "No clipboard available: install wl-clipboard or xclip. Command saved to {path}",
    },
}


def T(key, **kw):
    s = _STRINGS.get(LANG, _STRINGS["it"]).get(key, key)
    return s.format(**kw) if kw else s

# Manuali bundlati nel repository, organizzati per lingua (manuals/it, manuals/en).
# PITTY_MANUALS_DIR permette di puntare a una copia propria (es. un fork con
# playbook aggiuntivi) senza sottocartelle di lingua, bypassando LANG.
_CUSTOM_MANUAL_DIR = os.environ.get("PITTY_MANUALS_DIR")
if _CUSTOM_MANUAL_DIR:
    MANUAL_DIR = _CUSTOM_MANUAL_DIR
    LINUX_MD   = os.path.join(MANUAL_DIR, "Linux.md")
    WINDOWS_MD = os.path.join(MANUAL_DIR, "Windows.md")
else:
    MANUAL_DIR = os.path.join(SCRIPT_DIR, "manuals", LANG)
    _FALLBACK_DIR = os.path.join(SCRIPT_DIR, "manuals", "it")

    def _resolve_manual(name):
        p = os.path.join(MANUAL_DIR, name)
        if os.path.exists(p):
            return p
        return os.path.join(_FALLBACK_DIR, name)

    LINUX_MD   = _resolve_manual("Linux.md")
    WINDOWS_MD = _resolve_manual("Windows.md")

CACHE_DIR  = os.path.expanduser(os.environ.get("PITTY_CACHE_DIR", "~/.cache/pitty"))
META_DIR   = os.path.join(CACHE_DIR, "meta")   # 1 json per voce (render anteprima dinamico)
CODE_DIR   = os.path.join(CACHE_DIR, "code")   # 1 file per voce (comando grezzo per copia)
STAMP_FILE = os.path.join(CACHE_DIR, "stamp.json")
LIST_TPL   = os.path.join(CACHE_DIR, "list_{}.tsv")


# ============================================================================
#  STATO OS (linux/windows)
# ============================================================================
def get_current_os():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                val = f.read().strip().lower()
                if val in ("linux", "windows"):
                    return val
        except Exception:
            pass
    return "linux"


def set_current_os(os_name):
    try:
        with open(STATE_FILE, "w") as f:
            f.write(os_name.lower())
    except Exception:
        pass


# ============================================================================
#  PARSING DEI MANUALI  (logica invariata, collaudata)
# ============================================================================
def clean_header(text):
    text = re.sub(r"^#+\s*", "", text)
    text = re.sub(r"^[0-9]+(\.[0-9]+)*\.?\s*", "", text)
    text = re.sub(r"[*_~`]", "", text)
    return text.strip()


def is_descriptive_comment(comment):
    lower = comment.lower().strip()
    desc_prefixes = [
        # italiano
        "output", "esecuzione", "lancia", "estrae", "scansione",
        "se trovi", "test rapido", "fondamentale", "nota:", "preparazione",
        "attenzione", "ricorda", "verifica", "risultato",
        # english (manuals/en best-effort translation)
        "run", "execution", "launches", "extracts", "scan",
        "if you find", "quick test", "critical", "note:", "preparation",
        "warning", "remember", "check", "result",
    ]
    return any(lower.startswith(p) for p in desc_prefixes)


def split_code_block(code_text, base_title, base_desc, category):
    """Divide un blocco ```bash in voci.

    Convenzione commenti:
      `# Azione`   -> titolo/azione della voce (come prima)
      `#> Spiega`  -> DIDASCALIA dedicata (campo Nota): cosa fa / a cosa serve /
                      cosa guardare. Non entra nel titolo. (anche `#:`)
      `#- -x : …`  -> una OPZIONE/flag del comando e la sua spiegazione (campo
                      Opzioni). Una riga per flag. Non entra nel titolo/Nota.
    """
    lines = code_text.splitlines()
    chunks = []  # (comment, caption, opts, code)
    current_comment = ""
    current_caption = ""
    current_opts = []
    current_code = []

    def flush():
        nonlocal current_comment, current_caption, current_opts, current_code
        if current_code:
            chunks.append((current_comment, current_caption, list(current_opts),
                           "\n".join(current_code).strip()))
        current_comment = ""
        current_caption = ""
        current_opts = []
        current_code = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush()
            continue

        # Opzione/flag dedicata (#- flag : spiegazione)
        if stripped.startswith("#-"):
            opt = stripped[2:].strip()
            if opt:
                current_opts.append(opt)
            continue

        # Didascalia dedicata (#> ... oppure #: ...)
        if stripped.startswith("#>") or stripped.startswith("#:"):
            cap = stripped[2:].strip()
            if cap:
                current_caption = cap if not current_caption else (current_caption + " " + cap)
            continue

        if stripped.startswith("#"):
            if current_code:
                flush()
            clean_c = re.sub(r"^#+\s*[-–—:]*\s*", "", stripped)
            clean_c = re.sub(r"\s*[-–—:]+\s*$", "", clean_c)
            clean_c = re.sub(r"^[0-9]+\.\s*", "", clean_c).strip()
            if clean_c:
                current_comment = clean_c if not current_comment else (current_comment + " - " + clean_c)
        else:
            current_code.append(line)

    flush()

    results = []
    if len(chunks) <= 1:
        if chunks:
            comment, caption, opts, cd = chunks[0]
        else:
            comment, caption, opts, cd = "", "", [], code_text.strip()
        cm = comment if comment else base_desc
        t = base_title
        if base_title.lower().strip() == category.lower().strip() and cm:
            t = cm
        desc = caption if caption else (cm or base_desc)
        results.append({"title": t, "desc": desc, "code": cd, "opts": opts})
    else:
        for comment, caption, opts, code in chunks:
            if not code:
                continue
            sub_title = base_title
            desc_text = base_desc

            b_clean = base_title.lower().strip()
            c_clean = category.lower().strip()
            cm_clean = comment.lower().strip()

            if comment:
                if (b_clean == c_clean or "setup iniziale" in b_clean or "definizione variabili" in b_clean
                        or "initial setup" in b_clean or "variable definitions" in b_clean):
                    sub_title = comment
                    desc_text = base_desc
                elif is_descriptive_comment(comment):
                    sub_title = base_title
                    desc_text = comment
                elif cm_clean.startswith(b_clean):
                    sub_title = comment
                else:
                    sub_title = f"{base_title} ➜ {comment}"
                    desc_text = comment

            # La didascalia dedicata ha sempre la precedenza come Nota
            if caption:
                desc_text = caption

            results.append({"title": sub_title, "desc": desc_text, "code": code, "opts": opts})
    return results


def parse_manual(filepath, os_name):
    if not os.path.exists(filepath):
        return []

    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()

    entries = []
    current_h2 = "General"
    current_h3 = ""
    current_h4 = ""
    in_triage = False

    i = 0
    while i < len(lines):
        raw_line = lines[i]
        line = raw_line.strip()
        clean_l = line.lstrip(">").strip() if line.startswith(">") else line

        if clean_l.startswith("## "):
            current_h2 = clean_header(clean_l)
            current_h3 = ""
            current_h4 = ""
            in_triage = "2. Service Triage" in clean_l
            i += 1
            continue
        elif clean_l.startswith("### "):
            current_h3 = clean_header(clean_l)
            current_h4 = ""
            i += 1
            continue
        elif clean_l.startswith("#### "):
            current_h4 = clean_header(clean_l)
            i += 1
            continue

        # Tabella Service Triage (Sezione 2)
        if in_triage and clean_l.startswith("|") and "---" not in clean_l and "Porta / Protocollo" not in clean_l:
            parts = [p.strip() for p in clean_l.split("|")[1:-1]]
            if len(parts) >= 3:
                port_proto = re.sub(r"[*_`]", "", parts[0]).strip()
                cmd_col = parts[1]
                notes = parts[2]
                cmds = re.findall(r"`([^`]+)`", cmd_col)
                if not cmds and cmd_col and not cmd_col.startswith("["):
                    cmds = [cmd_col]
                for cmd in cmds:
                    if cmd and not cmd.startswith("[[") and not cmd.startswith("http"):
                        entries.append({
                            "os": os_name, "category": "Service Triage",
                            "title": port_proto, "desc": notes, "code": cmd,
                            "line": i + 1, "file": filepath,
                        })
            i += 1
            continue

        # Blocchi di codice Markdown
        if line.startswith("```") and not line.startswith("```mermaid"):
            code_lines = []
            start_line = i + 1
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            code_text = "".join(code_lines).strip()

            desc_lines = []
            k = start_line - 2
            while k >= 0 and lines[k].strip() and not lines[k].strip().startswith("#") and not lines[k].strip().startswith(">"):
                desc_lines.insert(0, lines[k].strip())
                k -= 1
            desc = " ".join(desc_lines)

            title = current_h4 if current_h4 else (current_h3 if current_h3 else current_h2)
            category = current_h2

            if (code_text and not code_text.startswith("aliases:")
                    and "version: 2." not in code_text
                    and not code_text.startswith("alias ")
                    and "Definizione Variabili" not in title
                    and "Variable Definitions" not in title):
                for item in split_code_block(code_text, title, desc, category):
                    entries.append({
                        "os": os_name, "category": category,
                        "title": item["title"], "desc": item["desc"],
                        "code": item["code"], "opts": item.get("opts", []),
                        "line": start_line, "file": filepath,
                    })
        i += 1

    prefix = "lin" if os_name.lower() == "linux" else "win"
    for idx, e in enumerate(entries):
        e["id"] = f"{prefix}_{idx+1}"
    return entries


# ============================================================================
#  BADGE / CATEGORIE
# ============================================================================
BADGE_MAP = [
    ("Definizione Variabili", "Setup"),
    ("Variable Definitions", "Setup"),
    ("Setup Iniziale", "Setup"),
    ("Initial Setup", "Setup"),
    ("Network Reconnaissance", "Recon"),
    ("Service Triage", "Triage"),
    ("Web Recon", "Web"),
    ("Web Exploitation", "Web-Exploit"),
    ("Enumerazione Servizi", "Enum"),
    ("Service Enumeration", "Enum"),
    ("ACL Abuse", "AD-ACL"),
    ("Reverse Shells", "Shells"),
    ("Shell Access", "Shells"),
    ("Initial Access", "Foothold"),
    ("File Transfer", "Transfer"),
    ("Internal Reconnaissance", "Internal"),
    ("Internal Enumeration", "Credentials"),
    ("Privilege Escalation", "PrivEsc"),
    ("Windows Local Privilege", "PrivEsc"),
    ("Active Directory", "AD-Attacks"),
    ("Pivoting", "Pivoting"),
    ("Password Cracking", "Cracking"),
    ("Flags", "Flags"),
]


def format_category_badge(cat):
    cat = re.sub(r"^[0-9]+(\.[0-9]+)*\.?\s*", "", cat).strip()
    cat = re.sub(r"^🏷️\s*", "", cat).strip()
    for needle, short in BADGE_MAP:
        if needle.lower() in cat.lower():
            return short[:14]
    return cat[:14]


# ============================================================================
#  CACHE
# ============================================================================
def _stamp_now():
    st = {}
    for p in (LINUX_MD, WINDOWS_MD):
        try:
            st[p] = os.path.getmtime(p)
        except OSError:
            st[p] = 0
    return st


def cache_is_fresh():
    if not os.path.exists(STAMP_FILE):
        return False
    try:
        with open(STAMP_FILE) as f:
            old = json.load(f)
    except Exception:
        return False
    return old == _stamp_now()


def _render_preview_text(e, cols=92):
    """Anteprima ANSI, riquadro completo che manda a capo il comando al suo interno.

    `cols` = larghezza reale del pannello fzf ($FZF_PREVIEW_COLUMNS), così il box
    si adatta al layout (down/right) e a qualsiasi dimensione del terminale.
    """
    os_icon = "🐧 Linux" if e["os"] == "Linux" else "🪟 Windows / AD"
    badge = format_category_badge(e["category"])
    bar = _fg(cat_color(badge))
    title = e["title"]
    desc = e.get("desc", "")
    code = e["code"]
    file_path = os.path.basename(e.get("file", ""))
    line_num = e.get("line", 0)

    total = max(44, min(int(cols) - 1, 160))   # margine anti-wrap di bordo
    Ta = total - 7                              # larghezza testo comando nel box

    out = ["", "  " + badge_chip(badge)]
    for tl in _wrap_cmd(title, total - 4):
        out.append(f"  {C_TITLE}{BOLD}{tl}{NC}")
    out.append(f"  {C_DIM}{os_icon}   ·   {file_path}:{line_num}{NC}")
    out.append("")

    # --- Box comando a larghezza visibile esatta = total (bordo = colore categoria) ---
    top = f"  {bar}╭─{NC} {C_ACCENT}💻 {T('cmd_label')}{NC} {bar}"
    out.append(top + "─" * max(0, total - vlen(top) - 1) + f"╮{NC}")
    for cline in code.split("\n"):
        is_comment = cline.strip().startswith("#")
        for i, seg in enumerate(_wrap_cmd(cline, Ta)):
            colored = _color_seg(seg, is_first=(i == 0), is_comment=is_comment)
            left = f"  {bar}│{NC}  {colored}"
            out.append(left + " " * max(0, total - vlen(left) - 2) + f" {bar}│{NC}")
    bot = f"  {bar}╰"
    out.append(bot + "─" * max(0, total - vlen(bot) - 1) + f"╯{NC}")

    # --- Nota ---
    if desc and desc.strip() and desc.strip() != title.strip():
        out.append("")
        first = True
        for lw in _wrap_cmd(desc, total - 12):
            tag = f"  {C_ACCENT}📖 {T('note_label')}{NC}  " if first else "            "
            out.append(f"{tag}{C_SUBTLE}{lw}{NC}")
            first = False
    out.append("")

    # --- Opzioni (una riga per flag: "flag : spiegazione", da '#-' nel manuale) ---
    opts = e.get("opts") or []
    if opts:
        out.append(f"  {C_ACCENT}🧩 {T('opts_label')}{NC}")
        # colonna flag allineata alla flag piu' lunga (max 22), spiegazione a destra
        parsed = []
        for o in opts:
            if " : " in o:
                flag, expl = o.split(" : ", 1)
            elif ":" in o and o.index(":") < 24:
                flag, expl = o.split(":", 1)
            else:
                flag, expl = o, ""
            parsed.append((flag.strip(), expl.strip()))
        fw = min(max((vlen(f) for f, _ in parsed), default=0), 22)
        indent = 4 + fw + 2                       # rientro delle righe di continuazione
        expl_width = max(12, total - indent - 2)
        for flag, expl in parsed:
            gap = " " * max(2, fw - vlen(flag) + 2)
            head = f"    {HL_VAR}{flag}{NC}{gap}"
            if not expl:
                out.append(f"    {HL_VAR}{flag}{NC}")
                continue
            wrapped = _wrap_cmd(expl, expl_width) or [expl]
            out.append(f"{head}{C_SUBTLE}{wrapped[0]}{NC}")
            for cont in wrapped[1:]:
                out.append(f"{' ' * indent}{C_SUBTLE}{cont}{NC}")
        out.append("")

    # --- Legenda fill-in (solo se ci sono variabili/placeholder) ---
    has_var = bool(re.search(r"\$\{?[A-Za-z_]", code))
    has_place = bool(re.search(r"<[^<>\s][^<>]*>", code))
    if has_var or has_place:
        hints = []
        if has_var:
            hints.append(f"{HL_VAR}$VAR{NC}{C_DIM} = {T('var_hint')}{NC}")
        if has_place:
            hints.append(f"{HL_PLACE}<…>{NC}{C_DIM} = {T('place_hint')}{NC}")
        out.append("  " + f"{C_DIM}   ·   {NC}".join(hints))

    out.append(
        f"  {C_SUCC}❯ ENTER{NC} {C_SUBTLE}{T('copy')}{NC}  {C_MUTED}·{NC}  "
        f"{C_ACCENT}Ctrl-X{NC} {C_SUBTLE}{T('setup')}{NC}  {C_MUTED}·{NC}  "
        f"{C_ACCENT}Ctrl-E{NC} {C_SUBTLE}{T('editor')}{NC}  {C_MUTED}·{NC}  "
        f"{C_HEADER}Ctrl-S{NC} {C_SUBTLE}{T('switch_os')}{NC}  {C_MUTED}·{NC}  "
        f"{C_HEADER}Ctrl-P{NC} {C_SUBTLE}{T('layout')}{NC}  {C_MUTED}·{NC}  "
        f"{C_DANGER}ESC{NC} {C_SUBTLE}{T('quit')}{NC}"
    )
    return "\n".join(out)


def _render_list_line(e):
    """Riga lista fzf: id \\t  [badge]  <contesto · azione>  <preview comando dim>.

    Quando il titolo ha la forma 'Sezione ➜ sotto-passo', mostra il contesto in
    tono tenue e l'azione specifica in evidenza, così voci della stessa sezione
    restano distinguibili a colpo d'occhio (e ricercabili su entrambi i pezzi).
    """
    eid = e["id"]
    badge = format_category_badge(e["category"])
    title = e["title"]
    W = 55

    two_tone = False
    if " ➜ " in title:
        base, leaf = title.split(" ➜ ", 1)
        base_short = base if len(base) <= 22 else base[:21] + "…"
        visible = f"{base_short} · {leaf}"
        two_tone = True
    else:
        visible = title

    if len(visible) > W:
        visible = visible[:W - 1] + "…"
    pad = " " * max(0, W - len(visible))

    if two_tone and " · " in visible:
        b, l = visible.split(" · ", 1)
        title_field = f"{C_SUBTLE}{b} ·{NC} {C_TITLE}{l}{NC}{pad}"
    else:
        title_field = f"{C_TITLE}{visible}{NC}{pad}"

    code_preview = re.sub(r"\s+", " ", e["code"].replace("\n", " ; ")).strip()
    if len(code_preview) > 110:
        code_preview = code_preview[:109] + "…"

    return f"{eid}\t{badge_tag(f'{badge:<11}')}  {title_field}  {C_DIM}{code_preview}{NC}"


def build_cache():
    os.makedirs(META_DIR, exist_ok=True)
    os.makedirs(CODE_DIR, exist_ok=True)
    # pulizia vecchi file
    for d in (META_DIR, CODE_DIR):
        for fn in os.listdir(d):
            try:
                os.remove(os.path.join(d, fn))
            except OSError:
                pass

    datasets = {
        "linux": parse_manual(LINUX_MD, "Linux"),
        "windows": parse_manual(WINDOWS_MD, "Windows"),
    }

    for os_key, entries in datasets.items():
        list_lines = []
        for e in entries:
            list_lines.append(_render_list_line(e))
            meta = {
                "os": e["os"], "category": e["category"], "title": e["title"],
                "desc": e.get("desc", ""), "code": e["code"], "opts": e.get("opts", []),
                "file": os.path.basename(e["file"]), "line": e["line"],
            }
            with open(os.path.join(META_DIR, e["id"] + ".json"), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False)
            with open(os.path.join(CODE_DIR, e["id"] + ".txt"), "w", encoding="utf-8") as f:
                f.write(e["code"])
        with open(LIST_TPL.format(os_key), "w", encoding="utf-8") as f:
            f.write("\n".join(list_lines) + ("\n" if list_lines else ""))

    with open(STAMP_FILE, "w") as f:
        json.dump(_stamp_now(), f)


def ensure_cache():
    if not cache_is_fresh():
        build_cache()


# ============================================================================
#  AZIONI (chiamate dai bind fzf)
# ============================================================================
def list_entries(os_name):
    ensure_cache()
    path = LIST_TPL.format(os_name.lower())
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        sys.stdout.write(f.read())


def render_preview(entry_id):
    """Render dinamico dell'anteprima: legge il meta JSON e si adatta alla
    larghezza reale del pannello fzf ($FZF_PREVIEW_COLUMNS)."""
    ensure_cache()
    p = os.path.join(META_DIR, entry_id + ".json")
    if not os.path.exists(p):
        print(f"{C_DANGER}{T('entry_not_found', id=entry_id)}{NC}")
        return
    try:
        with open(p, "r", encoding="utf-8") as f:
            meta = json.load(f)
    except Exception:
        print(f"{C_DANGER}{T('read_error', id=entry_id)}{NC}")
        return
    try:
        cols = int(os.environ.get("FZF_PREVIEW_COLUMNS", "92"))
    except ValueError:
        cols = 92
    sys.stdout.write(_render_preview_text(meta, cols))


def _read_code(entry_id):
    p = os.path.join(CODE_DIR, entry_id + ".txt")
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            return f.read()
    return None


def _run_clip(cmd, data):
    try:
        r = subprocess.run(cmd, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        return r.returncode == 0
    except Exception:
        return False


def copy_to_clipboard(text):
    """Copia negli appunti provando i backend adatti alla sessione.
    Ritorna il nome del backend riuscito, oppure None se nessuno ha funzionato."""
    data = text.encode("utf-8")
    wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
    x11 = bool(os.environ.get("DISPLAY"))

    backends = []
    if sys.platform == "darwin":
        backends.append(("pbcopy", ["pbcopy"], data))
    if shutil.which("clip.exe"):  # WSL
        backends.append(("clip.exe", ["clip.exe"], text.encode("utf-16")))
    if wayland:
        backends.append(("wl-copy", ["wl-copy"], data))
    if x11:
        backends.append(("xclip", ["xclip", "-selection", "clipboard"], data))
        backends.append(("xsel", ["xsel", "--clipboard", "--input"], data))
    backends.append(("termux", ["termux-clipboard-set"], data))

    for name, cmd, payload in backends:
        if shutil.which(cmd[0]) and _run_clip(cmd, payload):
            return name

    # tmux: -w propaga anche agli appunti di sistema se il terminale lo permette
    if os.environ.get("TMUX") and shutil.which("tmux"):
        if _run_clip(["tmux", "load-buffer", "-w", "-"], data) or _run_clip(["tmux", "load-buffer", "-"], data):
            return "tmux"

    # OSC52 (SSH / terminali remoti): va scritta su /dev/tty, perché sotto fzf
    # lo stdout del comando non è il terminale. Non verificabile: ultimo tentativo.
    try:
        import base64
        b64 = base64.b64encode(data).decode("ascii")
        with open("/dev/tty", "w") as tty:
            tty.write(f"\033]52;c;{b64}\a")
        return "osc52"
    except Exception:
        return None


def handle_selection(entry_id):
    code = _read_code(entry_id)
    if code is not None:
        copy_to_clipboard(code)


def copy_transform(entry_id):
    """Per il bind ENTER: copia e stampa l'azione fzf con l'esito reale
    (prima mostrava sempre 'copiato' anche se nessun backend aveva funzionato)."""
    code = _read_code(entry_id)
    if code is None:
        return
    backend = copy_to_clipboard(code)
    if backend:
        print(f"change-header(  {C_SUCC}✔ {T('copied')} [{backend}]{NC})")
        return
    fallback = os.path.join(CACHE_DIR, "last_command.txt")
    try:
        with open(fallback, "w", encoding="utf-8") as f:
            f.write(code)
    except OSError:
        fallback = "?"
    print(f"change-header(  {C_DANGER}✖ {T('copy_failed', path=fallback)}{NC})")


def handle_open_editor(entry_id):
    ensure_cache()
    # Serve la riga/file reali: riparsa al volo solo per questa azione (rara).
    for e in parse_manual(LINUX_MD, "Linux") + parse_manual(WINDOWS_MD, "Windows"):
        if e["id"] == entry_id:
            editor = os.environ.get("EDITOR", "")
            if not editor or not shutil.which(editor):
                for cand in ("micro", "nano", "vim", "vi"):
                    if shutil.which(cand):
                        editor = cand
                        break
            if editor:
                subprocess.run([editor, f"+{e['line']}", e["file"]])
            return


# ============================================================================
#  CTRL-X: SETUP TARGET (porta dentro PiTty il wizard di "htb")
# ============================================================================
APP_CONFIG_FILE = os.path.expanduser("~/.config/pitty/config")


def _read_config():
    cfg = {}
    try:
        with open(APP_CONFIG_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    cfg[k.strip()] = v.strip()
    except OSError:
        pass
    return cfg


def _save_config(key, value):
    cfg = _read_config()
    cfg[key] = value
    os.makedirs(os.path.dirname(APP_CONFIG_FILE), exist_ok=True)
    with open(APP_CONFIG_FILE, "w", encoding="utf-8") as f:
        f.write("# PiTty settings. Environment variables with the same name take precedence.\n")
        for k, v in sorted(cfg.items()):
            f.write(f"{k}={v}\n")


def _setting(key, default):
    """Priorità: variabile d'ambiente > ~/.config/pitty/config > default."""
    return os.path.expanduser(os.environ.get(key) or _read_config().get(key) or default)


WORKSPACE_DIR = _setting("PITTY_WORKSPACE_DIR", "~/pentest")
VPN_DIR = _setting("PITTY_VPN_DIR", "~/VPNs")


def _get_tun0_ip():
    try:
        out = subprocess.run(["ip", "-4", "addr", "show", "dev", "tun0"],
                              capture_output=True, text=True, timeout=3).stdout
        m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", out)
        if m:
            return m.group(1)
    except Exception:
        pass
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr", "show"],
                              capture_output=True, text=True, timeout=3).stdout
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[1].startswith("tun"):
                return parts[3].split("/")[0]
    except Exception:
        pass
    return ""


def _known_ip_for(target, hosts_path="/etc/hosts"):
    """Cerca in /etc/hosts un IP già associato a '<target>.htb' (euristica HTB)."""
    dom = f"{target.lower()}.htb"
    try:
        with open(hosts_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                parts = s.split()
                if len(parts) >= 2 and dom in parts[1:]:
                    return parts[0]
    except OSError:
        pass
    return ""


def _sudo_ready():
    """True se sudo è utilizzabile. Se serve la password, la chiede col prompt
    nativo di sudo (niente schermate custom: il setup ora gira in linea nel
    terminale, non dentro una box, quindi non c'è più nulla da "sporcare")."""
    if subprocess.run(["sudo", "-n", "true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
        return True
    return subprocess.run(["sudo", "-v"]).returncode == 0


def _sudo_run(args, **kw):
    """Esegue `sudo <args>` in silenzio (nessun output sul terminale). Il ticket
    sudo è già stato ottenuto da _sudo_ready(), quindi qui basta -n (non-interattivo)."""
    return subprocess.run(["sudo", "-n"] + args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)


def _hosts_needs_change(ip, domain, hosts_path="/etc/hosts"):
    try:
        with open(hosts_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except OSError:
        return False
    dom_re = re.compile(r"\b" + re.escape(domain) + r"\b")
    return not any(l.strip() and not l.strip().startswith("#") and dom_re.search(l) and l.split()[0] == ip
                   for l in lines)


def _hosts_upsert(ip, domain, hosts_path="/etc/hosts", use_sudo=True):
    """Aggiunge/aggiorna 'ip domain' in /etc/hosts, senza interpolare input utente
    in una shell (niente injection): si legge/filtra/riscrive il file in Python,
    il comando sudo riceve il contenuto già pronto via stdin (ticket già ottenuto
    a parte da _sudo_ready, vedi sopra)."""
    try:
        with open(hosts_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except OSError:
        print(f"  {C_DANGER}✖{NC} " + ("Impossibile leggere /etc/hosts." if LANG == "it" else "Could not read /etc/hosts."))
        return

    dom_re = re.compile(r"\b" + re.escape(domain) + r"\b")

    def matches(l):
        s = l.strip()
        return bool(s) and not s.startswith("#") and dom_re.search(l)

    if any(matches(l) and l.split()[0] == ip for l in lines):
        msg = f"/etc/hosts: {ip} {domain} " + ("già presente" if LANG == "it" else "already present")
        print(f"  {C_WARN}➜{NC} {msg}")
        return

    new_lines = [l for l in lines if not matches(l)]
    new_lines.append(f"{ip}\t{domain}\n")

    if use_sudo and not _sudo_ready():
        print(f"  {C_DANGER}✖{NC} " + ("sudo richiesto per aggiornare /etc/hosts." if LANG == "it" else "sudo required to update /etc/hosts."))
        return

    try:
        if use_sudo:
            import tempfile
            with tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8", prefix="pitty_hosts_") as tmp:
                tmp.write("".join(new_lines))
            try:
                ok = _sudo_run(["cp", tmp.name, hosts_path]).returncode == 0
            finally:
                os.unlink(tmp.name)
            if not ok:
                raise OSError("sudo cp failed")
        else:
            with open(hosts_path, "w", encoding="utf-8") as f:
                f.write("".join(new_lines))
        msg = ("aggiornato" if LANG == "it" else "updated")
        print(f"  {C_SUCC}✔{NC} /etc/hosts {msg}: {ip} {domain}")
    except OSError:
        print(f"  {C_DANGER}✖{NC} " + ("Impossibile aggiornare /etc/hosts." if LANG == "it" else "Could not update /etc/hosts."))


def _git_repo_dir():
    return SCRIPT_DIR if os.path.isdir(os.path.join(SCRIPT_DIR, ".git")) else None


def _update_available(repo_dir, timeout=4):
    """True/False se il remote ha commit nuovi; None se non verificabile
    (niente rete, nessun upstream): in quel caso non si segnala nulla."""
    try:
        subprocess.run(["git", "-C", repo_dir, "fetch", "--quiet"], timeout=timeout, check=True,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        local = subprocess.run(["git", "-C", repo_dir, "rev-parse", "HEAD"],
                                capture_output=True, text=True, timeout=3).stdout.strip()
        remote = subprocess.run(["git", "-C", repo_dir, "rev-parse", "@{u}"],
                                 capture_output=True, text=True, timeout=3).stdout.strip()
        if not local or not remote:
            return None
        return local != remote
    except Exception:
        return None


def run_update():
    repo_dir = _git_repo_dir()
    if not repo_dir:
        print(f"  {C_DANGER}✖{NC} " + ("Installazione non gestita da git: aggiorna a mano." if LANG == "it"
                                       else "Not a git checkout: update manually."))
        return
    behind = _update_available(repo_dir, timeout=8)
    if behind is False:
        print(f"  {C_SUCC}✔{NC} " + ("Già aggiornato." if LANG == "it" else "Already up to date."))
        return
    if subprocess.run(["git", "-C", repo_dir, "pull", "--ff-only"]).returncode == 0:
        build_cache()
        print(f"  {C_SUCC}✔{NC} " + ("Aggiornato." if LANG == "it" else "Updated."))
    else:
        print(f"  {C_DANGER}✖{NC} " + ("Pull fallito: modifiche locali? Controlla con git." if LANG == "it"
                                       else "Pull failed: local changes? Check with git."))


def run_delete():
    """Disinstalla PiTty: symlink, cache, config e (solo se è l'installazione
    standard) la cartella del repo. Non tocca workspace, VPN o altri dati tuoi."""
    it = LANG == "it"
    install_dir = os.path.expanduser(os.environ.get("PITTY_INSTALL_DIR", "~/.local/share/pitty"))
    bin_dir = os.path.expanduser(os.environ.get("PITTY_BIN_DIR", "~/.local/bin"))
    link = os.path.join(bin_dir, "pitty")

    targets = []
    if os.path.islink(link) and os.path.realpath(link) == SCRIPT_PATH:
        targets.append(link)
    custom_checkout = None
    if os.path.realpath(SCRIPT_DIR) == os.path.realpath(install_dir):
        targets.append(SCRIPT_DIR)
    else:
        custom_checkout = SCRIPT_DIR
    for extra in (CACHE_DIR, os.path.dirname(LANG_CONFIG_FILE), STATE_FILE):
        if os.path.exists(extra):
            targets.append(extra)

    if not targets:
        print(f"  {C_WARN}➜{NC} " + ("Niente da rimuovere." if it else "Nothing to remove."))
        return

    print(f"\n  {BOLD}" + ("Verrà rimosso:" if it else "This will be removed:") + f"{NC}")
    for t in targets:
        print(f"    {C_DANGER}✖{NC} {t}")
    if custom_checkout:
        note = ("Installazione in una cartella personalizzata, NON viene toccata: "
                if it else "Custom install location, left untouched: ")
        print(f"\n  {C_WARN}➜{NC} {note}{custom_checkout}")
    print(f"\n  {C_SUBTLE}" + ("Workspace, config VPN e manuali tuoi restano intatti." if it
                              else "Your workspace, VPN configs and own manuals are left intact.") + f"{NC}")

    q = "Procedere? [y/N]: " if not it else "Procedere? [s/N]: "
    try:
        ans = input(f"\n  {C_HEADER}➜{NC} {q}").strip().lower()
    except (EOFError, KeyboardInterrupt):
        ans = ""
    if ans not in ("y", "yes", "s", "si", "sì"):
        print(f"  {C_WARN}➜{NC} " + ("Annullato." if it else "Cancelled."))
        return

    _remove_shell_hook()
    for t in targets:
        try:
            if os.path.islink(t) or os.path.isfile(t):
                os.remove(t)
            else:
                shutil.rmtree(t)
        except OSError as e:
            print(f"  {C_DANGER}✖{NC} {t}: {e}")
    print(f"  {C_SUCC}✔{NC} " + ("PiTty disinstallato." if it else "PiTty uninstalled."))


SETTINGS_SENTINEL = "__PITTY_SETTINGS__"


def _input_with_settings_key(prompt):
    """input() in cui Ctrl-E restituisce SETTINGS_SENTINEL (via binding readline,
    ripristinato subito dopo). Dove readline non c'è, funziona come input()."""
    try:
        import readline
    except ImportError:
        return input(prompt)
    try:
        readline.parse_and_bind(r'"\C-e": "\C-a\C-k' + SETTINGS_SENTINEL + r'\C-m"')
    except Exception:
        pass
    try:
        return input(prompt)
    finally:
        try:
            readline.parse_and_bind(r'"\C-e": end-of-line')
        except Exception:
            pass


def _list_vpn_configs():
    if not os.path.isdir(VPN_DIR):
        return []
    return sorted(fn for fn in os.listdir(VPN_DIR) if fn.endswith((".ovpn", ".conf")))


VPN_LOG = "/tmp/pitty-vpn.log"


def _get_iface_ip(name):
    try:
        out = subprocess.run(["ip", "-4", "addr", "show", "dev", name],
                             capture_output=True, text=True, timeout=3).stdout
        m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", out)
        return m.group(1) if m else ""
    except Exception:
        return ""


def _connect_vpn():
    """Picker delle config in PITTY_VPN_DIR (.ovpn = OpenVPN, .conf = WireGuard),
    stampato in linea nel terminale. La connessione resta silenziosa (nessun
    output di openvpn/wg-quick sul terminale: openvpn scrive su VPN_LOG).
    Ritorna (ip, riga di stato)."""
    it = LANG == "it"
    configs = _list_vpn_configs()
    if not configs:
        return "", ""
    heading = f"Config VPN in {VPN_DIR}:" if it else f"VPN configs in {VPN_DIR}:"
    print(f"\n{BOLD}{heading}{NC}")
    for idx, fn in enumerate(configs, 1):
        kind = "WireGuard" if fn.endswith(".conf") else "OpenVPN"
        print(f"  {C_ACCENT}[{idx}]{NC} {C_TITLE}{fn}{NC} {C_DIM}({kind}){NC}")
    prompt = (f"Seleziona [1-{len(configs)}] o INVIO per saltare: " if it
              else f"Select [1-{len(configs)}] or ENTER to skip: ")
    try:
        choice = input(f"{C_HEADER}➜{NC} {prompt}").strip()
    except (EOFError, KeyboardInterrupt):
        return "", ""
    if not choice or not choice.isdigit() or not (1 <= int(choice) <= len(configs)):
        return "", ""

    fn = configs[int(choice) - 1]
    path = os.path.join(VPN_DIR, fn)

    if not _sudo_ready():
        return "", f"{C_DANGER}✖{NC} VPN: " + ("sudo non disponibile" if it else "sudo unavailable")

    wireguard = fn.endswith(".conf")
    connecting = ("Connessione a " if it else "Connecting to ") + f"{fn}..."
    print(f"{C_WARN}{connecting}{NC}")
    if wireguard:
        iface = os.path.splitext(fn)[0]
        _sudo_run(["wg-quick", "up", path])
        check = lambda: _get_iface_ip(iface)
    else:
        _sudo_run(["openvpn", "--config", path, "--daemon", "--log", VPN_LOG])
        check = _get_tun0_ip

    ip = ""
    for _ in range(40):  # fino a ~20 s
        time.sleep(0.5)
        ip = check()
        if ip:
            break
    if ip:
        return ip, f"{C_SUCC}✔{NC} VPN: {fn}"
    if not wireguard:
        _sudo_run(["pkill", "-f", f"openvpn --config {path}"])  # niente tentativi in loop in background
    hint = (f"vedi {VPN_LOG}" if not wireguard else f"prova: sudo wg-quick up {path}") if it else \
           (f"see {VPN_LOG}" if not wireguard else f"try: sudo wg-quick up {path}")
    return "", f"{C_DANGER}✖{NC} VPN {fn}: " + ("non connessa, " if it else "not connected, ") + hint


def _setting_source(key):
    if os.environ.get(key):
        return "env"
    return "config" if _read_config().get(key) else "default"


def run_settings():
    """Impostazioni, stampate in linea nel terminale (Ctrl-E dal primo passo
    del setup). Salva in ~/.config/pitty/config (lingua in ~/.config/pitty/lang).
    Una variabile d'ambiente con lo stesso nome ha comunque la precedenza."""
    global WORKSPACE_DIR, VPN_DIR
    it = LANG == "it"
    while True:
        def tag(key):
            if _setting_source(key) == "env":
                return f" {C_WARN}" + ("(da variabile d'ambiente)" if it else "(from env variable)") + f"{NC}"
            return ""
        lang_tag = f" {C_WARN}" + ("(variabile d'ambiente)" if it else "(environment variable)") + f"{NC}" if os.environ.get("PITTY_LANG") else ""
        print(f"\n{BOLD}" + ("Impostazioni" if it else "Settings") + f"{NC}")
        print(f"  {C_ACCENT}[1]{NC} " + f"{('Lingua' if it else 'Language'):<13}" + f": {C_TITLE}{LANG}{NC}{lang_tag}")
        print(f"  {C_ACCENT}[2]{NC} " + f"{'Workspace':<13}" + f": {C_TITLE}{WORKSPACE_DIR}{NC}{tag('PITTY_WORKSPACE_DIR')}")
        print(f"  {C_ACCENT}[3]{NC} " + f"{('Cartella VPN' if it else 'VPN folder'):<13}" + f": {C_TITLE}{VPN_DIR}{NC}{tag('PITTY_VPN_DIR')}")
        print(f"  {C_DIM}" + ("Salvate in ~/.config/pitty/config" if it else "Saved in ~/.config/pitty/config") + f"{NC}")
        try:
            raw = input(f"{C_HEADER}➜{NC} " + ("Numero da modificare, INVIO per tornare: " if it else "Number to change, ENTER to go back: ")).strip()
        except (EOFError, KeyboardInterrupt):
            return
        if not raw:
            return
        if raw == "1":
            try:
                v = input(f"{C_HEADER}➜{NC} " + ("Lingua [it/en]: " if it else "Language [it/en]: ")).strip()
            except (EOFError, KeyboardInterrupt):
                v = ""
            if v and v.lower() in ("it", "en"):
                os.makedirs(os.path.dirname(LANG_CONFIG_FILE), exist_ok=True)
                with open(LANG_CONFIG_FILE, "w", encoding="utf-8") as f:
                    f.write(v.lower() + "\n")
                print(f"{C_SUCC}✔{NC} " + ("Lingua salvata: vale dal prossimo avvio." if it else "Language saved: applies on next launch."))
        elif raw in ("2", "3"):
            key = "PITTY_WORKSPACE_DIR" if raw == "2" else "PITTY_VPN_DIR"
            cur = WORKSPACE_DIR if raw == "2" else VPN_DIR
            try:
                v = input(f"{C_HEADER}➜{NC} " + (f"Nuovo percorso [{cur}]: " if it else f"New path [{cur}]: ")).strip()
            except (EOFError, KeyboardInterrupt):
                v = ""
            if v:
                _save_config(key, v)
                WORKSPACE_DIR = _setting("PITTY_WORKSPACE_DIR", "~/pentest")
                VPN_DIR = _setting("PITTY_VPN_DIR", "~/VPNs")
                print(f"{C_SUCC}✔{NC} " + ("Salvato." if it else "Saved."))


ENV_FILE = os.path.expanduser("~/.config/pitty/env")

SHELL_INIT = r'''# PiTty: load TARGET/IP/DOMAIN/TUN0 saved by the Ctrl-X setup into this shell
export PITTY_SHELL_INIT=1
# Reload the saved env only when the file actually changed: this keeps live
# propagation across terminals (Ctrl-X setup/clear rewrites it) without wiping
# a variable (e.g. IP) the user exported by hand on every single prompt.
_pitty_sync() {
  local f="$HOME/.config/pitty/env" m
  [ -f "$f" ] || return
  m=$(stat -c %Y "$f" 2>/dev/null)
  [ -z "$m" ] && { . "$f"; return; }          # stat unavailable: classic behaviour
  [ "$m" = "$_PITTY_ENV_MTIME" ] && return     # unchanged: leave variables alone
  _PITTY_ENV_MTIME=$m
  . "$f"
}
if [ -n "$ZSH_VERSION" ]; then
  autoload -Uz add-zsh-hook 2>/dev/null && add-zsh-hook precmd _pitty_sync
elif [ -n "$BASH_VERSION" ]; then
  PROMPT_COMMAND="_pitty_sync${PROMPT_COMMAND:+;$PROMPT_COMMAND}"
fi
_pitty_sync
'''


RC_MARK = "# >>> pitty shell init >>>"
RC_END = "# <<< pitty shell init <<<"


def _rc_files():
    shell = os.path.basename(os.environ.get("SHELL", ""))
    name = ".zshrc" if shell == "zsh" else ".bashrc"
    return [os.path.expanduser("~/" + name)]


def install_shell():
    """Aggiunge (una volta) il gancio al file rc della shell, come fanno nvm/zoxide."""
    it = LANG == "it"
    for rc in _rc_files():
        try:
            text = open(rc, encoding="utf-8").read() if os.path.exists(rc) else ""
            if RC_MARK in text:
                print(f"  {C_SUCC}✔{NC} " + (f"Già presente in {rc}" if it else f"Already in {rc}"))
                continue
            with open(rc, "a", encoding="utf-8") as f:
                f.write(f"\n{RC_MARK}\neval \"$(pitty --shell-init)\"\n{RC_END}\n")
            print(f"  {C_SUCC}✔{NC} " + (f"Aggiunto a {rc}. Apri un nuovo terminale." if it else f"Added to {rc}. Open a new terminal."))
        except OSError as e:
            print(f"  {C_DANGER}✖{NC} {rc}: {e}")


def _remove_shell_hook():
    for rc in _rc_files():
        try:
            text = open(rc, encoding="utf-8").read()
            if RC_MARK not in text:
                continue
            a, b = text.index(RC_MARK), text.index(RC_END) + len(RC_END)
            open(rc, "w", encoding="utf-8").write(text[:a].rstrip("\n") + "\n" + text[b:].lstrip("\n"))
        except (OSError, ValueError):
            pass


def clear_env():
    """Svuota le variabili del setup in TUTTE le shell: il gancio ricarica questo file
    a ogni prompt, quindi basta che contenga un 'unset'."""
    os.makedirs(os.path.dirname(ENV_FILE), exist_ok=True)
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        f.write("unset TARGET IP DOMAIN TUN0 TARGET_DIR\n")
    print(f"  {C_SUCC}✔{NC} " + ("Variabili del target azzerate." if LANG == "it" else "Target variables cleared."))


def _write_env_file(target, ip, domain, tun0, target_dir):
    import shlex
    os.makedirs(os.path.dirname(ENV_FILE), exist_ok=True)
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        for k, v in (("TARGET", target), ("IP", ip), ("DOMAIN", domain), ("TUN0", tun0), ("TARGET_DIR", target_dir)):
            f.write(f"export {k}={shlex.quote(v or '')}\n")


def _run_setup_inner():
    """Wizard interattivo (nome target, IP, dominio, /etc/hosts, VPN opzionale,
    cartella di lavoro), stampato in linea nel terminale invece che dentro una
    schermata/box dedicata: niente piu' clear-screen, niente piu' bordi da far
    combaciare con prompt lunghi, niente piu' output da nascondere. Ritorna
    True se il setup e' stato completato, False se annullato."""
    it = LANG == "it"
    os.makedirs(WORKSPACE_DIR, exist_ok=True)
    print(f"\n{BOLD}PiTty · Setup target{NC}\n")

    while True:
        existing = sorted(
            d for d in os.listdir(WORKSPACE_DIR)
            if os.path.isdir(os.path.join(WORKSPACE_DIR, d)) and not d.startswith(".")
        )
        if existing:
            label = "Target attivi:" if it else "Active targets:"
            print(f"{BOLD}{label}{NC}")
            for idx, name in enumerate(existing, 1):
                ip_hint = _known_ip_for(name)
                tag = f" {C_SUCC}({ip_hint}){NC}" if ip_hint else ""
                print(f"  {C_ACCENT}[{idx}]{NC} {C_TITLE}{name}{NC}{tag}")
            name_prompt = (f"Seleziona [1-{len(existing)}] o scrivi un nuovo nome: " if it
                           else f"Select [1-{len(existing)}] or type a new name: ")
        else:
            print("Nessun target attivo." if it else "No active targets yet.")
            name_prompt = "Nome target: " if it else "Target name: "
        print(f"{C_DIM}Ctrl-E " + ("impostazioni (cartelle, lingua, VPN)" if it
                                   else "settings (folders, language, VPN)") + f"{NC}")

        try:
            raw = _input_with_settings_key(f"{C_HEADER}➜{NC} {name_prompt}").strip()
        except (EOFError, KeyboardInterrupt):
            raw = None
        if raw == SETTINGS_SENTINEL:
            run_settings()
            os.makedirs(WORKSPACE_DIR, exist_ok=True)
            print()
            continue
        break
    if raw is None:
        print("Annullato." if it else "Cancelled.")
        return False
    target = existing[int(raw) - 1] if raw.isdigit() and existing and 1 <= int(raw) <= len(existing) else raw
    if not target:
        print(f"{C_DANGER}✖{NC} " + ("Nome target obbligatorio." if it else "Target name is required."))
        return False

    print(f"{C_HEADER}➜{NC} TARGET : {C_TITLE}{target}{NC}")

    known_ip = _known_ip_for(target)
    if it:
        ip_prompt = f"IP target [{known_ip}]: " if known_ip else "IP target: "
    else:
        ip_prompt = f"Target IP [{known_ip}]: " if known_ip else "Target IP: "
    try:
        raw_ip = input(f"{C_HEADER}➜{NC} {ip_prompt}").strip()
    except (EOFError, KeyboardInterrupt):
        print("Annullato." if it else "Cancelled.")
        return False
    ip = raw_ip or known_ip
    if not ip:
        print(f"{C_DANGER}✖{NC} " + ("IP obbligatorio." if it else "IP is required."))
        return False

    default_domain = f"{target.lower()}.htb"
    dom_prompt = f"Dominio [{default_domain}]: " if it else f"Domain [{default_domain}]: "
    try:
        raw_dom = input(f"{C_HEADER}➜{NC} {dom_prompt}").strip()
    except (EOFError, KeyboardInterrupt):
        print("Annullato." if it else "Cancelled.")
        return False
    domain = raw_dom or default_domain

    default_target_dir = os.path.join(WORKSPACE_DIR, target)
    home = os.path.expanduser("~")
    shown_default_dir = "~" + default_target_dir[len(home):] if default_target_dir.startswith(home + os.sep) else default_target_dir
    dir_prompt = (f"Cartella del target [{shown_default_dir}]: " if it else f"Target folder [{shown_default_dir}]: ")
    try:
        raw_dir = input(f"{C_HEADER}➜{NC} {dir_prompt}").strip()
    except (EOFError, KeyboardInterrupt):
        print("Annullato." if it else "Cancelled.")
        return False
    target_dir = os.path.expanduser(raw_dir) if raw_dir else default_target_dir
    try:
        for sub in ("scans", "files", "exploits"):
            os.makedirs(os.path.join(target_dir, sub), exist_ok=True)
    except OSError as e:
        print(f"{C_DANGER}✖{NC} " + (f"Cartella non valida: {e}" if it else f"Invalid folder: {e}"))
        return False

    tun0 = _get_tun0_ip()
    vpn_status = ""
    if not tun0 and _list_vpn_configs():
        tun0, vpn_status = _connect_vpn()

    if _hosts_needs_change(ip, domain):
        _sudo_ready()

    print(f"\n{C_WARN}" + ("Applico le modifiche..." if it else "Applying changes...") + f"{NC}")
    _hosts_upsert(ip, domain)

    _write_env_file(target, ip, domain, tun0, target_dir)

    print()
    if tun0:
        print(f"{C_HEADER}➜{NC} TUN0   : {C_SUCC}{tun0}{NC}")
    else:
        off = "non rilevato (VPN offline)" if it else "not detected (VPN offline)"
        print(f"{C_DANGER}✖{NC} TUN0   : {C_DANGER}{off}{NC}")
    print(f"{C_HEADER}➜{NC} PATH   : {C_TITLE}{target_dir}{NC}")
    if vpn_status:
        print(vpn_status)

    scans_label = "Scan nmap consigliati:" if it else "Suggested nmap scans:"
    print(f"\n{BOLD}{scans_label}{NC}")
    print(f"{C_DIM}nmap -sC -sV -Pn --min-rate 5000 -oN scans/initial.nmap {ip}{NC}")
    print(f"{C_DIM}nmap -p- --min-rate 5000 -Pn -oN scans/allports.nmap {ip} &{NC}")

    if not os.environ.get("PITTY_SHELL_INIT"):
        print(f"\n{C_WARN}" + ("Per avere $IP, $TARGET... nel terminale esegui una volta: pitty install-shell"
                                if it else
                                "To get $IP, $TARGET... in your shell run once: pitty install-shell") + f"{NC}")
    print()
    return True


def run_setup():
    """Salva lo stato del tty all'inizio e lo ripristina sempre all'uscita (anche con
    Ctrl-C, SIGTERM o SIGHUP): readline/getpass lo cambiano e, se il processo viene
    interrotto a metà, il terminale resterebbe senza icrnl/echo ('^M' al posto di Invio).
    Ritorna True/False come _run_setup_inner()."""
    import signal
    saved = None
    try:
        import termios
        if sys.stdin.isatty():
            saved = termios.tcgetattr(sys.stdin.fileno())
    except Exception:
        termios = None

    def _restore(*_):
        if saved is not None:
            try:
                termios.tcsetattr(sys.stdin.fileno(), termios.TCSANOW, saved)
            except Exception:
                pass

    def _on_signal(signum, _frame):
        _restore()
        sys.exit(128 + signum)

    for sig in (signal.SIGTERM, signal.SIGHUP):
        try:
            signal.signal(sig, _on_signal)
        except Exception:
            pass
    try:
        return _run_setup_inner()
    finally:
        _restore()


def toggle_os_transform():
    cur = get_current_os()
    new_os = "windows" if cur == "linux" else "linux"
    set_current_os(new_os)
    script_path = SCRIPT_PATH
    prompt = "🪟 [Windows/AD] ❯ " if new_os == "windows" else "🐧 [Linux] ❯ "
    other = "Linux" if new_os == "windows" else "Windows"
    # Messaggio transitorio, breve: i tasti/azioni restano nel footer dell'anteprima,
    # qui non li ripetiamo per non duplicare la stessa riga due volte a schermo.
    header = f"  {C_HEADER}→ {other}{NC}"
    print(f"change-prompt({prompt})+change-header({header})+reload(python3 {script_path} --list {new_os})")


# ============================================================================
#  TUI
# ============================================================================
def run_interactive():
    if not shutil.which("fzf"):
        print(f"  {C_DANGER}✖{NC} {T('fzf_required')}")
        sys.exit(1)

    ensure_cache()
    set_current_os("linux")
    cur_os = "linux"
    script_path = SCRIPT_PATH

    prompt = "🐧 [Linux] ❯ "

    # Niente --header statico: i tasti/azioni sono già nel footer di ogni
    # anteprima (sotto), un header fisso in alto li duplicherebbe a schermo.
    # L'header resta disponibile solo per messaggi transitori (copiato, switch OS).

    # Anteprima: render dinamico leggero (legge 1 piccolo JSON, niente re-parse)
    # adattandosi alla larghezza reale del pannello.
    prev_cmd = f"python3 {script_path} --preview {{1}}"

    fzf_cmd = [
        "fzf",
        "--ansi",
        "--no-mouse",
        "--no-hscroll",
        "--delimiter=\\t",
        "--with-nth=2",
        f"--prompt={prompt}",
        f"--preview={prev_cmd}",
        "--preview-window=down,55%,border-top,wrap",
        f"--bind=enter:transform(python3 {script_path} --copy-transform {{1}})",
        f"--bind=ctrl-s:transform(python3 {script_path} --toggle-transform)",
        f"--bind=ctrl-x:execute(python3 {script_path} --setup)",
        f"--bind=ctrl-e:execute(python3 {script_path} --open-editor {{1}})",
        "--bind=ctrl-p:change-preview-window(right,60%,border-left,wrap|down,55%,border-top,wrap)",
        "--bind=ctrl-u:preview-half-page-up",
        "--bind=ctrl-d:preview-half-page-down",
        # a ogni nuova ricerca riposiziona il cursore sul primo risultato
        "--bind=change:first",
        "--bind=ctrl-q:abort",
        "--layout=reverse",
        # niente --height: fzf usa lo schermo alternato (fullscreen immersivo),
        # nasconde la riga di comando che ha lanciato PiTty e ripristina il
        # terminale così com'era all'uscita.
        "--border=rounded",
        "--border-label=  PiTty  ",
        "--info=inline",
        "--pointer=❯",
        "--marker=✓",
        "--tiebreak=begin,index",
        "--color=fg:#DBDEE9,fg+:#FFFFFF,bg:-1,bg+:#18212F,hl:#9FEF00,hl+:#C5F467,"
        "border:#2F3B54,label:#9FEF00,prompt:#9FEF00,pointer:#9FEF00,marker:#9FEF00,"
        "spinner:#9FEF00,header:#8698BD,info:#44506B,gutter:-1,query:#DBDEE9",
    ]

    try:
        p_list = subprocess.Popen(["python3", script_path, "--list", cur_os], stdout=subprocess.PIPE)
        p_fzf = subprocess.Popen(fzf_cmd, stdin=p_list.stdout)
        p_list.stdout.close()
        p_fzf.communicate()
    except KeyboardInterrupt:
        pass


# ============================================================================
#  ENTRYPOINT
# ============================================================================
def main():
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if arg == "--list":
            list_entries(sys.argv[2] if len(sys.argv) > 2 else "linux")
            return
        elif arg == "--preview":
            if len(sys.argv) > 2:
                render_preview(sys.argv[2])
            return
        elif arg == "--toggle-transform":
            toggle_os_transform()
            return
        elif arg == "--copy-transform":
            if len(sys.argv) > 2:
                copy_transform(sys.argv[2])
            return
        elif arg == "--copy":
            if len(sys.argv) > 2:
                handle_selection(sys.argv[2])
            return
        elif arg == "--open-editor":
            if len(sys.argv) > 2:
                handle_open_editor(sys.argv[2])
            return
        elif arg == "--setup":  # usato da Ctrl-X dentro fzf: torna a fzf alla fine
            run_setup()
            return
        elif arg == "setup":  # invocato a mano dalla shell: poi apre pitty normale
            if run_setup():  # solo se il setup è stato completato (non annullato)
                run_interactive()
            return
        elif arg in ("--rebuild-cache", "--rebuild", "rebuild-cache", "rebuild"):
            build_cache()
            print(f"{C_SUCC}✔{NC} {T('cache_rebuilt', dir=CACHE_DIR)}")
            return
        elif arg in ("--clear", "clear"):
            clear_env()
            return
        elif arg in ("--install-shell", "install-shell"):
            install_shell()
            return
        elif arg == "--shell-init":
            print(SHELL_INIT, end="")
            return
        elif arg in ("--update", "update"):
            run_update()
            return
        elif arg in ("--delete", "delete"):
            run_delete()
            return
        elif arg in ("--stats", "--count", "stats", "count"):
            ensure_cache()
            for os_key in ("linux", "windows"):
                n = 0
                p = LIST_TPL.format(os_key)
                if os.path.exists(p):
                    with open(p) as f:
                        n = sum(1 for _ in f)
                print(f"{C_ACCENT}{os_key:<8}{NC} {C_TITLE}{n}{NC} {T('entries_word')}")
            repo_dir = _git_repo_dir()
            if repo_dir and _update_available(repo_dir, timeout=3):
                msg = "Aggiornamento disponibile!" if LANG == "it" else "Update available!"
                print(f"\n  {C_WARN}➜{NC} {BOLD}{msg}{NC}")
                q = "Eseguire 'pitty update' ora? [Y/n]: " if LANG == "it" else "Run 'pitty update' now? [Y/n]: "
                try:
                    ans = input(f"  {C_HEADER}➜{NC} {q}").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    ans = "n"
                if ans in ("", "y", "s", "si", "sì", "yes"):
                    run_update()
            return

    run_interactive()


if __name__ == "__main__":
    main()
