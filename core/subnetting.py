from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network

from .validators import integer


@dataclass(frozen=True)
class Subnet:
    net: IPv4Network
    hosts: int
    reserved: int

    @property
    def bits(self):
        return 32 - self.net.prefixlen

    @property
    def usable(self):
        return 2**self.bits - 2

    @property
    def first(self):
        return self.net.network_address + 1

    @property
    def last(self):
        return self.net.broadcast_address - 1

    @property
    def held(self):
        return min(self.usable, max(1, self.reserved))

    @property
    def capacity(self):
        return self.usable - self.held

    @property
    def available(self):
        return (self.first + self.held, self.last) if self.capacity else None

    @property
    def surplus(self):
        return self.usable - max(1, self.reserved) - self.hosts

    @property
    def fits(self):
        return self.surplus >= 0


def span(pair):
    if pair is None:
        return 'Sin direcciones'
    first, last = pair
    return str(first) if first == last else f'{first} – {last}'


def calculate(net, hosts, reserved):
    return Subnet(net, integer(hosts, 'Equipos'), integer(reserved, 'Reservas'))


def smallest(hosts, reserved):
    hosts = integer(hosts, 'Equipos')
    reserved = integer(reserved, 'Reservas')
    required = hosts + max(1, reserved) + 2
    bits = max(2, (required - 1).bit_length())
    if bits > 31:
        raise ValueError('La demanda supera la capacidad máxima permitida (/1).')
    return Subnet(IPv4Network((0, 32 - bits)), hosts, reserved)


def procedure(s, automatic=False):
    lines = []
    if automatic:
        required = s.hosts + max(1, s.reserved) + 2
        lines.append(f'1. Suma equipos, reservas (incluido gateway), red y broadcast. '
                     f'{s.hosts} + {max(1, s.reserved)} + 2 = {required}.\n'
                     f'2. Elige la menor potencia de 2 que cubra la suma, respetando /1 a /30. '
                     f'2^{s.bits} = {s.net.num_addresses}.\n'
                     f'3. El prefijo es 32 − {s.bits} = {s.net.prefixlen}.')
    else:
        lines.append(f'1. Aplica IP AND máscara para obtener {s.net.network_address}.\n'
                     f'2. Pon los {s.bits} bits de host en 1 para obtener {s.net.broadcast_address}.')
    lines.append(f'H = 2^{s.bits} − 2 = {s.usable} direcciones utilizables.\n'
                 f'Resta {max(1, s.reserved)} reservas (incluido gateway) de las utilizables: '
                 f'{s.usable - max(1, s.reserved)}. El pool real tiene {s.capacity}.\n'
                 f'Resta además los {s.hosts} equipos solicitados. Saldo = {s.surplus}.')
    return '\n\n'.join(lines)


def binary(ip):
    return '.'.join(f'{int(octet):08b}' for octet in str(ip).split('.'))


def mask_rows():
    for p in range(1, 31):
        net = IPv4Network((0, p))
        yield (f'/{p}', str(net.netmask), str(net.hostmask), 32-p,
               net.num_addresses, net.num_addresses-2, 256-int(str(net.netmask).split('.')[((p-1)//8)]))
