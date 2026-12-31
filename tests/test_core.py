"""Tests for the parts that don't need EDMC or a display. Run: python3 -m unittest discover tests"""
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Stand-ins, so ship.py and route.py load without EDMC and without starting the whole plugin
sys.modules.setdefault('config', types.SimpleNamespace(appname='EDMC', user_agent='test'))
sys.modules.setdefault('timeout_session', types.ModuleType('timeout_session'))
_package = types.ModuleType('sidekick')
_package.__path__ = [os.path.join(ROOT, 'sidekick')]
sys.modules['sidekick'] = _package

from sidekick import permits, ship, spansh  # noqa: E402
from sidekick.route import Route  # noqa: E402
from sidekick.updater import plain_notes  # noqa: E402

MKII = 'int_hyperdrive_overcharge_size8_class5_overchargebooster_mkii'


def loadout(fsd='int_hyperdrive_size5_class5', scoop=True, **changes):
    modules = [{'Slot': 'FrameShiftDrive', 'Item': fsd}]
    if scoop:
        modules.append({'Slot': 'Slot01_Size6', 'Item': 'int_fuelscoop_size6_class5'})
    return {'event': 'Loadout', 'Ship': 'asp', 'UnladenMass': 300, 'MaxJumpRange': 45,
            'FuelCapacity': {'Main': 32, 'Reserve': 0.63}, 'Modules': modules, **changes}


