# Startup Impact

See what each app that starts when you log in to [Omarchy](https://omarchy.org) costs, in CPU time and memory, and turn off the ones that are not worth it.

## How it measures

About 40 seconds after you log in, Startup Impact reads the CPU time and memory of each startup item from systemd, once per session. It marks each item **High** (1 s of CPU or more), **Medium** (200 ms or more) or **Low**. The bar tooltip counts the high-impact items that are on, so a slow login has a name.

## What it lists

Startup Impact is a bar widget. Click it to open a card that lists every startup item in four groups:

| Group | Source | What the switch changes |
| --- | --- | --- |
| Apps | XDG autostart `.desktop` files | Writes `Hidden=true` into a copy in `~/.config/autostart/` |
| Hyprland autostart | `o.launch_on_start` and `o.exec_on_start` lines in `~/.config/hypr/autostart.lua` | Comments the line out with a `-- [omastart-off]` marker, and back |
| Services | Enabled systemd user services | Runs `systemctl --user enable` or `disable` |
| Omarchy | Omarchy's default autostart | Nothing. These are read-only |

Items the session needs (PipeWire, WirePlumber, the keyring, the portals and Omarchy's own services) show a lock and have no switch. Changes apply at your next login. A disabled service that is still running offers **Stop now**.

## Install

```bash
omarchy plugin add https://github.com/GrzeskoByte/startup-impact.git --enable
```

Update it with `omarchy plugin update io.github.grzeskobyte.omastart`, and remove it with `omarchy plugin remove io.github.grzeskobyte.omastart`.

Startup Impact needs `python3` and a systemd user session, which Omarchy ships.

## Files it writes

Before Startup Impact first changes a file, it saves a copy in `~/.local/state/omastart/backups/`. It keeps the list of services it disabled in `~/.local/state/omastart/disabled-units.json`, and the measurements of the last five sessions in `~/.cache/omastart/`. It makes no network requests.

## Develop

Clone the repository into your plugin directory. The shell reloads the plugin each time you save a file:

```bash
git clone https://github.com/GrzeskoByte/startup-impact.git ~/.config/omarchy/plugins/io.github.grzeskobyte.omastart
omarchy plugin enable io.github.grzeskobyte.omastart
```

`omastart-helper` does the work and prints JSON. You can run it on its own:

```bash
./omastart-helper list
./omastart-helper set <id> off
./omastart-helper snapshot --force
```

Run every check with `bin/test`, and fix the formatting with `bin/format`. The checks need these tools:

```bash
omarchy pkg add qt6-declarative jq python shellcheck shfmt actionlint yamllint editorconfig-checker typos gitleaks markdownlint-cli2
```

`bin/test` lints the QML against the shell modules in `$OMARCHY_PATH/shell`. It sets `MissingProperty` to `disable` in `.qmllint.ini`, because the shell's `Style` and `Color` singletons hold untyped objects.

## Release

1. Raise `version` in `manifest.json` and commit it.
2. Tag the commit with the same version: `git tag v0.2.0 && git push origin v0.2.0`.

CI runs the checks, refuses a tag that differs from the manifest, and publishes the GitHub release.

## Licence

[MIT](LICENSE)
