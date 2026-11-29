#!/usr/bin/env bash
# ==============================================================================
# PiTty installer
#
#   curl -fsSL https://raw.githubusercontent.com/mimmocrazy/PiTty/main/install.sh | bash
#
# Idempotent: safe to re-run. Re-running also acts as an updater (git pull).
# ==============================================================================
set -euo pipefail

REPO_URL="${PITTY_REPO_URL:-https://github.com/mimmocrazy/PiTty.git}"
INSTALL_DIR="${PITTY_INSTALL_DIR:-$HOME/.local/share/pitty}"
BIN_DIR="${PITTY_BIN_DIR:-$HOME/.local/bin}"
BIN_NAME="pitty"

C_GREEN='\033[1;38;5;150m'
C_CYAN='\033[1;38;5;111m'
C_RED='\033[1;38;5;203m'
C_DIM='\033[38;5;241m'
NC='\033[0m'

info()  { printf "  ${C_CYAN}➜${NC} %b\n" "$1"; }
ok()    { printf "  ${C_GREEN}✔${NC} %b\n" "$1"; }
err()   { printf "  ${C_RED}✖${NC} %b\n" "$1" >&2; }

# ------------------------------------------------------------------------------
# 1. Dipendenze
# ------------------------------------------------------------------------------
install_pkg() {
    local pkg="$1"
    if command -v apt-get >/dev/null 2>&1; then
        sudo apt-get update -qq && sudo apt-get install -y "$pkg"
    elif command -v brew >/dev/null 2>&1; then
        brew install "$pkg"
    elif command -v dnf >/dev/null 2>&1; then
        sudo dnf install -y "$pkg"
    elif command -v pacman >/dev/null 2>&1; then
        sudo pacman -S --noconfirm "$pkg"
    else
        return 1
    fi
}

check_dep() {
    local bin="$1" pkg="${2:-$1}"
    if command -v "$bin" >/dev/null 2>&1; then
        ok "$bin trovato"
        return 0
    fi
    info "$bin non trovato, provo a installarlo..."
    if install_pkg "$pkg"; then
        ok "$bin installato"
    else
        err "Impossibile installare $bin automaticamente."
        err "Installalo manualmente e rilancia questo script."
        exit 1
    fi
}

echo
printf "${C_GREEN}:: PiTty${NC} ${C_DIM}installer${NC}\n"
echo

check_dep git
check_dep python3
check_dep fzf

# Appunti: opzionale, ma senza un backend ENTER non può copiare il comando.
if ! command -v pbcopy >/dev/null 2>&1 && ! command -v wl-copy >/dev/null 2>&1 \
   && ! command -v xclip >/dev/null 2>&1 && ! command -v xsel >/dev/null 2>&1 \
   && ! command -v clip.exe >/dev/null 2>&1; then
    if [ -n "${WAYLAND_DISPLAY:-}" ]; then
        info "No clipboard tool found: install ${C_CYAN}wl-clipboard${NC} so ENTER can copy commands."
    else
        info "No clipboard tool found: install ${C_CYAN}xclip${NC} so ENTER can copy commands."
    fi
fi

# ------------------------------------------------------------------------------
# 2. Clone / aggiornamento repository
# ------------------------------------------------------------------------------
if [ -d "$INSTALL_DIR/.git" ]; then
    info "Installazione esistente trovata in $INSTALL_DIR, aggiorno..."
    git -C "$INSTALL_DIR" pull --ff-only
    ok "Repository aggiornato"
else
    info "Clono PiTty in $INSTALL_DIR..."
    mkdir -p "$(dirname "$INSTALL_DIR")"
    git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
    ok "Clonato"
fi

chmod +x "$INSTALL_DIR/commands.py"

# ------------------------------------------------------------------------------
# 3. Lingua dei playbook
# ------------------------------------------------------------------------------
LANG_CONFIG_DIR="$HOME/.config/pitty"
LANG_CONFIG_FILE="$LANG_CONFIG_DIR/lang"
mkdir -p "$LANG_CONFIG_DIR"

if [ -n "${PITTY_LANG:-}" ]; then
    echo "$PITTY_LANG" > "$LANG_CONFIG_FILE"
elif [ ! -f "$LANG_CONFIG_FILE" ]; then
    echo
    lang_choice=""
    if [ -r /dev/tty ]; then
        printf "  ${C_CYAN}?${NC} Playbook language ${C_DIM}[1] English  [2] Italiano${NC} (default 2): " > /dev/tty 2>/dev/null || true
        IFS= read -r lang_choice < /dev/tty 2>/dev/null || lang_choice=""
    fi
    case "$lang_choice" in
        1|[eE]*) echo en > "$LANG_CONFIG_FILE" ;;
        *)       echo it > "$LANG_CONFIG_FILE" ;;
    esac
    ok "Language set to $(cat "$LANG_CONFIG_FILE") (edit $LANG_CONFIG_FILE anytime, or set PITTY_LANG=en|it)"
fi

# ------------------------------------------------------------------------------
# 4. Entrypoint sul PATH
# ------------------------------------------------------------------------------
mkdir -p "$BIN_DIR"
ln -sf "$INSTALL_DIR/commands.py" "$BIN_DIR/$BIN_NAME"
ok "Comando '$BIN_NAME' collegato in $BIN_DIR"

echo
if ! echo ":$PATH:" | grep -q ":$BIN_DIR:"; then
    printf "  ${C_RED}!${NC} %s non è nel tuo PATH. Aggiungi questa riga al tuo .bashrc/.zshrc:\n" "$BIN_DIR"
    printf "      ${C_DIM}export PATH=\"\$PATH:%s\"${NC}\n" "$BIN_DIR"
    echo
fi

# Variabili $IP/$TARGET nella shell (una riga nel file rc, come nvm/zoxide)
"$BIN_DIR/$BIN_NAME" --install-shell || true

ok "Installazione completata, lancia: ${C_CYAN}$BIN_NAME${NC}"
printf "  ${C_DIM}Per aggiornare in futuro: rilancia questo stesso comando di installazione.${NC}\n"
echo
