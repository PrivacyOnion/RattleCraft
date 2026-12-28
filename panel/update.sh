#!/usr/bin/env bash
# Met a jour Rattlestone et son panneau, sans rien reinstaller.
#
#   bash ~/rattlestone/source/panel/update.sh
#
# Recupere le nouveau code, recompile ce qui a change, sauvegarde le monde,
# remplace le binaire et relance le service. Le monde, les reglages et les
# identifiants ne sont pas touches. Si la compilation echoue, l'ancienne
# version reste en place.
#
#   --force   recompile et relance meme sans nouveaute
set -euo pipefail

HOME_DIR="${RATTLESTONE_DIR:-$HOME/rattlestone}"

say() { printf '\n==> %s\n' "$*"; }
fail() { echo "$*" >&2; exit 1; }

main() {
    local force="${1:-}" source="$HOME_DIR/source" binary="$HOME_DIR/server/rattlestone"
    [ -d "$source/.git" ] || fail "Rattlestone n'est pas installe dans $HOME_DIR : lance install.sh."
    export PATH="$HOME/.rattle/current:$PATH"
    command -v cargo-rattle >/dev/null || fail "Rattle est introuvable : relance install.sh."

    say "Recherche d'une nouvelle version"
    local before after
    before=$(git -C "$source" rev-parse HEAD)
    git -C "$source" pull --ff-only
    after=$(git -C "$source" rev-parse HEAD)
    # La marque dit de quel code vient le binaire en place : un essai
    # interrompu est repris la fois suivante.
    local built=""
    [ -f "$HOME_DIR/server/.version" ] && built=$(cat "$HOME_DIR/server/.version")
    if [ "$built" = "$after" ] && [ -x "$binary" ] && [ "$force" != "--force" ]; then
        say "Deja a jour ($(git -C "$source" log -1 --format='%h du %cd' --date=format:'%d/%m %H:%M'))"
        return 0
    fi
    [ "$before" = "$after" ] || git -C "$source" log --format='  - %s' "$before..$after" | head -20

    say "Compilation"
    (cd "$source" && cargo-rattle build --release)

    local server="$HOME_DIR/server" stamp
    stamp=$(date +%Y%m%d-%H%M%S)
    mkdir -p "$HOME_DIR/backups"
    if [ -d "$server/save" ]; then
        (cd "$server" && python3 -m zipfile -c "$HOME_DIR/backups/avant-maj-$stamp.zip" save)
    elif [ -f "$server/rattlestone-state.txt" ]; then
        cp "$server/rattlestone-state.txt" "$HOME_DIR/backups/avant-maj-$stamp.txt"
    fi
    cp "$source/target/release/rattlestone" "$binary.new"
    mv "$binary.new" "$binary"
    echo "$after" > "$HOME_DIR/server/.version"

    if command -v systemctl >/dev/null && systemctl cat rattlestone.service >/dev/null 2>&1; then
        say "Relance du service (mot de passe sudo)"
        sudo systemctl restart rattlestone.service   # le panneau sauvegarde le monde avant de s'arreter
    else
        say "Pas de service : redemarre le panneau pour utiliser la nouvelle version"
    fi
    say "Termine"
}

# Tout est lu avant d'etre execute : git peut remplacer ce fichier en route.
main "$@"
exit
