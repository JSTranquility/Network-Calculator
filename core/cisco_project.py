from .cisco_generator import generate, identifier, intervals, HOSTNAME
from .validators import address, integer, network


ROLES = ('Principal', 'Multicapa', 'Acceso')


def device_rows(device, catalog):
    selected = device['catalog_vlans']
    allowed = intervals(selected, 'VLAN del dispositivo', 4094)[1] if selected else None
    l3 = device['model'] == '3560' and device['role'] != 'Acceso' and device.get('svi', '1') == '1'
    rows = {}
    for row in catalog:
        vid, name, _, ip, mask, name_pool, reserved, custom = row
        if allowed is None or int(vid) in allowed:
            rows[int(vid)] = (vid, name, '', ip, mask, name_pool, reserved, custom) if l3 else (
                vid, name, '', '', '', '', '', '')
    seen = set()
    for local in device['vlans']:
        vid, name, ports, ip, mask, pool, reserved, custom = local
        number = integer(vid, 'VLAN ID', 1, 4094)
        if number in seen:
            raise ValueError(f'VLAN {number} duplicada en {device["hostname"]}.')
        seen.add(number)
        if number not in rows:
            rows[number] = local
        else:
            shared = rows[number]
            rows[number] = (vid, name or shared[1], ports, *(local[3:] if any(local[3:]) else shared[3:]))
    if not l3 or device['dhcp'] != '1':
        return [(*row[:5], '', '', '') for row in rows.values()]
    return list(rows.values())


def project_outputs(devices, catalog, links):
    names = {}
    trunks = {}
    for device in devices:
        hostname = identifier(device['hostname'], 'Hostname', HOSTNAME)
        if hostname.casefold() in names:
            raise ValueError(f'Hostname repetido: {hostname}.')
        names[hostname.casefold()] = device
        trunks[hostname.casefold()] = list(device['trunks'])
    for origin, origin_port, target, target_port, vlans in links:
        source, destination = origin.casefold(), target.casefold()
        if source not in names or destination not in names:
            raise ValueError('Los dos extremos del troncal deben pertenecer al proyecto.')
        if source == destination:
            raise ValueError('El troncal debe conectar dos dispositivos distintos.')
        port1 = str(integer(origin_port, 'Puerto GigabitEthernet de origen', 1, 2))
        port2 = str(integer(target_port, 'Puerto GigabitEthernet de destino', 1, 2))
        trunks[source].append((port1, vlans))
        trunks[destination].append((port2, vlans))
    results = {}
    interfaces, dhcp_networks = {}, {}
    for key, device in names.items():
        hostname, model = device['hostname'], device['model']
        try:
            rows = device_rows(device, catalog)
            for row in rows:
                if row[3] and row[4]:
                    key_ip = (int(row[0]), address(row[3]))
                    if key_ip in interfaces:
                        raise ValueError(f'SVI {row[3]} duplicada en VLAN {row[0]} con {interfaces[key_ip]}.')
                    interfaces[key_ip] = hostname
                if row[5] and row[3] and row[4]:
                    net = network(row[3], row[4])
                    if net in dhcp_networks:
                        raise ValueError(f'El pool de {net} también está habilitado en {dhcp_networks[net]}.')
                    dhcp_networks[net] = hostname
            routing = model == '3560' and device['role'] != 'Acceso' and device['routing'] == '1'
            results[hostname] = generate(model, hostname, rows, trunks[key], routing, device['portfast'] == '1',
                                         dns=device.get('dns', '') if device['dhcp'] == '1' and any(row[5] for row in rows) else '')
        except ValueError as error:
            raise ValueError(f'{hostname}: {error}') from error
    return results


def apply_template(device, catalog, template):
    by_id = {int(row[0]): row for row in device['vlans']}
    allowed = {int(row[0]) for row in device_rows(device, catalog)}
    for vid, ports in template:
        number = integer(vid, 'VLAN ID', 1, 4094)
        if number not in allowed:
            raise ValueError(f'VLAN {vid} no está disponible en {device["hostname"]}.')
        row = by_id.get(number, (str(number), '', '', '', '', '', '', ''))
        by_id[number] = (*row[:2], ports, *row[3:])
    return {**device, 'vlans': list(by_id.values())}
