from dataclasses import dataclass
from ipaddress import IPv4Network

from .subnetting import Subnet, smallest
from .validators import integer, network


@dataclass(frozen=True)
class VLAN:
    id: int
    name: str
    hosts: int
    reserved: int
    pool: str


def vlan(values):
    vid, name, hosts, reserved, pool = values
    if not str(name).strip() or not str(pool).strip():
        raise ValueError('El departamento y el nombre del pool son obligatorios.')
    return VLAN(integer(vid, 'VLAN ID', 1, 4094), str(name).strip(),
                integer(hosts, 'Equipos'), integer(reserved, 'Reservas'), str(pool).strip())


def allocate(base, vlans):
    net = network(base, aligned=True)
    if not vlans:
        raise ValueError('Agrega al menos una VLAN.')
    if len({v.id for v in vlans}) != len(vlans):
        raise ValueError('Hay IDs de VLAN duplicados.')
    if len({v.pool.casefold() for v in vlans}) != len(vlans):
        raise ValueError('Hay nombres de pool duplicados.')
    sized = [(v, smallest(v.hosts, v.reserved)) for v in vlans]
    sized.sort(key=lambda item: (item[1].net.num_addresses, item[0].hosts + max(1, item[0].reserved)), reverse=True)
    total = sum(s.net.num_addresses for _, s in sized)
    if total > net.num_addresses:
        bits = (total - 1).bit_length()
        suggestion = (str(net.supernet(new_prefix=32-bits)) if bits <= 31
                      else 'varios bloques (la demanda supera /1)')
        raise ValueError(f'La red {net} tiene {net.num_addresses} IP y se requieren {total}. Bloque recomendado: {suggestion}.')
    cursor = int(net.network_address)
    result = []
    for v, size in sized:
        child = IPv4Network((cursor, size.net.prefixlen))
        result.append((v, Subnet(child, v.hosts, v.reserved)))
        cursor += child.num_addresses
    return result
