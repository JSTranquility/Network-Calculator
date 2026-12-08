import unittest

from core.cisco_plan import combine
from core.cisco_project import apply_template, project_outputs
from core.dhcp import pool
from core.subnetting import calculate
from core.validators import network
from core.vlsm import allocate, vlan
from ui.cisco_view import default_device, TEMPLATE
from ui.vlsm_view import PRACTICE


class CiscoProjectTests(unittest.TestCase):
    def setUp(self):
        self.plan = allocate('192.168.0.0/23', [vlan(row) for row in PRACTICE])
        self.catalog = combine(None, self.plan, None, [])
        self.host, self.sw1, self.sw2 = ('2023-0154-HOST', '2023-0154-SW01', '2023-0154-SW02')
        self.devices = [
            default_device(hostname=self.host, model='3560', role='Multicapa'),
            apply_template(default_device(hostname=self.sw1), self.catalog, TEMPLATE),
            apply_template(default_device(hostname=self.sw2), self.catalog, TEMPLATE),
        ]
        self.links = [(self.host, '1', self.sw1, '1', '10,20,30,40'),
                      (self.host, '2', self.sw2, '1', '10,20,30,40')]

    def test_three_switch_practice(self):
        output = project_outputs(self.devices, self.catalog, self.links)
        self.assertEqual(list(output), [self.host, self.sw1, self.sw2])
        principal = output[self.host]
        self.assertIn('no ip routing', principal.splitlines())
        self.assertEqual(principal.count('switchport trunk encapsulation dot1q'), 2)
        self.assertNotIn('FastEthernet', principal)
        for vid, ip, mask, net, pool_name, end in [
            (10, '192.168.0.193', '255.255.255.192', '192.168.0.192', 'GERENCIA', '192.168.0.197'),
            (20, '192.168.0.129', '255.255.255.192', '192.168.0.128', 'CONTABILIDAD', '192.168.0.133'),
            (30, '192.168.0.1', '255.255.255.128', '192.168.0.0', 'VENTAS', '192.168.0.5'),
            (40, '192.168.1.1', '255.255.255.224', '192.168.1.0', 'SOPORTE', '192.168.1.5'),
        ]:
            self.assertIn(f'interface vlan {vid}\n ip address {ip} {mask}', principal)
            self.assertIn(f'ip dhcp pool {pool_name}\n network {net} {mask}', principal)
            self.assertIn(f'ip dhcp excluded-address {ip} {end}', principal)
        for name in (self.sw1, self.sw2):
            cli = output[name]
            self.assertIn('interface GigabitEthernet0/1\n switchport mode trunk', cli)
            self.assertIn('switchport trunk allowed vlan 10,20,30,40', cli)
            self.assertIn('interface range FastEthernet0/19 - 24', cli)
            self.assertEqual(cli.count('spanning-tree portfast'), 4)
            self.assertNotIn('ip routing', cli)
            self.assertNotIn('dhcp', cli)
            self.assertNotIn('interface vlan', cli)

    def test_shared_subnet_and_exclusions(self):
        n = network('192.168.0.193/26')
        subnet = calculate(n, 30, 5)
        merged = combine(subnet, self.plan, (pool(n, 5, '192.168.0.240').subnet, '192.168.0.240'), self.catalog)
        self.assertEqual(len(merged), 4)
        self.assertEqual(merged, combine(subnet, self.plan, (pool(n, 5).subnet, '192.168.0.240'), merged))
        cli = project_outputs(self.devices, merged, self.links)[self.host]
        self.assertIn('ip dhcp excluded-address 192.168.0.240', cli)

    def test_trunk_collision_and_duplicate_hostname(self):
        with self.assertRaisesRegex(ValueError, 'más de un trunk'):
            project_outputs(self.devices, self.catalog, [self.links[0], (self.host, '1', self.sw2, '1', '10')])
        self.devices[1]['trunks'] = [('1', '10')]
        with self.assertRaisesRegex(ValueError, 'más de un trunk'):
            project_outputs(self.devices, self.catalog, self.links)
        self.devices[1]['hostname'] = self.host.lower()
        with self.assertRaisesRegex(ValueError, 'Hostname repetido'):
            project_outputs(self.devices, self.catalog, [])

    def test_dhcp_toggle_and_duplicate_svi(self):
        self.devices[0]['dhcp'] = '0'
        cli = project_outputs(self.devices, self.catalog, self.links)[self.host]
        self.assertIn('interface vlan 30', cli)
        self.assertNotIn('ip dhcp', cli)
        with self.assertRaisesRegex(ValueError, 'SVI .* duplicada'):
            project_outputs([*self.devices, default_device(hostname='Core-2', model='3560', role='Principal')],
                            self.catalog, self.links)

    def test_two_switch_routing_with_dns_and_static_segment(self):
        catalog = [(str(vid), name, '', f'192.168.{vid}.1', '/24', name if vid != 40 else '',
                    '5' if vid != 40 else '', '') for vid, name in
                   [(10, 'Administracion'), (20, 'Ventas'), (30, 'Soporte'), (40, 'Servidores')]]
        host = default_device(hostname='Switch-Host', model='3560', role='Multicapa', routing='1',
                              dns='192.168.40.2')
        access = apply_template(default_device(hostname='Switch-01'), catalog, TEMPLATE)
        output = project_outputs([host, access], catalog, [('Switch-Host', '1', 'Switch-01', '1', '10,20,30,40')])
        self.assertIn('ip routing', output['Switch-Host'].splitlines())
        self.assertIn('interface vlan 40\n ip address 192.168.40.1 255.255.255.0', output['Switch-Host'])
        self.assertEqual(output['Switch-Host'].count(' dns-server 192.168.40.2'), 3)
        self.assertEqual(output['Switch-Host'].count('ip dhcp pool '), 3)
        self.assertNotIn('ip dhcp pool Servidores', output['Switch-Host'])
        self.assertNotIn('dns-server', output['Switch-01'])

    def test_port_template_conflict(self):
        dev = apply_template(self.devices[1], self.catalog, [('10', '1-7')])
        with self.assertRaisesRegex(ValueError, 'más de una VLAN'):
            project_outputs([dev], self.catalog, [])
