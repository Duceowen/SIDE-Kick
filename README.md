# Side-Kick

Side-Kick is a route planning plugin for Elite Dangerous Market Connector (EDMC). Import a route from Spansh, or plot one from inside EDMC, then follow it jump by jump. The next waypoint is copied to your clipboard as you go, so you can paste it straight into the Galaxy Map.

## Current Version: 2.0.1

Side-Kick replaces the GalaxyGPS name. The 2.0.0 release added plotting settings in EDMC's settings and in a new Options window. 2.0.1 tidies the main panel, follows the EDMC theme throughout, and stops the plugin acting without being asked. See the [Changelog](CHANGELOG.md) for full details.

---

## Features

- **Import routes from Spansh**: import the CSV from the [Spansh Plotter](https://spansh.co.uk/plotter). Side-Kick detects the route type (Galaxy, Neutron, Road to Riches and others) and loads it.
- **Plot routes inside EDMC**: plot a Standard (Spansh), Neutron or Exact route using your ship's loadout.
- **Waypoint tracking**: the plugin finds your current system and sets the next waypoint, with previous and next buttons to step through the route.
- **Clipboard copy**: the next waypoint is copied to the clipboard when you reach each system. Click the waypoint button to copy it again.
- **Route window**: view the whole route in a table. System names link to Inara.cz and EDSM.net, and the current waypoint is highlighted.

- **Fuel warning**: a "Scoop Fuel Now" warning appears when your fuel is low and a fuel stop is due.
- **Progress saving**: routes and your position are saved when you close EDMC and reload when you start again.
- **Settings**: plotting defaults are set in EDMC's settings and in the Options window.
- **Multi-language**: the interface follows your EDMC language setting.
- **Automatic update check**: checks GitHub for a new release when EDMC starts.
- **Public API**: other EDMC plugins can read route information through `sidekick.api`.

---

## Installation

1. **Download the release**: go to the [latest release](https://github.com/Duceowen/SIDE-Kick/releases/latest) and download `Side-Kick_201.zip` (or the zip for the version you want).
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

1. Click **Plot route**. The plotting panel opens.
2. Enter a destination. Your current system is the start.
3. Pick a plotter with the **Exact Plotter** or **Neutron Plotter** buttons. Leave both off for a Standard Spansh route.
4. Set the jump range and efficiency under **Plot options** if you need to, or in **Options** (see below).
5. Click **Calculate route**. Your route is ready when the panel closes.

### Options

Side-Kick has two places for plotting settings. They hold the same values.

- **Options button** in the main panel: opens the Side-Kick Options window. Click **Save** to apply, or **Cancel** to discard changes.
- **EDMC settings**: go to **Settings > Plugins > Side-Kick**.

Settings:

| Setting | What it does |
| --- | --- |
| Efficiency (%) | Spansh route efficiency, 1 to 100. Used by Standard and Neutron routes. |
| Jump range (LY) | Fills the Jump range box under Plot options. Leave blank to use the jump range from your ship loadout. |
| Overcharge supercharge (x6) | Uses the overcharge supercharge multiplier (x6) instead of normal supercharge (x4) when calculating Standard and Neutron routes. |
| Already supercharged | Exact Plotter: the "Already Supercharged" option on Spansh. |
| Refuel every scoopable star | Exact Plotter: the "Refuel Every Scoopable" option on Spansh. |

Invalid numbers are not saved. You are told which value was rejected and the previous value is kept.

### Viewing the route

- Click **View route** to open the route table.
- The current waypoint is highlighted, and the table updates as you jump.
- Click a system name to open it on Inara.cz or EDSM.net.

---

## Requirements

- **EDMC** with the plugin system enabled.
- **Internet access** for Spansh route calculation and the update check.
- **Ship loadout**: Exact and Neutron routes use your ship's jump range and fuel data. Side-Kick takes it from the latest Loadout event in your journal, so log in or switch ships once if no route is found.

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

Side-Kick checks [GitHub releases](https://github.com/Duceowen/SIDE-Kick/releases) when EDMC starts. If a newer version exists, a dialog shows the changelog and asks whether to install it. If you accept, the update downloads and installs when you close EDMC. Auto-updates need an internet connection.

You can also download any release and install it manually using the steps above.

---

## Known Issues

Fleet carrier tracking has been removed from the plugin's interface in this version. Routes from older fleet carrier CSVs can still be imported.

Report problems on the [GitHub Issues page](https://github.com/Duceowen/SIDE-Kick/issues).

---

## Support

Bug reports and feature requests are welcome on the [GitHub Issues page](https://github.com/Duceowen/SIDE-Kick/issues).

*Side-Kick: because even in space, you need directions.*
