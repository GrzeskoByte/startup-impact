#!/usr/bin/env bash
# Copy the plugin into Omarchy's plugin folder (the shell refuses symlinked plugins).
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
dest="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/gsierock.omastart"
mkdir -p "$dest/i18n"
install -m 644 "$src"/manifest.json "$src"/BarWidget.qml "$src"/StartupModel.qml "$dest/"
install -m 755 "$src"/omastart-helper "$dest/"
install -m 644 "$src"/i18n/*.json "$dest/i18n/"
echo "installed to $dest"
