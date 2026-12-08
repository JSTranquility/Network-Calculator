import customtkinter as ctk

from core.subnetting import calculate, smallest, span, procedure, mask_rows
from core.validators import address, network, prefix
from .components import View, Table, Result, field, Distribution, button, help_button


from .theme import card, label


class SubnetView(View):
    def __init__(self, parent, app, automatic=False):
        super().__init__(parent, app)
        self.automatic = automatic
        self.syncing = False
        self.mask_source = 'cidr'
        self.toolbar()
        source = 'masks' if automatic else 'ipv4'
        self.transfer_buttons(source)
        self.layout = ctk.CTkFrame(self.body, fg_color='transparent')
        self.layout.pack(fill='x', expand=True)
        self.form = form = card(self.layout)
        label(form, 'Datos de entrada', size=16, bold=True).pack(anchor='w', padx=12, pady=(10, 0))
        self.results = ctk.CTkFrame(self.layout, fg_color='transparent')
        self.columns = None
        self.layout.bind('<Configure>', self.reflow)
        self.reflow()
        if not automatic:
            field(form, 'Dirección IPv4', self.var('ip', ''), '192.168.10.0')
            field(form, 'Prefijo CIDR (/1 a /30)', self.var('cidr', '/24', lambda *_: self.sync('cidr')), '/24', 'CIDR')
            field(form, 'Máscara decimal', self.var('mask', '255.255.255.0', lambda *_: self.sync('mask')))
        field(form, 'Equipos requeridos', self.var('hosts', ''), '30')
        field(form, 'Direcciones reservadas (incluido gateway)', self.var('reserved', app.reservations), '5', 'Gateway')
        if automatic:
            button(form, 'Usar máscara en IPv4', self.use_mask, kind='primary').pack(anchor='w', padx=12, pady=12)
        self.tiles = ctk.CTkFrame(self.results, fg_color='transparent')
        self.tiles.pack(fill='x')
        if not automatic:
            self.diagram = Distribution(self.results)
            self.diagram.pack(fill='x', pady=(0, 10))
        if not automatic:
            terms = ctk.CTkFrame(self.results, fg_color='transparent')
            terms.pack(fill='x')
            label(terms, 'Detalles de la subred', size=13, bold=True).pack(side='left')
            label(terms, 'Wildcard', size=11, muted=True).pack(side='left', padx=(8, 2))
            help_button(terms, 'Wildcard').pack(side='left')
        self.table = Table(self.results, ('Concepto', 'Resultado'), height=7)
        self.table.tree.column(0, width=250)
        self.table.pack(fill='both', expand=True)
        self.refresh()

    def reflow(self, event=None):
        wide = bool(event and event.width >= 705)
        if self.columns == wide:
            return
        self.columns = wide
        self.layout.grid_columnconfigure(0, weight=1)
        self.layout.grid_columnconfigure(1, weight=2 if wide else 0)
        self.form.grid(row=0, column=0, sticky='new', padx=(0, 12 if wide else 0), pady=(0, 12))
        self.results.grid(row=0 if wide else 1, column=1 if wide else 0, sticky='nsew')

    def use_mask(self):
        self.refresh()
        if self.result is None:
            return
        subnet = self.subnet()
        target = self.app.views['ipv4']
        if target.values('ip')[0] and target.values('cidr')[0] != f'/{subnet.net.prefixlen}':
            from tkinter import messagebox
            if not messagebox.askyesno('Aplicar máscara', '¿Actualizar la máscara y la demanda en IPv4?', parent=self):
                return
        target.vars['cidr'].set(f'/{subnet.net.prefixlen}')
        target.vars['hosts'].set(str(subnet.hosts))
        target.vars['reserved'].set(str(subnet.reserved))
        self.app.show('ipv4')

    def show_tiles(self, rows):
        for child in self.tiles.winfo_children():
            child.destroy()
        for index, (title, value) in enumerate(rows):
            self.tiles.grid_columnconfigure(index % 2, weight=1, uniform='metrics')
            tile = card(self.tiles)
            tile.grid(row=index // 2, column=index % 2, sticky='ew', padx=(0, 5), pady=(0, 6))
            line = ctk.CTkFrame(tile, fg_color='transparent')
            line.pack(fill='x', padx=10, pady=(4, 0))
            label(line, title, size=11, muted=True).pack(side='left')
            if title in ('Gateway', 'Broadcast', 'Rango DHCP', 'Capacidad DHCP'):
                help_button(line, 'DHCP' if 'DHCP' in title else title).pack(side='left', padx=3)
            label(tile, str(value), size=13, bold=True).pack(anchor='w', padx=10, pady=(0, 5))

    def sync(self, source):
        if self.syncing:
            return
        self.mask_source = source
        self.syncing = True
        try:
            p = prefix(self.vars[source].get())
            other = 'mask' if source == 'cidr' else 'cidr'
            self.vars[other].set(str(network('0.0.0.0', p).netmask) if other == 'mask' else f'/{p}')
        except ValueError:
            self.vars['mask' if source == 'cidr' else 'cidr'].set('')
        finally:
            self.syncing = False
        self.schedule()

    def state(self):
        return {**super().state(), 'mask_source': self.mask_source}

    def restore(self, state):
        self.syncing = True
        try:
            super().restore(state)
            self.mask_source = state.get('mask_source', 'cidr')
        finally:
            self.syncing = False

    def subnet(self):
        hosts, reserved = self.values('hosts', 'reserved')
        if self.automatic:
            return smallest(hosts, reserved)
        ip, mask = self.values('ip', self.mask_source)
        return calculate(network(ip, mask), hosts, reserved)

    def calculate(self):
        if not self.values('hosts')[0] or (not self.automatic and not self.values('ip')[0]):
            self.clear()
            if not self.automatic:
                self.diagram.clear()
            self.set_result(None, 'Empieza por indicar cuántos equipos necesitas.' if self.automatic else
                            'Escribe una dirección IPv4 y cuántos equipos necesitas.')
            return
        s = self.subnet()
        if self.automatic:
            rows = [('Máscara decimal', s.net.netmask), ('Prefijo CIDR', f'/{s.net.prefixlen}'),
                    ('IP utilizables', s.usable), ('Capacidad DHCP', s.capacity), ('IP sobrantes', s.surplus)]
        else:
            ip = self.values('ip')[0]
            dhcp = s.available
            rows = [('Dirección de red', s.net.network_address), ('Máscara decimal', s.net.netmask),
                    ('Wildcard', s.net.hostmask), ('Prefijo CIDR', f'/{s.net.prefixlen}'),
                    ('Broadcast', s.net.broadcast_address), ('Primera IP utilizable', s.first),
                    ('Última IP utilizable', s.last), ('Bits de red', s.net.prefixlen),
                    ('Bits de host', s.bits), ('IP totales', s.net.num_addresses),
                    ('IP utilizables', s.usable), ('Reservas solicitadas', s.reserved),
                    ('IP reservadas efectivas', s.held), ('IP disponibles para DHCP', s.capacity),
                    ('Primera IP DHCP', dhcp[0] if dhcp else '—'), ('Última IP DHCP', dhcp[1] if dhcp else '—'),
                    ('Gateway recomendado', s.first),
                    ('IP sobrantes' if s.fits else 'IP faltantes', abs(s.surplus))]
            self.diagram.show(s, address(ip))
        metrics = rows[:4] if self.automatic else [
            ('Red', s.net), ('Gateway', s.first), ('Broadcast', s.net.broadcast_address),
            ('Capacidad DHCP', f'{s.capacity} equipos'), ('Máscara', s.net.netmask), ('Rango DHCP', span(s.available))]
        self.show_tiles(metrics)
        self.enable_transfer(s.fits)
        self.table.fill(rows)
        status = f'Capacidad suficiente · Sobran {s.surplus} IP.' if s.fits else f'Capacidad insuficiente · Faltan {-s.surplus} IP.'
        self.set_result(Result(self.table.headers, rows, procedure(s, self.automatic)), status, not s.fits)

    def clear(self):
        self.show_tiles([])
        self.enable_transfer(False)
        self.table.fill([])
        if not self.automatic:
            self.diagram.clear(True)


class MasksView(View):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.toolbar(history=False)
        headers = ('CIDR', 'Máscara decimal', 'Wildcard', 'Bits de host', 'IP totales', 'IP utilizables', 'Tamaño del bloque')
        table = Table(self.body, headers, wide=True, height=30)
        table.pack(fill='both', expand=True)
        rows = list(mask_rows())
        table.fill(rows)
        self.set_result(Result(headers, rows, 'Bits de host = 32 − prefijo.\n'
                               'IP totales = 2^bits de host. IP utilizables = IP totales − 2.\n'
                               'Wildcard = 255 menos cada octeto de la máscara.\n'
                               'Tamaño del bloque = 256 menos el octeto que contiene el último bit de red. '
                               'El resultado indica el salto en ese octeto.'), '30 prefijos · /1 a /30')
