#!/usr/bin/env bash
# Update Rattlestone and its web panel in place.
#
#   bash ~/rattlestone/source/panel/update.sh
#
# Fetch the latest source code, build changes, back up the world,
# replace the binary and restart the service. Keep the world, settings and
# credentials. If the build fails, keep the current version
# in place.
#
#   --force   rebuild and restart even if the source is unchanged
set -euo pipefail

HOME_DIR="${RATTLESTONE_DIR:-$HOME/rattlestone}"

say() { printf '\n==> %s\n' "$*"; }
fail() { echo "$*" >&2; exit 1; }

main() {
    local force="${1:-}" source="$HOME_DIR/source" binary="$HOME_DIR/server/rattlestone"
    [ -d "$source/.git" ] || fail "Rattlestone is missing from $HOME_DIR. Run install.sh first."
    export PATH="$HOME/.rattle/current:$PATH"
    command -v cargo-rattle >/dev/null || fail "Rattle not found. Run install.sh again."

    say "Checking for updates"
    local before after
    before=$(git -C "$source" rev-parse HEAD)
    git -C "$source" pull --ff-only
    after=$(git -C "$source" rev-parse HEAD)
    # The marker records the installed revision so the next run
    # can retry an interrupted build.
    local built=""
    [ -f "$HOME_DIR/server/.version" ] && built=$(cat "$HOME_DIR/server/.version")
    if [ "$built" = "$after" ] && [ -x "$binary" ] && [ "$force" != "--force" ]; then
        say "Already up to date ($(git -C "$source" log -1 --format='%h on %cd' --date=format:'%d/%m %H:%M'))"
        return 0
    fi
    [ "$before" = "$after" ] || git -C "$source" log --format='  - %s' "$before..$after" | head -20

    say "Building the server"
    (cd "$source" && cargo-rattle build --release)

    local server="$HOME_DIR/server" stamp
    stamp=$(date +%Y%m%d-%H%M%S)
    mkdir -p "$HOME_DIR/backups"
    if [ -d "$server/save" ]; then
        (cd "$server" && python3 -m zipfile -c "$HOME_DIR/backups/before-update-$stamp.zip" save)
    elif [ -f "$server/rattlestone-state.txt" ]; then
        cp "$server/rattlestone-state.txt" "$HOME_DIR/backups/before-update-$stamp.txt"
    fi
    cp "$source/target/release/rattlestone" "$binary.new"
    mv "$binary.new" "$binary"
    echo "$after" > "$HOME_DIR/server/.version"

    if command -v systemctl >/dev/null && systemctl cat rattlestone.service >/dev/null 2>&1; then
        say "Restarting the service (sudo password required)"
        sudo systemctl restart rattlestone.service   # the panel saves the world before shutdown
    else
        say "No service installed. Restart the panel to use the new version."
    fi
    say "Done"
}

# Read everything before running it because git can replace this script.
main "$@"
exit
