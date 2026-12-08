from copy import deepcopy
from pathlib import Path
from tkinter import filedialog, messagebox
from zipfile import ZIP_DEFLATED, ZipFile

import customtkinter as ctk

from core.cisco_project import ROLES, apply_template, device_rows, project_outputs
from core.cisco_generator import HOSTNAME, identifier, generate, intervals
from core.validators import address, integer, network
from core.dhcp import pool
from core.subnetting import span
from .components import View, Result, Table, field, button, dialog
from .editors import RowEditor
from .cisco_widgets import IOSCode, PortPanel, device_cards
from .components import help_button
from .theme import card, label


FIELDS = {'model': '2960', 'hostname': 'Switch-Aula', 'role': 'Acceso',
          'routing': '0', 'portfast': '1', 'dhcp': '1', 'catalog_vlans': '', 'dns': '', 'svi': '1'}
VLAN_FIELDS = ('VLAN ID', 'Nombre', 'FastEthernet 0/ (p. ej. 1-4,7)', 'IPv4 SVI',
               'Máscara o CIDR', 'Pool DHCP', 'Reservas', 'Exclusiones (IP o IP-IP)')
LINK_FIELDS = ('Hostname origen', 'Gi0/ origen (1 o 2)', 'Hostname destino',
               'Gi0/ destino (1 o 2)', 'VLAN permitidas (p. ej. 10,20-30)')
TEMPLATE = [('10', '1-6'), ('20', '7-12'), ('30', '13-18'), ('40', '19-24')]


def default_device(**fields):
    return {**FIELDS, 'vlans': [], 'trunks': [], **fields}


def validate_project_state(data):
    def valid_rows(rows, width):
        return isinstance(rows, list) and all(
            isinstance(row, (tuple, list)) and len(row) == width and all(isinstance(item, str) for item in row)
            for row in rows)

    if not isinstance(data, dict) or not isinstance(data.get('devices'), list) or not data['devices']:
        raise ValueError('El proyecto Cisco debe incluir al menos un dispositivo.')
    active = data.get('active')
    if type(active) is not int or not 0 <= active < len(data['devices']):
        raise ValueError('El dispositivo seleccionado en el proyecto es inválido.')
    for key, width in (('catalog', 8), ('links', 5), ('template', 2)):
        if not valid_rows(data.get(key), width):
            raise ValueError(f'Tabla Cisco inválida: {key}.')
    for device in data['devices']:
        if not isinstance(device, dict) or any(not isinstance(device.get(key, FIELDS[key] if key in ('dns', 'svi') else None), str) for key in FIELDS):
            raise ValueError('Faltan datos de un dispositivo Cisco.')
        if device['model'] not in ('2960', '3560') or device['role'] not in ROLES:
            raise ValueError('Modelo o función Cisco inválidos.')
        if not valid_rows(device.get('vlans'), 8) or not valid_rows(device.get('trunks'), 2):
            raise ValueError('Tabla de puertos o VLAN inválida.')


