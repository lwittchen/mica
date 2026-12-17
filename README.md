# Mica (Pomodoro TUI)

A lightweight Python terminal Pomodoro timer built with [Textual](https://textual.textualize.io/) that also shows the current local date/time and live weather.

## Install & Run

### Ephemeral run with `uvx`

```bash
# Run directly from this directory
uvx --from . mica

# Or directly from GitHub
uvx --from git+https://github.com/lwittchen/mica mica
```

### Permanent install with `uv tool install`

```bash
# Install onto your PATH (provides both `mica` and `pomodoro`)
uv tool install .

# Or directly from GitHub
uv tool install git+https://github.com/lwittchen/mica

mica
# or:
pomodoro
```

### Local development

```bash
uv run mica
# or:
uv run python -m pomodoro
```

### CLI Options

```bash
mica --help
mica --work 25 --short-break 5 --long-break 15 --location "Berlin" --units c
```

- `-w, --work`: Focus duration in minutes (default: `25`)
- `-s, --short-break`: Short break duration in minutes (default: `5`)
- `-l, --long-break`: Long break duration in minutes (default: `15`)
- `--sessions`: Focus sessions before a long break (default: `4`)
- `--location`: Weather city/location (empty = auto-detect by IP)
- `-u, --units`: `c` (°C, km/h) or `f` (°F, mph)
- `--no-bell`: Disable terminal bell on session completion

## Keybindings

| Key | Action |
| --- | --- |
| `Space` | Start / Pause timer |
| `r` | Reset current session |
| `n` / `s` | Skip to next mode |
| `1` / `2` / `3` | Switch to Focus / Short Break / Long Break |
| `+` / `-` | Add or subtract 1 minute |
| `w` | Refresh weather |
| `l` | Change weather location |
| `u` | Toggle °C / °F |
| `q` / `Ctrl-C` | Quit |