class ShipTest(unittest.TestCase):
    def test_range_is_for_full_tank_and_cargo(self):
        full = ship.jump_range(loadout())
        self.assertAlmostEqual(full, (5 / 0.012) ** (1 / 2.45) * 1050 / 332.63)
        self.assertLess(ship.jump_range(loadout(), cargo=64), full)

    def test_range_with_less_fuel(self):
        # Lighter, so further, until there's too little left for a full-power jump
        self.assertGreater(ship.jump_range(loadout(), fuel=6), ship.jump_range(loadout()))
        self.assertLess(ship.jump_range(loadout(), fuel=1), ship.jump_range(loadout()))
        self.assertEqual(ship.jump_range(loadout(), fuel=0), 0)

    def test_full_jumps(self):
        self.assertEqual([ship.full_jumps(loadout(), fuel) for fuel in (32, 10, 9.9, 0)], [6, 2, 1, 0])
        self.assertIsNone(ship.full_jumps(loadout(fsd='int_hyperdrive_new'), 32))

    def test_unknown_drive_falls_back_below_the_journal_maximum(self):
        self.assertTrue(0 < ship.jump_range(loadout(fsd='int_hyperdrive_new')) < 45)

    def test_supercharge(self):
        self.assertEqual(ship.supercharge_multiplier(loadout()), 4)
        self.assertEqual(ship.supercharge_multiplier(loadout('int_hyperdrive_overcharge_size5_class5')), 4)
        self.assertEqual(ship.supercharge_multiplier(loadout(MKII)), 6)

    def test_fuel_scoop(self):
        self.assertTrue(ship.has_fuel_scoop(loadout()))
        self.assertFalse(ship.has_fuel_scoop(loadout(scoop=False)))

    def test_latest_loadout_ignores_old_log_names_and_fighters(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, age, entries in (
                ('Journal.210512120000.01.log', 100000, [loadout(Ship='old')]),
                ('Journal.2025-01-01T120000.01.log', 10, [loadout(Ship='new'), loadout(Ship='empire_fighter')]),
            ):
                path = os.path.join(folder, name)
                with open(path, 'w', encoding='utf-8') as fh:
                    fh.writelines(json.dumps(e) + '\n' for e in entries)
                os.utime(path, (1e9 - age, 1e9 - age))
            self.assertEqual(ship.find_latest_loadout(folder)['Ship'], 'new')


class RouteTest(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'route.csv')
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write(text)
            route = Route.load(path)
            route.save(path)  # A saved route must read back the same
            self.assertEqual(Route.load(path).legacy_rows(), route.legacy_rows())
            return route

    def test_neutron(self):
        route = self.load('System Name,Distance To Arrival,Distance Remaining,Neutron Star,Jumps\n'
                          'Sol,0,100,No,0\nA,60.001,40,Yes,3\nB,40,0,No,2\n')
        self.assertEqual((route.kind, route.jumps_left), ('neutron', 5))
        self.assertTrue(route.arrived_at('sol'))
        self.assertEqual(route.legacy_rows()[1], ['A', '60.01', '40.00', '3'])
        self.assertFalse(route.arrived_at('Elsewhere'))
        self.assertTrue(route.arrived_at('A'))
        self.assertTrue(route.at_last_waypoint)
        self.assertFalse(route.arrived_at('B'))

    def test_galaxy_fuel_stops(self):
        route = self.load('System Name,Distance,Distance Remaining,Fuel Left,Fuel Used,Refuel,Neutron Star\n'
                          'Sol,0,90,32,0,No,No\nA,45,45,28,4,No,No\nB,45,0,24,4,Yes,No\n')
        self.assertEqual((route.kind, route.jumps_left, route.jumps_to_fuel_stop()), ('galaxy', 2, 2))
        self.assertEqual(route.fuel_stops(), {'b'})

    def test_road_to_riches_steps_by_system(self):
        route = self.load('System Name,Body Name,Jumps\nSol,Sol 1,1\n,Sol 2,0\nA,A 1,2\n,A 2,0\n')
        self.assertEqual(route.kind, 'roadtoriches')
        route.move(1)
        self.assertEqual((route.offset, route.current.system, route.at_last_waypoint), (2, 'A', True))
        route.move(-1)
        self.assertEqual(route.offset, 0)

    def test_fleet_carrier(self):
        route = self.load('System Name,Distance,Distance Remaining,Tritium in tank,Tritium in market,Fuel Used,'
                          'Icy Ring,Pristine,Restock Tritium\nSol,0,500,1000,0,0,No,No,No\nA,500,0,900,0,100,Yes,Yes,No\n')
        self.assertEqual((route.kind, route.jumps_left), ('fleetcarrier', 1))

    def test_not_a_route(self):
        with self.assertRaises(ValueError):
            self.load('a,b\n1,2\n')


def plotted(*rows):
    """A neutron route from (system, jumps, distance remaining, position)."""
    route = Route.from_records([{'System Name': name, 'Distance To Arrival': 10 * jumps, 'Distance Remaining': left,
                                 'Neutron Star': 'No', 'Jumps': jumps} for name, jumps, left, _ in rows])
    for waypoint, (_, _, _, position) in zip(route.waypoints, rows):
        waypoint.position = position
    return route


class PermitTest(unittest.TestCase):
    LOCKED = {'wall': (500, 5, 0, False), 'facece': (100, 0, 0, True)}

    def test_locked_stops_are_taken_out(self):
        route = plotted(('Lave', 0, 60, None), ('A', 1, 50, None), ('Facece', 1, 40, None), ('Wall', 2, 20, None),
                        ('B', 1, 10, None), ('Achenar', 1, 0, None))
        self.assertEqual(route.remove_systems({'facece', 'wall', 'elsewhere'}), ['Facece', 'Wall'])
        self.assertEqual([w.system for w in route.waypoints], ['Lave', 'A', 'B', 'Achenar'])
        self.assertEqual((route.jumps_left, route.waypoints[2].jumps, route.waypoints[2].distance), (6, 4, 40))

    def test_locked_start_and_destination_stay(self):
        route = plotted(('Wall', 0, 10, None), ('A', 1, 5, None), ('Facece', 1, 0, None))
        self.assertEqual(route.remove_systems(self.LOCKED), [])
        self.assertEqual(len(route), 3)

    def test_which_legs_cross_a_locked_region(self):
        crosses = lambda start, end: permits.crosses_locked_region(start, end, self.LOCKED)
        self.assertTrue(crosses((0, 0, 0), (1000, 0, 0)))
        self.assertFalse(crosses((0, 100, 0), (1000, 100, 0)))  # Passes well clear of it
        self.assertFalse(crosses((0, 0, 0), (400, 0, 0)))       # Ends before it, and passes only Facece
        self.assertFalse(crosses((0, 0, 0), (0, 0, 0)))

    def test_detour_fills_in_the_leg(self):
        route = plotted(('Sol', 0, 1500, (-500, 0, 0)), ('N1', 3, 1000, (0, 0, 0)), ('N2', 6, 200, (1000, 0, 0)),
                        ('End', 2, 0, (1000, 200, 0)))
        leg = Route.from_records([
            {'System Name': name, 'Distance To Arrival': 400, 'Distance Remaining': left, 'Neutron Star': 'No',
             'Refuel': refuel, 'Jumps': jumps}
            for name, left, refuel, jumps in (('N1', 1000, 'No', 0), ('X', 700, 'Yes', 1), ('Y', 300, 'No', 1),
                                              ('N2', 0, 'No', 1))])
        asked = []
        result = permits.detour(route, self.LOCKED, lambda a, b: asked.append((a.system, b.system)) or leg)
        self.assertEqual((result, asked), ((1, []), [('N1', 'N2')]))
        self.assertEqual([(w.system, w.jumps, w.distance_remaining) for w in route.waypoints],
                         [('Sol', 0, 1500), ('N1', 3, 1000), ('X', 1, 900), ('Y', 1, 500), ('N2', 1, 200),
                          ('End', 2, 0)])
        self.assertEqual(route.jumps_to_fuel_stop(), 4)
        with tempfile.TemporaryDirectory() as folder:  # Survives closing EDMC
            path = os.path.join(folder, 'route.csv')
            route.save(path)
            again = Route.load(path)
        self.assertEqual((again.legacy_rows(), again.fuel_stops()), (route.legacy_rows(), route.fuel_stops()))

    def test_detour_that_fails_keeps_the_leg(self):
        route = plotted(('N1', 0, 1000, (0, 0, 0)), ('N2', 6, 0, (1000, 0, 0)))

        def _fail(_start, _end):
            raise OSError('offline')
        with self.assertLogs(permits.logger, 'WARNING'):
            self.assertEqual(permits.detour(route, self.LOCKED, _fail), (0, [('N1', 'N2')]))
        self.assertEqual(route.jumps_left, 6)

    def test_list_is_kept_and_an_old_one_still_works_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            path, calls = os.path.join(folder, 'permits.json'), []

            def _fetch():
                calls.append(1)
                if len(calls) > 1:
                    raise OSError('offline')
                return {'Sol': (0, 0, 0, True)}
            systems = permits.LockedSystems(path, _fetch)
            self.assertEqual(list(systems.get()), ['sol'])
            self.assertEqual((list(systems.get()), len(calls)), (['sol'], 1))
            with open(path, encoding='utf-8') as fh:
                data = json.load(fh)
            data['saved'] = 0
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(data, fh)
            with self.assertLogs(permits.logger, 'WARNING'):
                self.assertEqual((list(systems.get()), len(calls)), (['sol'], 2))
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write('{')
            with self.assertRaises(OSError):
                systems.get()


class WanderingRouteTest(unittest.TestCase):
    @staticmethod
    def route(jumps, distance):
        route = Route.from_records([{'System Name': 'A', 'Jumps': 0}, {'System Name': 'B', 'Jumps': jumps}])
        route.waypoints[0].position, route.waypoints[1].position = (0, 0, 0), (distance, 0, 0)
        return route

    def test_far_more_jumps_than_flying_straight(self):
        self.assertTrue(self.route(100, 1654).wanders(45.8))
        self.assertFalse(self.route(33, 1417).wanders(45.8))
        self.assertFalse(self.route(3, 10).wanders(45.8))
        self.assertFalse(self.route(100, 1654).wanders(0))
        self.assertFalse(Route().wanders(45.8))

    def plot(self, neutron, instead):
        with mock.patch.object(spansh, 'plot_neutron', return_value=neutron):
            return spansh.plot_neutron_checked('A', 'B', 45.8, 4, 60, instead)

    def test_the_shorter_route_is_kept(self):
        good, bad, exact = self.route(33, 1417), self.route(100, 1654), self.route(33, 1654)
        self.assertIs(self.plot(good, lambda: self.fail("not needed")), good)
        self.assertIs(self.plot(bad, lambda: exact), exact)
        self.assertEqual(exact.jumps_saved_from, 100)
        self.assertIs(self.plot(bad, lambda: self.route(120, 1654)), bad)

    def test_the_neutron_route_is_marked_without_an_exact_one(self):
        def fails():
            raise spansh.PlotError('busy')
        for instead in (None, fails):
            bad = self.route(100, 1654)
            with self.assertLogs(spansh.logger):
                self.assertIs(self.plot(bad, instead), bad)
            self.assertTrue(bad.wandering)


class UpdateNotesTest(unittest.TestCase):
    def test_plain_text_without_install_steps(self):
        body = ('New look.\r\n\r\n### Changed\r\n- **Options** match `2 * 3`, see [the page](https://example.com)\r\n\r\n'
                '### Install\r\nDownload `x.zip`\r\n\r\n### Fixed\r\n* A bug')
        self.assertEqual(plain_notes(body), 'New look.\n\nChanged\n\u2022 Options match 2 * 3, see the page\n\nFixed\n\u2022 A bug')
        self.assertEqual(plain_notes(''), '')


if __name__ == '__main__':
    unittest.main()
