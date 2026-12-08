from ipaddress import IPv4Address, IPv4Network
import re


def address(value):
    try:
        return IPv4Address(str(value).strip())
    except ValueError:
        raise ValueError(f'Dirección IPv4 inválida: {value}') from None


def integer(value, label, minimum=0, maximum=2**32):
    if not re.fullmatch(r'[0-9]{1,10}', str(value).strip()):
        raise ValueError(f'{label} debe ser un número entero entre {minimum} y {maximum}.')
    result = int(value)
    if not minimum <= result <= maximum:
        raise ValueError(f'{label} debe estar entre {minimum} y {maximum}.')
    return result


def prefix(mask):
    value = str(mask).strip()
    if '.' in value:
        bits = f'{int(address(value)):032b}'
        if not re.fullmatch(r'1+0+', bits):
            raise ValueError('La máscara debe tener unos consecutivos seguidos de ceros.')
        value = str(bits.count('1'))
    return integer(value.removeprefix('/'), 'Prefijo CIDR', 1, 30)


def network(value, mask=None, *, aligned=False):
    if mask is None:
        value, separator, mask = str(value).strip().partition('/')
        if not separator:
            raise ValueError('Escribe la red con su prefijo, por ejemplo 192.168.0.0/23.')
    ip = address(value)
    result = IPv4Network((ip, prefix(mask)), strict=False)
    if aligned and ip != result.network_address:
        raise ValueError(f'La dirección de red correcta para ese prefijo es {result}.')
    return result
