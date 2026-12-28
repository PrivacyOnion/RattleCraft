#!/usr/bin/env bash
# Install Rattlestone and its web panel on a Linux machine (Debian, Ubuntu...).
# Run it as your normal user, not root: it asks for sudo only when needed.
#
#   bash <(curl -fsSL <raw url of this file>)
#
# Safe to run again: it updates and keeps the world, settings and login.
set -euo pipefail

BRANCH="${BRANCH:-claude/awesome-archimedes-uxq2cz}"
REPO="${REPO:-https://github.com/PrivacyOnion/RattleCraft.git}"
HOME_DIR="${RATTLESTONE_DIR:-$HOME/rattlestone}"
PANEL_PORT="${PANEL_PORT:-8080}"
RATTLE_VERSION="v0.1.0-preview.2"

say() { printf '\n==> %s\n' "$*"; }

if [ "$(id -u)" = 0 ]; then
    echo "Lance ce script avec ton utilisateur normal, pas en root." >&2
    exit 1
fi

missing=()
for tool in git curl python3 cc; do
    command -v "$tool" >/dev/null || missing+=("$tool")
done
if [ ${#missing[@]} -gt 0 ]; then
    say "Installation de : ${missing[*]} (mot de passe sudo)"
    command -v apt-get >/dev/null || { echo "Installe d'abord : ${missing[*]}" >&2; exit 1; }
    sudo apt-get update
    sudo apt-get install -y git curl python3 build-essential
fi

if [ ! -x "$HOME/.rattle/current/rattle" ]; then
    say "Installation de Rattle $RATTLE_VERSION"
    curl -fsSL https://rattle-foundation.github.io/install.sh | sh -s -- --version "$RATTLE_VERSION"
fi
export PATH="$HOME/.rattle/current:$PATH"

mkdir -p "$HOME_DIR/server" "$HOME_DIR/backups"
if [ -d "$HOME_DIR/source/.git" ]; then
    say "Mise a jour du code"
    git -C "$HOME_DIR/source" pull --ff-only
else
    say "Telechargement du code"
    git clone --branch "$BRANCH" "$REPO" "$HOME_DIR/source"
fi

say "Compilation (quelques minutes la premiere fois)"
(cd "$HOME_DIR/source" && cargo-rattle build --release)
# A new file then a rename: the running server keeps its old one until restart.
cp "$HOME_DIR/source/target/release/rattlestone" "$HOME_DIR/server/rattlestone.new"
mv "$HOME_DIR/server/rattlestone.new" "$HOME_DIR/server/rattlestone"
git -C "$HOME_DIR/source" rev-parse HEAD > "$HOME_DIR/server/.version"   # pour update.sh

if [ ! -f "$HOME_DIR/server/server.properties" ]; then
    printf 'server-port=25565\nmotd=Rattlestone\nmax-players=20\n' > "$HOME_DIR/server/server.properties"
fi

if [ ! -f "$HOME_DIR/panel.json" ]; then
    say "Identifiants de la page web"
    python3 "$HOME_DIR/source/panel/panel.py" --dir "$HOME_DIR" --set-password < /dev/tty
fi

if [ -z "${SKIP_SERVICE:-}" ] && command -v systemctl >/dev/null; then
    say "Demarrage automatique (mot de passe sudo)"
    sudo tee /etc/systemd/system/rattlestone.service >/dev/null <<EOF
[Unit]
Description=Rattlestone server and web panel
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
ExecStart=$(command -v python3) $HOME_DIR/source/panel/panel.py --dir $HOME_DIR --port $PANEL_PORT
Restart=on-failure
KillMode=mixed
TimeoutStopSec=90

[Install]
WantedBy=multi-user.target
EOF
    sudo systemctl daemon-reload
    sudo systemctl enable rattlestone.service
    sudo systemctl restart rattlestone.service
else
    say "Pas de service installe. Pour lancer le panneau :"
    echo "python3 $HOME_DIR/source/panel/panel.py --dir $HOME_DIR --port $PANEL_PORT"
fi

address=$(hostname -I 2>/dev/null | awk '{print $1}')
say "Termine"
echo "Page web : http://${address:-adresse-de-la-machine}:$PANEL_PORT"
echo "Dans Minecraft (1.8 a 1.12.2, ou 1.20.5 a 1.21.1) : ${address:-adresse-de-la-machine}:25565"
echo "Pour mettre a jour : bash $HOME_DIR/source/panel/update.sh"
