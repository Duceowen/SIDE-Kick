"""Tests for the parts that don't need EDMC or a display. Run: python3 -m unittest discover tests"""
import json
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Stand-ins, so ship.py and route.py load without EDMC and without starting the whole plugin
sys.modules.setdefault('config', types.SimpleNamespace(appname='EDMC'))
_package = types.ModuleType('sidekick')
_package.__path__ = [os.path.join(ROOT, 'sidekick')]
sys.modules['sidekick'] = _package

from sidekick import ship  # noqa: E402
from sidekick.route import Route  # noqa: E402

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


if __name__ == '__main__':
    unittest.main()
