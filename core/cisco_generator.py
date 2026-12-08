import re
from .validators import address, network, integer
from .dhcp import pool


HOSTNAME = r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?'


def identifier(value, label, pattern=r'[A-Za-z0-9_-]{1,32}'):
    if not re.fullmatch(pattern, value):
        raise ValueError(f'{label} inválido: {value}. Usa letras ASCII, números y guiones.')
    return value


def intervals(value, label, maximum):
    result = []
    seen = set()
    for token in value.split(','):
        start, sep, end = token.strip().partition('-')
        lo = integer(start, label, 1, maximum)
        hi = integer(end, label, lo, maximum) if sep else lo
        ports = set(range(lo, hi + 1))
        if seen & ports:
            raise ValueError(f'{label} contiene números duplicados.')
        seen.update(ports)
        result.append((lo, hi))
    return result, seen


def generate(model, hostname, vlans, trunks, routing, portfast, *, dns=''):
    if model not in ('2960', '3560'):
        raise ValueError('Selecciona un modelo Cisco válido.')
    identifier(hostname, 'Hostname', HOSTNAME)
    if model == '2960' and routing:
        raise ValueError('El perfil 2960 de Packet Tracer admite conmutación de capa 2.')
    dns_ip = address(dns) if dns and model == '3560' else None
    commands = ['enable', 'configure terminal', f'hostname {hostname}']
    if model == '3560':
        commands.append('ip routing' if routing else 'no ip routing')
    vlan_commands, interfaces, access, trunk_commands = [], [], [], []
    exclusions, pools = [], []
    ids, used_access, used_trunks, pool_names = set(), set(), set(), set()
    networks = []
    for vid, name, ports, ip, mask, pool_name, reserved, custom in vlans:
        vid = integer(vid, 'VLAN ID', 1, 4094)
        if vid in ids:
            raise ValueError(f'VLAN {vid} duplicada.')
        if 1002 <= vid <= 1005:
            raise ValueError('Las VLAN 1002 a 1005 están reservadas en estos modelos.')
        ids.add(vid)
        identifier(name, 'Nombre de VLAN')
        vlan_commands.extend([f'vlan {vid}', f' name {name}', ' exit'] if vid != 1 else [])
        if vid == 1 and name != 'default':
            raise ValueError('Usa el nombre default para la VLAN 1.')
        if bool(ip) != bool(mask):
            raise ValueError(f'Completa la IP y la máscara de la SVI para VLAN {vid}.')
        if ip:
            net, gateway = network(ip, mask), address(ip)
            if gateway in (net.network_address, net.broadcast_address):
                raise ValueError(f'La SVI de VLAN {vid} requiere una IP utilizable.')
            if any(net.overlaps(previous) for previous in networks):
                raise ValueError(f'La subred de VLAN {vid} se solapa con otra SVI.')
            networks.append(net)
            if model == '2960' and len(networks) > 1:
                raise ValueError('El perfil 2960 permite una SVI de administración.')
            interfaces.extend([f'interface vlan {vid}', f' ip address {gateway} {net.netmask}',
                               ' no shutdown', ' exit'])
        if pool_name:
            if model != '3560' or not ip:
                raise ValueError('Un pool requiere un Cisco 3560 y una SVI completa.')
            identifier(pool_name, 'Nombre del pool')
            if pool_name.casefold() in pool_names:
                raise ValueError('Hay nombres de pool duplicados.')
            pool_names.add(pool_name.casefold())
            # The default reservation includes the gateway even if it is not the first host.
            if gateway == net.network_address + 1:
                result = pool(net, reserved or '0', custom)
            else:
                result = pool(net, reserved or '0', f'{custom}\n{gateway}',
                              gateway=gateway)
            if not result.capacity:
                raise ValueError(f'El pool {pool_name} se quedó sin IP disponibles.')
            exclusions.extend(f'ip dhcp excluded-address {lo}' + (f' {hi}' if lo != hi else '')
                              for lo, hi in result.excluded)
            pools.extend([f'ip dhcp pool {pool_name}', f' network {net.network_address} {net.netmask}',
                          f' default-router {gateway}'])
            if dns_ip is not None:
                pools.append(f' dns-server {dns_ip}')
            pools.append(' exit')
        elif custom or reserved:
            raise ValueError(f'Especifica el nombre del pool de VLAN {vid} para usar exclusiones.')
        if ports:
            groups, selected = intervals(ports, 'Puerto FastEthernet', 24)
            if used_access & selected:
                raise ValueError('Un puerto FastEthernet pertenece a más de una VLAN.')
            used_access.update(selected)
            for lo, hi in groups:
                access.extend([f'interface range FastEthernet0/{lo} - {hi}' if lo != hi
                               else f'interface FastEthernet0/{lo}',
                               ' switchport mode access', f' switchport access vlan {vid}',
                               ' spanning-tree portfast' if portfast else ' spanning-tree portfast disable',
                               ' no shutdown', ' exit'])
    for ports, allowed in trunks:
        groups, selected = intervals(ports, 'Puerto GigabitEthernet', 2)
        if used_trunks & selected:
            raise ValueError('Un puerto GigabitEthernet aparece en más de un trunk.')
        used_trunks.update(selected)
        allowed_vlans, _ = intervals(allowed, 'VLAN permitida', 4094)
        allowed_text = ','.join(str(lo) if lo == hi else f'{lo}-{hi}' for lo, hi in allowed_vlans)
        for lo, hi in groups:
            trunk_commands.append(f'interface range GigabitEthernet0/{lo} - {hi}' if lo != hi
                                  else f'interface GigabitEthernet0/{lo}')
            if model == '3560':
                trunk_commands.append(' switchport trunk encapsulation dot1q')
            trunk_commands.extend([' switchport mode trunk', f' switchport trunk allowed vlan {allowed_text}',
                                   ' no shutdown', ' exit'])
    commands += vlan_commands + interfaces
    if pools:
        commands += ['service dhcp'] + exclusions + pools
    commands += access + trunk_commands + ['end', 'write memory']
    return '\n'.join(commands) + '\n'