class CiscoView(View):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.devices = [default_device()]
        self.active = 0
        self.catalog = []
        self.links = []
        self.template = []
        self.topology_window = None
        self.toolbar(educational=False)
        self.plan_notice = label(self.head, '', size=11, muted=True, anchor='w')
        self.plan_notice.pack(fill='x')
        shortcuts = ctk.CTkFrame(self.head, fg_color='transparent')
        shortcuts.pack(fill='x', pady=(4, 0))
        self.add_trunk = button(shortcuts, 'Agregar troncal', self.open_links)
        self.add_trunk.pack(side='left', padx=(0, 5))
        button(shortcuts, 'Ver cableado', self.show_wiring).pack(side='left', padx=(0, 5))
        button(shortcuts, 'Mapa de puertos', self.open_port_map).pack(side='left', padx=(0, 5))
        button(shortcuts, 'Traer cálculos', lambda: app.send_to_cisco('cisco')).pack(side='left', padx=(0, 5))
        generation = ctk.CTkFrame(self.head, fg_color='transparent')
        generation.pack(fill='x', pady=(4, 0))
        button(generation, 'Generar configuración de todos los dispositivos', self.generate_all, kind='primary').pack(side='left')

        devices = card(self.body)
        devices.pack(fill='x', pady=(0, 10))
        ctk.CTkLabel(devices, text='Dispositivos del proyecto', font=('Segoe UI', 17, 'bold')).pack(anchor='w', padx=10)
        self.selector = ctk.CTkOptionMenu(devices, values=['1 · Switch-Aula'], command=self.select_device)
        self.selector.pack(anchor='w', padx=10, pady=4)
        self.device_grid = ctk.CTkFrame(devices, fg_color='transparent')
        self.device_grid.pack(fill='x', padx=10, pady=5)
        controls = ctk.CTkFrame(devices, fg_color='transparent')
        controls.pack(fill='x', padx=10, pady=(0, 8))
        for title, action in [('Agregar', self.add_device), ('Duplicar', self.duplicate_device),
                              ('Eliminar', self.remove_device), ('Plantilla de puertos', self.open_template)]:
            button(controls, title, action, kind='danger' if title == 'Eliminar' else 'secondary').pack(side='left', padx=(0, 5))

        button(devices, 'Cargar Práctica 02', self.load_practice).pack(anchor='w', padx=10, pady=(0, 8))
        settings = card(self.body)
        label(settings, 'Editar switch seleccionado', size=16, bold=True).pack(anchor='w', padx=10, pady=(8, 0))
        settings.pack(fill='x', pady=(0, 10))
        for key, initial in FIELDS.items():
            self.var(key, initial)
        for title, key, options in [('Modelo', 'model', ['2960', '3560']), ('Función', 'role', list(ROLES))]:
            ctk.CTkLabel(settings, text=title).pack(anchor='w', padx=10)
            ctk.CTkOptionMenu(settings, values=options, variable=self.vars[key]).pack(anchor='w', padx=10)
        self.hostname = field(settings, 'Hostname', self.vars['hostname'])
        field(settings, 'VLAN del catálogo en este dispositivo (vacío = todas)', self.vars['catalog_vlans'])
        self.options = {}
        for title, key in [('Enrutamiento entre VLAN (3560)', 'routing'),
                           ('Servidor DHCP (3560)', 'dhcp'), ('Interfaces SVI del catálogo', 'svi'), ('PortFast en puertos de acceso', 'portfast')]:
            option_line = ctk.CTkFrame(settings, fg_color='transparent')
            option_line.pack(fill='x', padx=10, pady=3)
            self.options[key] = ctk.CTkCheckBox(option_line, text=title, variable=self.vars[key], onvalue='1', offvalue='0')
            self.options[key].pack(side='left')
            help_button(option_line, {'routing': 'Enrutamiento entre VLAN', 'dhcp': 'DHCP', 'portfast': 'PortFast', 'svi': 'SVI'}[key]).pack(side='left')

        self.port_panel = PortPanel(self.body, self)
        self.port_panel.pack(fill='x', pady=(0, 12))
        shared_fields = (*VLAN_FIELDS[:2], *VLAN_FIELDS[3:])
        self.dns_field = field(settings, 'Servidor DNS IPv4 para los pools DHCP (opcional)', self.vars['dns'])

        self.catalog_editor = RowEditor(self.body, 'VLAN compartidas del proyecto', shared_fields,
                                        self.catalog_changed, lambda: ('',) * len(shared_fields),
                                        self.validate_catalog)
        self.catalog_editor.pack(fill='x', pady=(0, 4))
        button(self.body, 'Ver rangos DHCP de la VLAN', self.catalog_ranges).pack(anchor='w', pady=(0, 10))
        self.trunks = RowEditor(self.body, 'Troncales locales del dispositivo',
                                ('GigabitEthernet 0/ (1, 2 o 1-2)', 'VLAN permitidas'),
                                self.schedule, lambda: ('', self.allowed()))
        self.trunks.pack(fill='x', pady=(0, 10))
        self.vlans = RowEditor(self.body, 'VLAN y puertos de este dispositivo', VLAN_FIELDS,
                               self.schedule, lambda: ('',) * len(VLAN_FIELDS))
        self.vlans.pack(fill='x', pady=(0, 10))
        self.output = IOSCode(self.body)
        self.output.pack(fill='both', expand=True)
        self.refresh()

    def state(self):
        return {**super().state(), 'vlans': self.vlans.rows, 'trunks': self.trunks.rows}

    def capture(self):
        current = self.state()
        old = self.devices[self.active]['hostname']
        new = current['hostname'].strip()
        current['hostname'] = new
        if new != old:
            identifier(new, 'Hostname', HOSTNAME)
            if any(i != self.active and d['hostname'].casefold() == new.casefold() for i, d in enumerate(self.devices)):
                raise ValueError(f'Hostname repetido: {new}.')
            self.links = [(new if a == old else a, p, new if b == old else b, q, v)
                          for a, p, b, q, v in self.links]
        self.devices[self.active] = current
        self.update_selector()

    def project_state(self):
        self.capture()
        return {'devices': self.devices, 'catalog': self.catalog, 'links': self.links,
                'template': self.template, 'active': self.active}

    def restore_project(self, data):
        self.devices = [default_device(**deepcopy(device)) for device in data['devices']]
        self.catalog = [tuple(row) for row in data['catalog']]
        self.links = [tuple(row) for row in data['links']]
        self.template = [tuple(row) for row in data['template']]
        self.load_device(data['active'])
        self.update_catalog()

    def restore(self, state):
        self.restore_project({'devices': [default_device(**state)], 'catalog': [], 'links': [], 'template': [], 'active': 0})

    def load_device(self, index):
        self.active = index
        device = self.devices[index]
        super().restore(device)
        self.vlans.replace(device['vlans'])
        self.trunks.replace(device['trunks'])
        self.update_selector()

    def update_selector(self):
        names = [f'{i+1} · {d["hostname"]}' for i, d in enumerate(self.devices)]
        self.selector.configure(values=names)
        self.selector.set(names[self.active])
        snapshot = (names, self.active, repr(self.devices), repr(self.catalog), repr(self.links))
        if getattr(self, 'card_snapshot', None) != snapshot:
            self.card_snapshot = snapshot
            device_cards(self.device_grid, self.devices, self.active,
                         lambda index: self.select_device(names[index]), self.catalog, self.links)

    def select_device(self, choice):
        if self.try_capture():
            self.load_device(int(choice.split(' · ', 1)[0]) - 1)
        self.update_selector()

    def try_capture(self):
        try:
            self.capture()
        except ValueError as error:
            self.error(error)
            return False
        return True

    def add_device(self):
        self.new_device(False)

    def duplicate_device(self):
        self.new_device(True)

    def new_device(self, duplicate):
        if not self.try_capture():
            return
        n = len(self.devices) + 1
        while any(d['hostname'].casefold() == f'switch-{n}' for d in self.devices):
            n += 1
        if duplicate:
            device = deepcopy(self.devices[self.active])
            device['hostname'] = f'Switch-{n}'
        else:
            device = default_device(hostname=f'Switch-{n}')
        self.devices.append(device)
        self.load_device(len(self.devices) - 1)
        self.hostname.focus_set()

    def remove_device(self):
        if len(self.devices) == 1:
            self.error('El proyecto necesita al menos un dispositivo.')
            return
        if not self.try_capture():
            return
        name = self.devices[self.active]['hostname']
        if messagebox.askyesno('Eliminar dispositivo', f'¿Eliminar {name} y sus enlaces del proyecto?', parent=self):
            self.links = [link for link in self.links if name not in (link[0], link[2])]
            del self.devices[self.active]
            self.load_device(min(self.active, len(self.devices) - 1))

    def update_catalog(self):
        self.catalog_editor.replace([(*row[:2], *row[3:]) for row in self.catalog])

    def catalog_ranges(self):
        try:
            row = self.catalog[self.catalog_editor.table.selected()]
            _, name, _, gateway, mask, _, reserved, exclusions = row
            result = pool(network(gateway, mask), reserved or '0', exclusions, gateway=address(gateway))
        except ValueError as error:
            self.error(error)
            return
        excluded = '\n'.join(span(pair) for pair in result.excluded)
        available = '\n'.join(span(pair) for pair in result.available) or 'Sin direcciones'
        dialog(self, f'DHCP · {name}', f'Red {result.subnet.net}\nGateway {gateway}\n\n'
               f'Exclusiones\n{excluded}\n\nRangos disponibles ({result.capacity} IP)\n{available}')

    def catalog_changed(self):
        self.catalog = [(*row[:2], '', *row[2:]) for row in self.catalog_editor.rows]
        self.schedule()

    def validate_catalog(self, rows):
        generate('3560', 'Plan', [(*row[:2], '', *row[2:]) for row in rows], [], False, True)

    def import_rows(self, rows, *, upgrade=True):
        self.capture()
        self.catalog = rows
        # Upgrade the initial placeholder only. Explicitly created devices keep their roles.
        current = self.devices[self.active]
        if upgrade and len(self.devices) == 1 and all(current[key] == FIELDS[key] for key in ('model', 'role', 'hostname')) and not current['vlans']:
            current.update(model='3560', role='Multicapa', dhcp='1')
            self.load_device(self.active)
        self.update_catalog()
        self.refresh()

    def allowed(self):
        ids = {row[0] for row in self.catalog} | {row[0] for row in self.vlans.rows if row[0]}
        return ','.join(sorted(ids, key=lambda value: (not value.isdecimal(), len(value), value)))

    def wiring_rows(self):
        devices = {device['hostname'].casefold(): device['hostname'] for device in self.devices}
        access = []
        for device in self.devices:
            for row in device_rows(device, self.catalog):
                vid, name, ports = row[:3]
                if ports:
                    groups, _ = intervals(ports, 'Puerto FastEthernet', 24)
                    formatted = ', '.join(f'Fa0/{lo}' if lo == hi else f'Fa0/{lo} – Fa0/{hi}'
                                          for lo, hi in groups)
                    access.append((device['hostname'], formatted, vid, name))
        connections = [(devices.get(a.casefold(), a), f'Gi0/{p}', devices.get(b.casefold(), b),
                        f'Gi0/{q}', vlans) for a, p, b, q, vlans in self.links]
        for device in self.devices:
            for ports, vlans in device['trunks']:
                groups, _ = intervals(ports, 'Puerto GigabitEthernet', 2)
                for lo, hi in groups:
                    for port in range(lo, hi+1):
                        connections.append((device['hostname'], f'Gi0/{port}', 'Equipo externo', '', vlans))
        return access, connections

    def show_wiring(self):
        if not self.try_capture():
            return
        try:
            access, connections = self.wiring_rows()
        except ValueError as error:
            self.error(error)
            return
        win = ctk.CTkToplevel(self)
        win.title('Cableado del proyecto')
        win.geometry(f'{min(850, win.winfo_screenwidth()-65)}x{min(620, win.winfo_screenheight()-100)}')
        win.transient(self.winfo_toplevel())
        body = ctk.CTkScrollableFrame(win)
        body.pack(fill='both', expand=True, padx=10, pady=10)
        sections = [
            ('Interconexi?n entre switches', 'Une cada puerto de origen con el puerto de destino de su fila.',
             ('Origen', 'Puerto origen', 'Destino', 'Puerto destino', 'VLAN permitidas'), connections,
             'Todav?a no hay troncales. Usa ?Agregar troncal? en el generador.'),
            ('Puertos de acceso para PC', 'Conecta cada PC a un puerto libre del rango de su VLAN.',
             ('Switch', 'Rango de puertos', 'VLAN', 'Departamento'), access,
             'Todav?a no hay puertos de acceso. Usa ?Plantilla de puertos? o edita un switch.'),
        ]
        for title, instruction, headers, rows, empty in sections:
            ctk.CTkLabel(body, text=title, font=('Segoe UI', 17, 'bold')).pack(anchor='w', pady=(8, 0))
            ctk.CTkLabel(body, text=instruction if rows else empty, wraplength=565).pack(anchor='w', pady=(0, 4))
            if rows:
                table = Table(body, headers, height=min(len(rows), 10), wide=True)
                table.tree.column(0, width=155)
                table.tree.column(1, width=165)
                table.fill(rows)
                table.pack(fill='x', pady=(0, 8))
        button(win, 'Cerrar', win.destroy).pack(pady=(0, 10))
        win.focus_set()

    def open_port_map(self):
        if not self.try_capture():
            return
        win = ctk.CTkToplevel(self)
        win.title('Mapa de puertos de los switches')
        win.geometry(f'{min(640, win.winfo_screenwidth()-65)}x390')
        win.transient(self.winfo_toplevel())
        controls = ctk.CTkFrame(win, fg_color='transparent')
        controls.pack(fill='x', padx=12, pady=(10, 0))
        names = [device['hostname'] for device in self.devices]
        menu = ctk.CTkOptionMenu(controls, values=names, command=lambda name: select(name))
        menu.set(names[self.active])
        menu.pack(side='left')
        help_button(controls, 'Trunk').pack(side='left')
        panel = PortPanel(win, self)
        panel.pack(fill='x', padx=14, pady=10)
        panel.refresh()

        def select(name):
            self.select_device(f'{names.index(name)+1} · {name}')
            panel.refresh()
        button(win, 'Cerrar', win.destroy).pack(pady=5)
        win.focus_set()

    def open_links(self):
        if not self.try_capture():
            return
        if self.topology_window is not None and self.topology_window.winfo_exists():
            self.topology_window.lift()
            return
        win = self.topology_window = ctk.CTkToplevel(self)
        win.title('Enlaces troncales del proyecto')
        win.geometry(f'{min(770, win.winfo_screenwidth()-65)}x380')
        win.transient(self.winfo_toplevel())
        win.grab_set()
        names = [device['hostname'] for device in self.devices]
        ctk.CTkLabel(win, text='Dispositivos: ' + ', '.join(names), wraplength=710).pack(fill='x', padx=12, pady=6)

        def changed():
            self.links = editor.rows
            self.schedule()

        if len(names) > 1:
            headers = LINK_FIELDS
            get_defaults = lambda: (names[self.active], '1', next(n for n in names if n != names[self.active]), '1', self.allowed())
            rows = self.links
            validate = lambda candidate: project_outputs(self.devices, self.catalog, candidate)
        else:
            headers = self.trunks.table.headers
            get_defaults = self.trunks.defaults
            rows = self.trunks.rows
            def changed():
                self.trunks.replace(editor.rows)
                self.capture()
            def validate(candidate):
                device = {**self.devices[self.active], 'trunks': candidate}
                project_outputs([device], self.catalog, [])
        editor = RowEditor(win, 'Enlaces troncales' if len(names) > 1 else 'Troncales locales', headers,
                           lambda: None, get_defaults, validate,
                           {0: names, 2: names, 1: ['1', '2'], 3: ['1', '2']} if len(names) > 1 else None)
        editor.replace(rows)
        editor.change = changed
        editor.pack(fill='both', expand=True, padx=12, pady=10)
        button(win, 'Cerrar', win.destroy).pack(pady=(0, 10))
        win.focus_set()

    def open_template(self):
        if not self.try_capture():
            return
        win = ctk.CTkToplevel(self)
        win.title('Plantilla de distribución de puertos')
        win.geometry('670x570')
        win.transient(self.winfo_toplevel())
        win.grab_set()
        body = ctk.CTkScrollableFrame(win)
        body.pack(fill='both', expand=True, padx=12, pady=10)
        editor = RowEditor(body, 'Plantilla FastEthernet', ('VLAN ID', 'Puertos (p. ej. 1-6)'),
                           lambda: None, lambda: ('', ''))
        editor.pack(fill='x')
        editor.replace(self.template)
        editor.change = lambda: setattr(self, 'template', editor.rows.copy())
        button(body, 'Cargar ejemplo de cuatro VLAN', lambda: editor.replace(TEMPLATE)).pack(anchor='w', pady=5)
        targets = []
        ctk.CTkLabel(body, text='Aplicar a los dispositivos seleccionados').pack(anchor='w')
        for device in self.devices:
            checked = ctk.BooleanVar(value=device['role'] == 'Acceso')
            ctk.CTkCheckBox(body, text=device['hostname'], variable=checked).pack(anchor='w', pady=3)
            targets.append(checked)

        def apply():
            try:
                if not editor.rows or not any(value.get() for value in targets):
                    raise ValueError('Agrega filas a la plantilla y selecciona al menos un dispositivo.')
                ids = [integer(row[0], 'VLAN ID', 1, 4094) for row in editor.rows]
                if len(ids) != len(set(ids)):
                    raise ValueError('La plantilla tiene VLAN duplicadas.')
                devices = [apply_template(device, self.catalog, editor.rows) if choice.get() else device
                           for device, choice in zip(self.devices, targets)]
                project_outputs(devices, self.catalog, self.links)
            except ValueError as error:
                messagebox.showerror('Plantilla', str(error), parent=win)
                return
            self.devices = devices
            self.load_device(self.active)
            win.destroy()

        button(win, 'Aplicar plantilla', apply).pack(pady=(0, 10))

    def load_practice(self):
        if not messagebox.askyesno('Práctica Cisco', '¿Cargar la práctica y reemplazar los datos de VLSM y Cisco del proyecto?', parent=self):
            return
        from core.cisco_plan import combine
        from core.vlsm import allocate, vlan
        from .vlsm_view import PRACTICE
        host, sw1, sw2 = 'Switch-Host', 'Switch-01', 'Switch-02'
        practice = [(*row[:4], f'DHCP-{row[0]}') for row in PRACTICE]
        catalog = combine(None, allocate('192.168.0.0/23', [vlan(row) for row in practice]), None, [])
        devices = [default_device(model='3560', role='Multicapa', hostname=host),
                   *[apply_template(default_device(hostname=name), catalog, TEMPLATE) for name in (sw1, sw2)]]
        allowed = '10,20,30,40'
        self.restore_project({'devices': devices, 'catalog': catalog,
                              'links': [(host, '1', sw1, '1', allowed), (host, '2', sw2, '1', allowed)],
                              'template': TEMPLATE, 'active': 0})
        vlsm = self.app.views['vlsm']
        vlsm.vars['base'].set('192.168.0.0/23')
        vlsm.editor.replace(practice)
        self.show_wiring()

    def calculate(self):
        self.capture()
        device = self.devices[self.active]
        l3 = device['model'] == '3560' and device['role'] != 'Acceso'
        for key in ('routing', 'dhcp', 'svi'):
            self.options[key].configure(state='normal' if l3 else 'disabled')
        self.port_panel.refresh()
        self.dns_field.configure(state='normal' if l3 and device['dhcp'] == '1' else 'disabled')
        cli = project_outputs(self.devices, self.catalog, self.links)[device['hostname']]
        self.show_output(cli)
        lines = cli.splitlines()
        self.set_result(Result(('Línea', 'Comando'), list(enumerate(lines, 1)), plain=cli),
                        f'{device["hostname"]} · Cisco {device["model"]} · {len(lines)} comandos')

    def generate_all(self):
        if not self.try_capture():
            return
        try:
            configs = project_outputs(self.devices, self.catalog, self.links)
        except ValueError as error:
            self.error(error)
            return
        models = {device['hostname']: device['model'] for device in self.devices}
        win = ctk.CTkToplevel(self)
        win.title('Configuraciones Cisco del proyecto')
        win.geometry(f'{min(925, win.winfo_screenwidth()-65)}x{min(635, win.winfo_screenheight()-100)}')
        win.transient(self.winfo_toplevel())
        header = ctk.CTkFrame(win, fg_color='transparent')
        header.pack(fill='x', padx=10, pady=(10, 0))
        tabs = ctk.CTkTabview(win)
        tabs.pack(fill='both', expand=True, padx=10, pady=10)
        selector = ctk.CTkOptionMenu(header, values=list(configs), command=tabs.set)
        selector.pack(side='left')
        tabs.configure(command=lambda: selector.set(tabs.get()))
        button(header, 'Exportar todos en ZIP', lambda: self.export_zip(win, configs)).pack(side='right')
        for hostname, cli in configs.items():
            pane = tabs.add(hostname)
            lines = cli.splitlines()
            ctk.CTkLabel(pane, text=f'{hostname} · Cisco {models[hostname]} · {len(lines)} comandos').pack(anchor='w')
            controls = ctk.CTkFrame(pane, fg_color='transparent')
            controls.pack(fill='x', pady=5)
            button(controls, 'Copiar', lambda cli=cli: self.copy_cli(cli)).pack(side='left', padx=(0, 5))
            button(controls, 'Exportar TXT', lambda host=hostname, cli=cli: self.export_txt(win, host, cli)).pack(side='left')
            text = IOSCode(pane)
            text.pack(fill='both', expand=True)
            text.show(cli)
        win.focus_set()

    def copy_cli(self, cli):
        self.clipboard_clear()
        self.clipboard_append(cli)

    def export_txt(self, parent, hostname, cli):
        path = filedialog.asksaveasfilename(parent=parent, initialfile=f'{hostname}.txt',
                                            defaultextension='.txt', filetypes=[('TXT', '*.txt')])
        if path:
            try:
                Path(path).write_text(cli, encoding='utf-8')
            except OSError as error:
                messagebox.showerror('Exportación', str(error), parent=parent)

    def export_zip(self, parent, configs):
        path = filedialog.asksaveasfilename(parent=parent, initialfile='Cisco.zip',
                                            defaultextension='.zip', filetypes=[('ZIP', '*.zip')])
        if path:
            try:
                with ZipFile(path, 'w', compression=ZIP_DEFLATED) as bundle:
                    for hostname, cli in configs.items():
                        bundle.writestr(f'{hostname}.txt', cli)
            except OSError as error:
                messagebox.showerror('Exportación', str(error), parent=parent)

    def show_output(self, value):
        self.output.show(value)

    def clear(self):
        self.show_output('')

    def error(self, error):
        messagebox.showerror('Generador Cisco', str(error), parent=self)
