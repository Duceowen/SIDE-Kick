"""Route calculation through spansh.co.uk. Everything here blocks: call it from a worker thread.

Both plotters return a `Route`. Failures raise PlotError with a message for the CMDR.
"""
import json
import time

import requests  # type: ignore
import timeout_session  # type: ignore
from config import user_agent  # type: ignore

from . import ship
from .log import logger
from .route import Route

NEUTRON_ROUTE_URL = "https://spansh.co.uk/api/route"
EXACT_ROUTE_URL = "https://spansh.co.uk/api/generic/route"
RESULTS_URL = "https://spansh.co.uk/api/results/{job}"
SYSTEMS_URL = "https://spansh.co.uk/api/systems"
SEARCH_URL = "https://spansh.co.uk/api/systems/search"

NEUTRON_MAX_WAIT = 120  # seconds
EXACT_MAX_WAIT = 240    # the exact plotter can take 2-3 minutes for long routes
DETOUR_MAX_WAIT = 90    # one leg of a route
SECOND_MAX_WAIT = 120   # the exact route tried when a neutron route wanders
POLL_INTERVAL = 2


class PlotError(Exception):
    """User-facing error raised when a route cannot be calculated."""

    def __init__(self, message, bad_destination=False):
        super().__init__(message)
        self.bad_destination = bad_destination


def _session():
    session = timeout_session.new_session()
    session.headers['User-Agent'] = user_agent + ' Side-Kick'
    return session


def _raise_failure(response, what):
    """Turn a failed Spansh response into a PlotError, using Spansh's own message when there is one."""
    logger.warning(f"{what} failed: {response.status_code} {response.text[:500]}")
    try:
        message = response.json().get('error')
    except (ValueError, AttributeError):
        message = None
    if message:
        raise PlotError(str(message), bad_destination='finishing system' in str(message))
    raise PlotError(f"Spansh could not calculate this route (error {response.status_code}). Please try again.")


def _calculate(url, max_wait, **request):
    """Submit a job, wait for it, and return its 'result'."""
    session = _session()
    try:
        response = session.post(url, timeout=30, **request)
    except requests.RequestException as e:
        logger.warning(f"Could not submit route: {e}")
        raise PlotError("Could not reach Spansh. Check your connection and try again.")
    if response.status_code not in (200, 202):
        _raise_failure(response, "Route request")
    try:
        job = response.json().get('job')
    except (ValueError, AttributeError):
        job = None
    if not job:
        raise PlotError("Spansh did not start the route calculation. Please try again.")

    deadline = time.monotonic() + max_wait
    while time.monotonic() < deadline:
        time.sleep(POLL_INTERVAL)
        try:
            response = session.get(RESULTS_URL.format(job=job), timeout=10)
        except requests.RequestException as e:
            logger.warning(f"Error polling Spansh, retrying: {e}")
            continue
        if response.status_code == 202:
            continue
        if response.status_code != 200:
            _raise_failure(response, "Route calculation")
        try:
            return response.json().get('result') or {}
        except (ValueError, AttributeError):
            raise PlotError("Invalid response from Spansh. Please try again.")
    raise PlotError(f"Spansh is still calculating after {max_wait // 60} minutes. It may be busy; try again later.")


def _route(systems, records):
    """A Route from `records`, with the positions Spansh gave for the same `systems`."""
    route = Route.from_records(records)
    if len(route) == len(systems):
        for waypoint, system in zip(route.waypoints, systems):
            if None not in (system.get('x'), system.get('y'), system.get('z')):
                waypoint.position = (system['x'], system['y'], system['z'])
    return route


def plot_neutron(source, destination, range_ly, multiplier, efficiency):
    """Neutron Plotter: one waypoint per neutron star."""
    result = _calculate(NEUTRON_ROUTE_URL, NEUTRON_MAX_WAIT, params={
        'efficiency': efficiency,
        'range': f"{range_ly:.2f}",
        'from': source,
        'to': destination,
        'supercharge_multiplier': multiplier,
    })
    waypoints = result.get('system_jumps') or []
    if not waypoints:
        raise PlotError("No route found between those systems.")
    return _route(waypoints, [{
        'System Name': w.get('system', ''),
        'Distance To Arrival': w.get('distance_jumped', ''),
        'Distance Remaining': w.get('distance_left', ''),
        'Neutron Star': 'Yes' if w.get('neutron_star') else 'No',
        'Jumps': w.get('jumps', 0),
    } for w in waypoints])


