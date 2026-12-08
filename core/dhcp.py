from dataclasses import dataclass
from ipaddress import IPv4Address

from .subnetting import calculate
from .validators import address


@dataclass(frozen=True)
class Pool:
    subnet: object
    excluded: tuple
    available: tuple

    @property
    def capacity(self):
        return sum(int(end) - int(start) + 1 for start, end in self.available)


def pool(net, reserved, custom='', *, gateway=None):
    s = calculate(net, 0, reserved)
    if not s.fits:
        raise ValueError(f'Solo hay {s.usable} direcciones utilizables para las reservas.')
    gateway = gateway or s.first
    if not s.first <= gateway <= s.last:
        raise ValueError("El gateway debe ser una IP utilizable.")
    initial = min(s.reserved, s.usable)
    if gateway >= s.first + initial:
        initial = max(0, initial - 1)
    exclusions = [(gateway, gateway)]
    if initial:
        exclusions.append((s.first, s.first + initial - 1))
    for token in custom.replace(',', '\n').splitlines():
        if not token.strip():
            continue
        start, separator, end = token.partition('-')
        lo, hi = address(start), address(end if separator else start)
        if not s.first <= lo <= hi <= s.last:
            raise ValueError(f'Exclusión inválida o fuera del rango utilizable: {token.strip()}')
        exclusions.append((lo, hi))
    merged = []
    for lo, hi in sorted(exclusions):
        if merged and int(lo) <= int(merged[-1][1]) + 1:
            merged[-1] = (merged[-1][0], max(hi, merged[-1][1]))
        else:
            merged.append((lo, hi))
    cursor = s.first
    remaining = []
    for lo, hi in merged:
        if cursor < lo:
            remaining.append((cursor, lo - 1))
        cursor = hi + 1
    if cursor <= s.last:
        remaining.append((cursor, s.last))
    return Pool(s, tuple(merged), tuple(remaining))
