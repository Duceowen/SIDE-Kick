# Side-Kick

**[Download the latest release](https://github.com/Duceowen/SIDE-Kick/releases/latest)**

Plot a route inside EDMC and follow it jump by jump. Each next system is copied for you, ready to paste into the Galaxy Map. A plugin for [EDMC](https://github.com/EDCD/EDMarketConnector).

| Plot | Follow |
|:---:|:---:|
| <img src="docs/plot.png" width="400" alt="Plotting a route"> | <img src="docs/route.png" width="400" alt="Following a route"> |

## Install

1. Download the zip from the [latest release](https://github.com/Duceowen/SIDE-Kick/releases/latest).
2. In EDMC, go to **File > Settings > Plugins** and click **Open** to see your plugins folder.
3. Make a folder there called `Side-Kick` and put everything from the zip in it.
4. Restart EDMC.

After that, Side-Kick offers new versions by itself when EDMC starts.

Want everything at once? Get the **[EDMC Megapack](https://github.com/Duceowen/EDMC-Megapack)**: this plugin and four more in one download.

## Using it

1. Type a destination. Your current system is the start.
2. Pick a tab: **Neutron** (one stop per neutron star) or **Exact** (every jump, using your whole ship build).
3. Press **Plot route** and start jumping. The next system is copied each time you arrive.

- **Have a route from [Spansh](https://spansh.co.uk/plotter)?** Use **Import CSV**.
- **Click the big system name** to copy it again. The arrows step back and forth.
- **View route** shows every stop in a table. **Clear route** brings the plotter back.
- **Range, cargo and neutron boost** come from your ship. The range is for a full tank, so it is lower than the maximum the game shows.
- **No fuel scoop?** These routes need one, so you get a fuel gauge instead.

![Route table](docs/table.png)

<details>
<summary><b>Options</b></summary>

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

</details>

<details>
<summary><b>Linux: copying to the clipboard</b></summary>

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

</details>

<details>
<summary><b>For plugin makers</b></summary>

Other EDMC plugins can read route information from Side-Kick through `sidekick.api`:

```python
import sidekick.api as sidekick_api

if sidekick_api.is_available():
    route_info = sidekick_api.get_route_info()
    print(sidekick_api.get_api_info())
```

Functions are documented in `sidekick/api.py`.

</details>

## Credits and license

Side-Kick grew out of [GalaxyGPS](https://github.com/Fenris159/EDMC_GalaxyGPS), which grew out of [SpanshRouter](https://github.com/CMDR-Kiel42/EDMC_SpanshRouter). Routes come from [Spansh](https://spansh.co.uk).

[MIT](LICENSE). [Changelog](CHANGELOG.md).