def exact_form(source, destination, loadout, options, cargo):
    """Form fields for Spansh's Galaxy Plotter (/api/generic/route)."""
    form = ship.fuel_params(loadout)
    form.update({name: int(bool(value)) for name, value in options.items()})
    form.update({
        'source': source,
        'destination': destination,
        'ship_build': _ship_build(loadout),
        'max_time': 60,
        'cargo': int(cargo or 0),
        'algorithm': 'optimistic',
    })
    return form


def _ship_build(loadout):
    """Wrap the Loadout event in the EDSY/Coriolis-style array the plotter accepts."""
    data = {k: v for k, v in loadout.items() if k != 'timestamp'}
    return json.dumps([{'header': {'appName': 'Side-Kick', 'appVersion': '1'}, 'data': data}], separators=(',', ':'))


def plot_exact(source, destination, loadout, options, cargo, max_wait=EXACT_MAX_WAIT):
    """Exact Plotter: one waypoint per jump, using the full ship build. `options` maps Spansh field to bool."""
    try:
        form = exact_form(source, destination, loadout, options, cargo)
    except ship.ShipError as e:
        raise PlotError(str(e))
    jumps = _calculate(EXACT_ROUTE_URL, max_wait, data=form).get('jumps') or []
    if not jumps:
        raise PlotError("No exact route found between those systems.")
    return _route(jumps, [{
        'System Name': hop.get('name', ''),
        'Distance To Arrival': hop.get('distance', 0) if index else '',
        'Distance Remaining': hop.get('distance_to_destination', 0),
        'Neutron Star': 'Yes' if hop.get('has_neutron') else 'No',
        'Refuel': 'Yes' if hop.get('must_refuel') else 'No',
        'Jumps': 1 if index else 0,
    } for index, hop in enumerate(jumps)])


def plot_detour(start, end, loadout, cargo):
    """The jumps between two waypoints of a neutron route. The Exact Plotter keeps out of locked regions."""
    return plot_exact(start.system, end.system, loadout, {
        'use_supercharge': False,
        'is_supercharged': start.get('neutron star') == 'Yes',
        'refuel_every_scoopable': False, 'exclude_secondary': False,
        'use_injections_when_required': False, 'use_injections': False,
    }, cargo, max_wait=DETOUR_MAX_WAIT)


def plot_neutron_checked(source, destination, range_ly, multiplier, efficiency, plot_instead=None):
    """A neutron route, or the exact one when the neutron route wanders and the exact one takes fewer jumps.

    plot_instead() plots that exact route. Without it, or if it fails, the neutron route is only marked.
    """
    route = plot_neutron(source, destination, range_ly, multiplier, efficiency)
    if not route.wanders(range_ly):
        return route
    logger.info(f"The neutron route wanders: {route.jumps_left} jumps")
    route.wandering = True
    if not plot_instead:
        return route
    try:
        exact = plot_instead()
    except PlotError as e:
        logger.warning(f"No exact route to use instead: {e}")
        return route
    if exact.jumps_left < route.jumps_left:
        exact.jumps_saved_from = route.jumps_left
        return exact
    return route


def permit_systems():
    """{name: (x, y, z, can the permit be earned)} of every system that needs a permit."""
    session, systems, page, total = _session(), {}, 0, 1
    while page * 500 < total:
        response = session.post(SEARCH_URL, timeout=20, json={
            'filters': {'needs_permit': {'value': True}}, 'size': 500, 'page': page, 'sort': []})
        response.raise_for_status()
        data = response.json()
        total = data['count']
        for system in data['results']:
            systems[system['name']] = (system['x'], system['y'], system['z'], bool(system.get('known_permit')))
        page += 1
    if len(systems) < total * 0.95:  # Some share a name, but never this many
        raise ValueError(f"incomplete permit list: {len(systems)} of {total}")
    return systems


def find_systems(text):
    """System names starting with `text`."""
    return _session().get(SYSTEMS_URL, params={'q': text}, timeout=3).json() or []
