from dataclasses import dataclass, replace
import re
import unicodedata

from .dhcp import pool
from .validators import address, network, integer


@dataclass
class PlannedPool:
    subnet: object
    name: str = ''
    vlan_id: str = ''
    pool_name: str = ''
    exclusions: str = ''


def ios_name(text, fallback):
    ascii_text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    return re.sub(r'[^A-Za-z0-9_-]+', '-', ascii_text).strip('-')[:32] or fallback


def combine(ipv4, vlsm, dhcp, existing):
    planned = {s.net: PlannedPool(s, v.name, str(v.id), v.pool) for v, s in vlsm if v is not None}
    for v, s in vlsm:
        if v is None:
            item = planned.setdefault(s.net, PlannedPool(s))
            item.subnet = replace(item.subnet, hosts=max(s.hosts, item.subnet.hosts),
                                  reserved=max(s.reserved, item.subnet.reserved))
    if ipv4:
        item = planned.setdefault(ipv4.net, PlannedPool(ipv4))
        if ipv4.hosts > item.subnet.hosts or ipv4.reserved > item.subnet.reserved:
            item.subnet = replace(item.subnet, hosts=max(ipv4.hosts, item.subnet.hosts),
                                  reserved=max(ipv4.reserved, item.subnet.reserved))
    if dhcp:
        subnet, exclusions = dhcp
        item = planned.setdefault(subnet.net, PlannedPool(subnet))
        item.exclusions = exclusions
        item.subnet = replace(item.subnet, reserved=max(subnet.reserved, item.subnet.reserved))
    if not planned:
        raise ValueError('Completa un cálculo con dirección de red en IPv4, VLSM o DHCP.')

    previous = {network(row[3], row[4]): row for row in existing if row[3] and row[4]}
    retained = [row for row in existing if not (row[3] and row[4] and network(row[3], row[4]) in planned)]
    used_ids = {integer(row[0], 'VLAN ID', 1, 4094) for row in retained}
    reserved_ids = {int(item.vlan_id) for item in planned.values() if item.vlan_id}
    free_ids = (str(vid) for vid in range(10, 4095)
                if vid not in used_ids | reserved_ids and not 1002 <= vid <= 1005
                and all(row[0] != str(vid) for row in existing))
    rows = retained.copy()
    for net, item in planned.items():
        s = item.subnet
        old = previous.get(net)
        vid = item.vlan_id or (old[0] if old else next(free_ids, ''))
        if not vid or int(vid) in used_ids:
            raise ValueError(f'El ID de VLAN {vid} ya está ocupado. Revisa las VLAN del generador.')
        used_ids.add(int(vid))
        gateway = old[3] if old else str(s.first)
        exclusions = item.exclusions if dhcp and net == dhcp[0].net else (old[7] if old else '')
        available = pool(net, s.reserved, exclusions, gateway=address(gateway)).capacity
        if available < max(1, s.hosts):
            raise ValueError(f'{net} tiene {available} IP DHCP tras las exclusiones. '
                             f'La VLAN necesita {max(1, s.hosts)}.')
        name = ios_name(item.name, f'VLAN-{vid}') if item.name or not old else old[1]
        pool_name = ios_name(item.pool_name, f'POOL-{vid}') if item.pool_name or not old or not old[5] else old[5]
        rows.append((vid, name, '', gateway, f'/{net.prefixlen}', pool_name, str(s.reserved), exclusions))
    return rows
