import unittest
from ipaddress import IPv4Address

from core.cisco_generator import generate
from core.dhcp import pool
from core.subnetting import calculate, mask_rows, smallest
from core.validators import address, network, prefix
from core.vlsm import allocate, vlan


class SubnetTests(unittest.TestCase):
    def test_masks(self):
        rows = list(mask_rows())
        self.assertEqual(len(rows), 30)
        self.assertEqual(rows[22], ('/23', '255.255.254.0', '0.0.1.255', 9, 512, 510, 2))
        self.assertEqual(rows[-1], ('/30', '255.255.255.252', '0.0.0.3', 2, 4, 2, 4))
        for row in rows:
            self.assertEqual(prefix(row[0]), prefix(row[1]))

    def test_network_broadcast_and_capacity(self):
        s = calculate(network('192.168.1.144', '/26'), '57', '5')
        self.assertEqual(str(s.net.network_address), '192.168.1.128')
        self.assertEqual(str(s.net.broadcast_address), '192.168.1.191')
        self.assertEqual((s.usable, s.capacity, s.surplus), (62, 57, 0))
        self.assertEqual(tuple(map(str, s.available)), ('192.168.1.134', '192.168.1.190'))
        self.assertTrue(s.fits)

    def test_insufficient_and_empty_pool(self):
        s = calculate(network('255.255.255.252/30'), '3', '5')
        self.assertEqual((s.held, s.capacity, s.surplus), (2, 0, -6))
        self.assertIsNone(s.available)
        self.assertFalse(s.fits)

    def test_smallest_at_boundary(self):
        self.assertEqual(smallest(25, 5).net.prefixlen, 27)
        self.assertEqual(smallest(26, 5).net.prefixlen, 26)
        self.assertEqual(smallest(0, 0).net.prefixlen, 30)
        self.assertEqual(smallest(57, 5).surplus, 0)
        with self.assertRaises(ValueError):
            smallest(2**31, 5)

    def test_validation(self):
        for bad in ('300.1.1.2', '1.1.1', '::1', '01.1.1.1'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                address(bad)
        for bad in ('255.0.255.0', '255.255.255.255', '/31', '/0', '255.255.1.0'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                prefix(bad)
        with self.assertRaisesRegex(ValueError, '192.168.0.0/24'):
            network('192.168.0.42/24', aligned=True)


class DHCPTests(unittest.TestCase):
    def test_overlap_contiguous_and_split(self):
        p = pool(network('192.168.1.0/28'), 5,
                 '192.168.1.4-192.168.1.7,192.168.1.7,192.168.1.10')
        self.assertEqual(p.capacity, 6)
        self.assertEqual([tuple(map(str, pair)) for pair in p.available],
                         [('192.168.1.8', '192.168.1.9'), ('192.168.1.11', '192.168.1.14')])
        self.assertEqual(len(p.excluded), 2)

    def test_invalid_ranges(self):
        n = network('192.168.1.0/28')
        for bad in ('192.168.1.15', '192.168.2.1', '192.168.1.12-192.168.1.6', '192.168.1.0'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pool(n, 5, bad)

    def test_zero_reserved_keeps_gateway(self):
        p = pool(network('192.168.1.0/30'), 0)
        self.assertEqual(p.capacity, 1)
        self.assertEqual(str(p.excluded[0][0]), '192.168.1.1')

    def test_custom_gateway_counts_towards_reservation(self):
        p = pool(network('192.168.1.0/29'), 3, gateway=IPv4Address('192.168.1.6'))
        self.assertEqual(p.capacity, 3)
        self.assertEqual([tuple(map(str, pair)) for pair in p.excluded],
                         [('192.168.1.1', '192.168.1.2'), ('192.168.1.6', '192.168.1.6')])


class VLSMTests(unittest.TestCase):
    def setUp(self):
        self.items = [vlan((vid, name, hosts, 5, name)) for vid, name, hosts in
                      [(10, 'Gerencia', 30), (20, 'Contabilidad', 50),
                       (30, 'Ventas', 100), (40, 'Soporte', 20)]]

    def test_required_practice(self):
        expected = {
            10: ('192.168.0.192/26', '192.168.0.193', '192.168.0.197', '192.168.0.198', '192.168.0.254', 57),
            20: ('192.168.0.128/26', '192.168.0.129', '192.168.0.133', '192.168.0.134', '192.168.0.190', 57),
            30: ('192.168.0.0/25', '192.168.0.1', '192.168.0.5', '192.168.0.6', '192.168.0.126', 121),
            40: ('192.168.1.0/27', '192.168.1.1', '192.168.1.5', '192.168.1.6', '192.168.1.30', 25),
        }
        plan = allocate('192.168.0.0/23', self.items)
        self.assertEqual([v.id for v, _ in plan], [30, 20, 10, 40])
        for i, (v, s) in enumerate(plan):
            first, last = s.available
            actual = (str(s.net), str(s.first), str(s.first + s.held - 1), str(first), str(last), s.capacity)
            self.assertEqual(actual, expected[v.id])
            self.assertTrue(s.net.subnet_of(network('192.168.0.0/23')))
            self.assertFalse(any(s.net.overlaps(other.net) for _, other in plan[i+1:]))

    def test_insufficient_recommends_aligned_supernet(self):
        with self.assertRaisesRegex(ValueError, '192.168.0.0/23'):
            allocate('192.168.1.0/24', self.items)

    def test_duplicate_ids(self):
        with self.assertRaisesRegex(ValueError, 'duplicados'):
            allocate('192.168.0.0/23', [self.items[0]] * 2)


class CiscoTests(unittest.TestCase):
    def test_3560(self):
        cli = generate('3560', 'SW-Core', [('10', 'Gerencia', '1-4,7', '192.168.0.193', '/26',
                                           'GERENCIA', '5', '192.168.0.240')],
                       [('1', '10,20-30')], True, True)
        for line in ['enable', 'configure terminal', 'hostname SW-Core', 'ip routing', 'vlan 10', ' name Gerencia',
                     'interface vlan 10', ' ip address 192.168.0.193 255.255.255.192', ' no shutdown',
                     'service dhcp', 'ip dhcp excluded-address 192.168.0.193 192.168.0.197',
                     'ip dhcp excluded-address 192.168.0.240', 'ip dhcp pool GERENCIA',
                     ' network 192.168.0.192 255.255.255.192', ' default-router 192.168.0.193',
                     'interface range FastEthernet0/1 - 4', ' switchport mode access', ' switchport access vlan 10',
                     ' spanning-tree portfast', ' switchport trunk encapsulation dot1q', ' switchport mode trunk',
                     ' switchport trunk allowed vlan 10,20-30', 'end', 'write memory']:
            self.assertIn(line, cli.splitlines())

    def test_2960_and_disabled_options(self):
        cli = generate('2960', 'SW', [('10', 'VENTAS', '1', '', '', '', '', '')],
                       [('1-2', '10')], False, False)
        self.assertNotIn('encapsulation', cli)
        self.assertNotIn('ip routing', cli)
        self.assertNotIn('service dhcp', cli)
        self.assertIn(' spanning-tree portfast disable', cli.splitlines())
        self.assertIn('no ip routing', generate('3560', 'SW', [], [], False, False).splitlines())
        with self.assertRaises(ValueError):
            generate('2960', 'SW', [], [], True, False)
        with self.assertRaises(ValueError):
            generate('2960', 'SW', [('10', 'A', '', '192.168.0.1', '/24', 'POOL', '5', '')], [], False, False)

    def test_conflicting_access_ranges(self):
        with self.assertRaisesRegex(ValueError, 'más de una VLAN'):
            generate('3560', 'SW', [('10', 'A', '1-4', '', '', '', '', ''),
                                     ('20', 'B', '4-6', '', '', '', '', '')], [], True, True)
