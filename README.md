# Side-Kick

Side-Kick is a route planning plugin for Elite Dangerous Market Connector (EDMC). Import a route from Spansh, or plot one from inside EDMC, then follow it jump by jump. The next waypoint is copied to your clipboard as you go, so you can paste it straight into the Galaxy Map.

## Current Version: 2.2.0

2.2.0 has a new look, and keeps routes out of permit-locked systems. 2.1.3 makes the panel much smaller, and hides the plotter while you follow a route. 2.1.2 keeps the EDMC window the same size while you look up and plot a route. 2.1.1 stops the panel changing size while EDMC starts. 2.1.0 reads your range, neutron boost and fuel scoop straight from your ship, and rebuilds the interface to follow the EDMC theme. See the [Changelog](CHANGELOG.md) for details.

---

## Features

- **Import routes from Spansh**: import the CSV from the [Spansh Plotter](https://spansh.co.uk/plotter). Side-Kick detects the route type (Galaxy, Neutron, Road to Riches and others) and loads it.
- **Plot routes inside EDMC**: plot a Neutron or Exact route. Jump range, cargo, neutron boost (x4 or x6) and fuel data come from your ship.
- **Avoids permit-locked systems**: locked stops are left out, and neutron routes are taken around locked regions such as Col 70 Sector.
- **Waypoint tracking**: the plugin finds your current system and sets the next waypoint, with previous and next buttons to step through the route.
- **Clipboard copy**: the next waypoint is copied to the clipboard when you reach each system. Click the waypoint to copy it again.
- **Route window**: view the whole route in a table. System names link to Inara.cz and EDSM.net, and the current waypoint is highlighted.
- **Fuel warning**: a "Scoop Fuel Now" warning appears when your fuel is low and a fuel stop is due.
- **Progress saving**: routes and your position are saved when you close EDMC and reload when you start again.
- **Settings**: plotting defaults are set in EDMC's settings and in the Options window.
- **Multi-language**: the interface follows your EDMC language setting.
- **Automatic update check**: checks GitHub for a new release when EDMC starts.
- **Public API**: other EDMC plugins can read route information through `sidekick.api`.

---

## Installation

1. **Download the release**: go to the [latest release](https://github.com/Duceowen/SIDE-Kick/releases/latest) and download `Side-Kick_220.zip` (or the zip for the version you want).
2. **Create the plugin folder**: open EDMC, go to **Settings > Plugins** and click **Open**. In that folder, create a folder named `Side-Kick`.
3. **Copy the files**: extract the zip and copy its contents into the `Side-Kick` folder. The folder should contain `load.py`, `sidekick/`, `L10n/`, `version.json` and so on, directly inside `Side-Kick`.
4. **Restart EDMC**. Side-Kick appears in the plugin list and in the main window.

---

## Using Side-Kick

### Importing a route

1. Plan a route on the [Spansh Plotter](https://spansh.co.uk/plotter) and download the CSV.
2. Click **Import CSV** in Side-Kick and select the CSV.
3. Start jumping. The next waypoint is copied to your clipboard when you arrive.

### Plotting a route

1. Enter a destination. Your current system is the start.
2. Pick **Neutron** (the Neutron Plotter: one waypoint per neutron star) or **Exact** (the Exact Plotter: every jump, using your full ship build).
3. Click **Plot route**.

While you follow a route, the plotter is hidden to save space. Click **Clear route** to plot or import another one.

The line under the title shows the range and neutron boost that will be used. The range is for a full tank and the cargo you are carrying, so it is lower than the maximum range the game shows.

A ship without a fuel scoop can't follow these routes, so the plotter is swapped for a small gauge: your jump range right now, the fuel left, a fuel bar that turns red below 25%, and how many full-range jumps the tank still holds.

### Options

The **Options** button and **EDMC Settings > Plugins > Side-Kick** show the same settings. Changing one changes the other.

| Setting | What it does |
| --- | --- |
| Skip permit-locked systems | All routes: leave out stops that need a permit, and go around locked regions. On by default. Imported routes only have locked stops left out. |
| Efficiency (%) | Neutron Plotter: how far off the direct line to go for neutron stars, 1 to 100. Default 60. |
| Range override (LY) | Neutron Plotter: use this range instead of your ship's. Leave blank normally. |
| Use neutron supercharge | Exact Plotter: boost at neutron stars. On by default. |
| Already supercharged | Exact Plotter: your drive is supercharged at the start. |
| Refuel at every scoopable star | Exact Plotter: top up whenever possible. |
| Exclude secondary stars | Exact Plotter: only use neutron stars at the arrival point. |
| Use FSD injections when required / always | Exact Plotter: allow synthesis jumps. |

Invalid numbers are not saved. You are told which value was rejected and the previous value is kept.

### Viewing the route

- Click **View route** to open the route table.
- The current waypoint is highlighted, and the table updates as you jump.
- Click a system name to open it on Inara.cz, or **EDSM** at the end of the row for EDSM.net.

---

## Requirements

- **EDMC** with the plugin system enabled.
- **Internet access** for Spansh route calculation and the update check.
- **Ship loadout**: read from the latest Loadout event in your journal. If Side-Kick says it is waiting for it, log in to Elite or switch ship once.

---

## Linux Clipboard Setup

On Linux, Side-Kick copies the waypoint with `xclip`. If you run Wayland, use `wl-copy` instead.

**X11:** install `xclip`, for example `sudo apt-get install xclip`.

**Wayland:** install `wl-clipboard`, then set the environment variable `EDMC_GALAXYGPS_XCLIP` to the path of `wl-copy`:

```bash
export EDMC_GALAXYGPS_XCLIP="/usr/bin/wl-copy"
```

Add that line to your shell profile (`.bashrc`, `.zshrc`) to keep it.

**Flatpak:** give EDMarketConnector access to the host's `wl-copy` and set the variable, for example:

```bash
flatpak override --user io.edcd.EDMarketConnector \
  --socket=wayland \
  --filesystem=host-os \
  --env=EDMC_GALAXYGPS_XCLIP=/run/host/usr/bin/wl-copy
```

Then restart EDMarketConnector. The variable keeps its original name so existing setups keep working.

---

## Public API

Other EDMC plugins can read route information from Side-Kick through `sidekick.api`:

```python
import sidekick.api as sidekick_api

if sidekick_api.is_available():
    route_info = sidekick_api.get_route_info()
    print(sidekick_api.get_api_info())
```

Functions are documented in `sidekick/api.py`.

---

## Updates

Side-Kick checks [GitHub releases](https://github.com/Duceowen/SIDE-Kick/releases) when EDMC starts. If a newer version exists, a dialog shows the changelog and asks whether to install it. If you accept, the update downloads and installs, then EDMC closes. Auto-updates need an internet connection.

You can also download any release and install it manually using the steps above.

---

## Project Layout

```
load.py              What EDMC calls. Just passes things on.
version.json         Plugin version
L10n/                Translations
tests/               python3 -m unittest discover tests
sidekick/
  plugin.py          The plugin: state, and what each button and journal event does
  ship.py            Range, neutron boost and fuel scoop from the ship loadout
  spansh.py          Talks to spansh.co.uk
  permits.py         Which systems are permit-locked, and the way around them
  route.py           Loading, saving and following a route
  settings.py        Every setting, in one place
  fuel_alert.py      The "Scoop Fuel Now" warning
  updater.py         Finds and installs new releases
  api.py             For other plugins
  background.py      Runs slow work off the main thread
  log.py             The plugin's logger
  ui/
    panel.py           Main window panel
    options_window.py  Options window and EDMC settings tab
    route_window.py    Route table
    entries.py         Destination box with suggestions
    dialogs.py         Message boxes
    update_prompt.py   "Update available" prompt
    theming.py         Colours, buttons and windows
    look.py            Header, tabs, headings and ticks
```

---

## Known Issues

Fleet carrier tracking has been removed from the plugin's interface in this version. Routes from older fleet carrier CSVs can still be imported.

Report problems on the [GitHub Issues page](https://github.com/Duceowen/SIDE-Kick/issues).

---

## Support

Bug reports and feature requests are welcome on the [GitHub Issues page](https://github.com/Duceowen/SIDE-Kick/issues).

*Side-Kick: because even in space, you need directions.*
