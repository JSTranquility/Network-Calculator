import customtkinter as ctk

from core.vlsm import allocate, vlan
from core.subnetting import span
from .components import View, Table, Result, field, Distribution, button
from .department_editor import DepartmentEditor
from .theme import card, label, vlan_color
from core.validators import network


PRACTICE = [('10', 'Gerencia', '30', '5', 'GERENCIA'),
            ('20', 'Contabilidad', '50', '5', 'CONTABILIDAD'),
            ('30', 'Ventas', '100', '5', 'VENTAS'),
            ('40', 'Soporte', '20', '5', 'SOPORTE')]
HEADERS = ('VLAN ID', 'Departamento', 'Equipos', 'Red', 'CIDR', 'Máscara', 'Gateway',
           'Broadcast', 'Primera utilizable', 'Última utilizable', 'Rango reservado', 'Rango DHCP',
           'Capacidad DHCP', 'Sobrantes', 'Pool DHCP')


class VLSMView(View):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.toolbar()
        bar = card(self.body)
        bar.pack(fill='x', pady=(0, 10))
        field(bar, 'Bloque de red que quieres dividir', self.var('base', ''), '192.168.0.0/23', 'CIDR')
        button(bar, 'Calcular subredes', self.refresh, kind='primary').pack(side='left', padx=10, pady=(0, 9))
        button(bar, 'Cargar práctica /23', self.practice).pack(side='left', padx=10, pady=(0, 9))
        self.transfer_buttons('vlsm')
        self.editor = DepartmentEditor(self.body,
                                ('VLAN ID', 'Departamento', 'Equipos', 'IP reservadas', 'Pool DHCP'),
                                self.schedule, lambda: ('', '', '', app.reservations, ''), self.validate)
        self.editor.pack(fill='x', pady=(0, 10))
        self.overview = ctk.CTkFrame(self.body, fg_color='transparent')
        self.overview.pack(fill='x', pady=(2, 8))
        self.table = Table(self.body, HEADERS, height=7, wide=True)
        for col in (10, 11):
            self.table.tree.column(col, width=235)
        self.table.pack(fill='x', pady=(0, 10))
        self.diagram_label = ctk.CTkLabel(self.body, text='', anchor='w')
        self.diagram_label.pack(fill='x')
        self.diagram = Distribution(self.body)
        self.diagram.pack(fill='x')
        self.table.tree.bind('<<TreeviewSelect>>', self.show_selection)
        self.plan = []
        self.refresh()

    def validate(self, rows):
        items = [vlan(row) for row in rows]
        if len({v.id for v in items}) != len(items):
            raise ValueError('Hay IDs de VLAN duplicados.')
        if len({v.pool.casefold() for v in items}) != len(items):
            raise ValueError('Hay nombres de pool duplicados.')

    def practice(self):
        self.vars['base'].set('192.168.0.0/23')
        self.editor.replace(PRACTICE)

    def send(self):
        self.app.send_to_cisco('vlsm')

    def state(self):
        return {**super().state(), 'vlans': self.editor.rows}

    def restore(self, state):
        super().restore(state)
        self.editor.replace(state.get('vlans', []))

    def allocation(self):
        return allocate(self.values('base')[0], [vlan(row) for row in self.editor.rows])

    def calculate(self):
        if not self.values('base')[0] or not self.editor.rows:
            self.clear()
            self.diagram.clear()
            self.set_result(None, 'Escribe una red base y agrega al menos un departamento.')
            return
        self.plan = self.allocation()
        self.draw_overview()
        rows = []
        steps = ['1. Para cada VLAN, suma equipos, reservas (mínimo una para el gateway) y dos IP especiales.',
                 '2. Redondea a la siguiente potencia de dos y asigna los bloques de mayor a menor, '
                 'en fronteras alineadas.\n']
        for v, s in self.plan:
            rows.append((v.id, v.name, v.hosts, s.net.network_address, f'/{s.net.prefixlen}', s.net.netmask,
                         s.first, s.net.broadcast_address, s.first, s.last, span((s.first, s.first+s.held-1)),
                         span(s.available), s.capacity, s.surplus, v.pool))
            steps.append(f'VLAN {v.id} · {v.hosts} + {s.held} + 2 ≤ 2^{s.bits} = {s.net.num_addresses}. '
                         f'Red {s.net}. DHCP = {s.usable} − {s.held} = {s.capacity}. Sobran {s.surplus}.')
        self.table.fill(rows)
        self.table.tree.selection_set('0')
        self.show_selection()
        self.enable_transfer(True)
        self.set_result(Result(HEADERS, rows, '\n'.join(steps)), f'{len(rows)} VLAN asignadas · Selecciona una fila para ver su distribución.')

    def draw_overview(self):
        for child in self.overview.winfo_children():
            child.destroy()
        base = network(self.values('base')[0], aligned=True)
        bar = ctk.CTkFrame(self.overview, fg_color='transparent')
        bar.pack(fill='x')
        used = 0
        for index, (item, subnet) in enumerate(self.plan):
            size = subnet.net.num_addresses
            used += size
            bar.grid_columnconfigure(index, weight=size, minsize=0)
            ctk.CTkFrame(bar, height=16, width=1, corner_radius=3,
                         fg_color=vlan_color(item.id)).grid(row=0, column=index, sticky='ew', padx=1)
        free = base.num_addresses - used
        if free:
            index = len(self.plan)
            bar.grid_columnconfigure(index, weight=free)
            ctk.CTkFrame(bar, height=16, width=1, fg_color=('#ced1e5', '#36394f')).grid(row=0, column=index, sticky='ew')
        legend = ctk.CTkFrame(self.overview, fg_color='transparent')
        legend.pack(fill='x', pady=3)
        for index, (item, subnet) in enumerate(self.plan):
            button(legend, f'VLAN {item.id}  /{subnet.net.prefixlen}',
                   lambda index=index: self.table.tree.selection_set(str(index)),
                   kind='quiet').grid(row=index // 3, column=index % 3, sticky='w')
        label(self.overview, f'{used} IP asignadas · {free} IP libres', muted=True).pack(anchor='w')

    def show_selection(self, *_):
        if self.plan and self.table.tree.selection():
            v, s = self.plan[self.table.selected()]
            self.diagram_label.configure(text=f'Distribución · VLAN {v.id} — {v.name}')
            self.diagram.show(s)

    def clear(self):
        for child in self.overview.winfo_children():
            child.destroy()
        self.plan = []
        self.table.fill([])
        self.diagram_label.configure(text='')
        self.diagram.clear(True)
        self.enable_transfer(False)
