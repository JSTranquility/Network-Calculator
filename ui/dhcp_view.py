import customtkinter as ctk

from core.dhcp import pool
from core.subnetting import span, procedure
from core.validators import network
from .components import View, Table, Result, Distribution, field, button
from .theme import card, label


class DHCPView(View):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.toolbar()
        self.reused = None
        self.transfer_buttons('dhcp')
        reuse = card(self.body)
        reuse.pack(fill='x', pady=(0, 8))
        label(reuse, 'Usar una subred ya calculada', size=15, bold=True).pack(anchor='w', padx=12, pady=(6, 0))
        button(reuse, 'Elegir subred de IPv4, VLSM o del proyecto', self.choose_subnet).pack(anchor='w', padx=12, pady=8)
        self.layout = ctk.CTkFrame(self.body, fg_color='transparent')
        self.layout.pack(fill='x')
        self.form = form = card(self.layout)
        self.result_panel = ctk.CTkFrame(self.layout, fg_color='transparent')
        self.columns = None
        self.layout.bind('<Configure>', self.reflow)
        self.reflow()
        field(form, 'Dirección de red', self.var('ip', ''))
        field(form, 'Máscara decimal o CIDR', self.var('mask', '/24'))
        field(form, 'Primeras IP reservadas (incluido gateway)', self.var('reserved', app.reservations))
        field(form, 'Exclusiones adicionales', self.var('custom', ''), '192.168.10.60-192.168.10.65')
        label(form, 'Separa las IP o rangos con comas.', muted=True, size=11).pack(anchor='w', padx=12, pady=(0, 6))
        self.capacity = label(self.result_panel, '', size=19, bold=True, anchor='w')
        self.capacity.pack(fill='x')
        self.diagram = Distribution(self.result_panel)
        self.diagram.pack(fill='x', pady=(0, 10))
        self.table = Table(self.result_panel, ('Concepto', 'Resultado'), height=7)
        self.table.tree.column(0, width=220)
        self.table.pack(fill='both', expand=True)
        self.refresh()

    def reflow(self, event=None):
        wide = bool(event and event.width >= 780)
        if self.columns == wide:
            return
        self.columns = wide
        self.layout.grid_columnconfigure(0, weight=2 if wide else 1)
        self.layout.grid_columnconfigure(1, weight=3 if wide else 0)
        self.form.grid(row=0, column=0, sticky='new', padx=(0, 12 if wide else 0), pady=(0, 12))
        self.result_panel.grid(row=0 if wide else 1, column=1 if wide else 0, sticky='nsew')

    def candidate_subnets(self):
        candidates = {}
        ipv4 = self.app.views['ipv4']
        vlsm = self.app.views['vlsm']
        for fetch in (lambda: [('IPv4', ipv4.subnet())],
                      lambda: [(f'VLAN {v.id} · {v.name}', s) for v, s in vlsm.allocation()]):
            try:
                for name, subnet in fetch():
                    candidates[subnet.net] = (name, subnet.reserved, '')
            except ValueError:
                continue
        for vid, name, _, ip, prefix, pool_name, reserved, exclusions in self.app.views['cisco'].catalog:
            if ip and prefix:
                try:
                    net = network(ip, prefix)
                except ValueError:
                    continue
                if net not in candidates or exclusions:
                    candidates[net] = (f'VLAN {vid} · {name}', reserved or '0', exclusions)
        return candidates

    def choose_subnet(self):
        options = self.candidate_subnets()
        if not options:
            self.status.set('Calcula primero una subred en IPv4 o VLSM.')
            return
        win = ctk.CTkToplevel(self)
        win.title('Elegir subred')
        win.geometry('480x240')
        win.transient(self.winfo_toplevel())
        display = {f'{net} · {value[0]}': net for net, value in options.items()}
        choice = ctk.CTkOptionMenu(win, values=list(display))
        choice.pack(fill='x', padx=16, pady=16)

        def use():
            net = display[choice.get()]
            _, reserved, custom = options[net]
            if self.values('custom')[0] and self.values('custom')[0] != custom:
                from tkinter import messagebox
                if not messagebox.askyesno('Exclusiones DHCP', '¿Reemplazar las exclusiones actuales?', parent=win):
                    return
            for key, value in zip(('ip', 'mask', 'reserved', 'custom'),
                                  (net.network_address, f'/{net.prefixlen}', reserved, custom)):
                self.vars[key].set(str(value))
            self.reused = (net, options[net])
            self.refresh()
            win.destroy()
        button(win, 'Usar subred', use, kind='primary').pack(pady=8)
        win.focus_set()

    def restore(self, state):
        self.reused = None
        super().restore(state)

    def pool_result(self):
        ip, mask, reserved, custom = self.values('ip', 'mask', 'reserved', 'custom')
        return pool(network(ip, mask, aligned=True), reserved, custom)

    def calculate(self):
        if not self.values('ip')[0]:
            self.clear()
            self.diagram.clear()
            self.set_result(None, 'Elige una subred del proyecto o escribe su dirección de red.')
            return
        result = self.pool_result()
        self.capacity.configure(text=f'{result.capacity} equipos pueden recibir una IP')
        self.enable_transfer(bool(result.capacity))
        s = result.subnet
        rows = [('Gateway recomendado', s.first), ('Broadcast', s.net.broadcast_address),
                ('Capacidad base tras reservas iniciales', s.capacity),
                ('Capacidad máxima del pool', result.capacity),
                ('Equipos que pueden recibir una IP', result.capacity)]
        rows += [('Exclusión', span(pair)) for pair in result.excluded]
        rows += [('Rango DHCP', span(pair)) for pair in result.available or (None,)]
        excluded = s.usable - result.capacity
        self.table.fill(rows)
        self.diagram.show(s, excluded=result.excluded)
        explanation = (procedure(s) + f'\n\nUnifica las exclusiones que se solapan o son contiguas. '
                       f'Resta las {excluded} IP únicas excluidas de las {s.usable} utilizables. '
                       f'Quedan {result.capacity} IP para clientes DHCP.')
        status = f'{result.capacity} direcciones DHCP' if result.capacity else 'Pool sin direcciones disponibles.'
        if self.reused and s.net == self.reused[0]:
            if self.candidate_subnets().get(s.net) != self.reused[1]:
                status += ' · La subred de origen cambió. Vuelve a seleccionarla para actualizar este cálculo.'
        self.set_result(Result(self.table.headers, rows, explanation), status, not result.capacity)

    def clear(self):
        self.capacity.configure(text='')
        self.enable_transfer(False)
        self.table.fill([])
        self.diagram.clear(True)
