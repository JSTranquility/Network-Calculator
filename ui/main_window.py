from datetime import datetime
from pathlib import Path
from dataclasses import replace
from tkinter import filedialog, messagebox, simpledialog

import customtkinter as ctk

from core.validators import integer, network
from core.cisco_plan import combine
from core.cisco_generator import generate
from utils.storage import DATA, read, write
from .components import ScrollArea, Table, View, Result, button, dialog, table_theme
from .subnet_view import SubnetView, MasksView
from .vlsm_view import VLSMView
from .dhcp_view import DHCPView
from .cisco_view import CiscoView, default_device, validate_project_state
from .settings_view import SettingsView
from .education import GLOSSARY
from .theme import ACCENT, BACKGROUND, BORDER, ICONS, SIDEBAR, card, label
from .wizard import Wizard


TITLE = 'Network Calculator — Cisco & Subnetting'


def local_data(filename, expected, fallback):
    try:
        value = read(DATA / filename)
        return value if isinstance(value, expected) else fallback
    except (OSError, ValueError):
        return fallback


class HistoryView(View):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.toolbar(educational=False, history=False)
        self.table = Table(self.body, ('Fecha', 'Sección'), height=16)
        self.table.pack(fill='both', expand=True, pady=(0, 8))
        button(self.body, 'Ver cálculo seleccionado', self.inspect).pack(anchor='w')
        self.table.tree.bind('<<TreeviewSelect>>', self.select)
        self.table.tree.bind('<Double-1>', lambda _: self.inspect())
        self.reload()

    def reload(self):
        self.table.fill([(item['date'], item['view']) for item in self.app.history])
        self.set_result(None, 'Selecciona un cálculo guardado.' if self.app.history else 'Todavía no hay cálculos guardados.')

    def select(self, *_):
        if self.table.tree.selection():
            item = self.app.history[self.table.selected()]
            self.set_result(Result(tuple(item['headers']), item['rows'], item['explanation'], item['plain']),
                            f"Cálculo guardado · {item['view']}")

    def inspect(self):
        if self.result:
            dialog(self, 'Cálculo guardado', self.result.text() + '\n' + self.result.explanation)


class NetworkCalculator(ctk.CTk):
    def __init__(self):
        prefs = local_data('settings.json', dict, {})
        mode = prefs.get('mode', 'Oscuro')
        self.mode = mode if mode in ('Claro', 'Oscuro') else 'Oscuro'
        try:
            self.reservations = str(integer(prefs.get('reserved', '5'), 'Reservas'))
        except ValueError:
            self.reservations = '5'
        records = local_data('history.json', list, [])
        keys = {'date', 'view', 'headers', 'rows', 'explanation', 'plain'}
        self.history = [item for item in records if isinstance(item, dict) and keys <= item.keys()]
        ctk.set_appearance_mode('Dark' if self.mode == 'Oscuro' else 'Light')
        ctk.set_default_color_theme('blue')
        super().__init__(fg_color=BACKGROUND)
        self.recents = [item for item in local_data('recent.json', list, []) if isinstance(item, str)]
        self.project_path = None
        self.title(TITLE)
        self.geometry(f'{min(1280, self.winfo_screenwidth()-48)}x{min(830, self.winfo_screenheight()-95)}')
        self.minsize(800, 545)
        table_theme(self.mode == 'Oscuro')
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        side = ctk.CTkFrame(self, width=210, corner_radius=0, fg_color=SIDEBAR)
        side.grid(row=0, column=0, sticky='ns')
        brand = ctk.CTkFrame(side, fg_color='transparent')
        brand.pack(fill='x', padx=14, pady=(17, 10))
        label(brand, '◈', size=22, bold=True, fg_color=ACCENT, width=34, height=34,
              corner_radius=8).pack(side='left', padx=(0, 8))
        label(brand, 'Network\nCalculator', size=16, bold=True, justify='left').pack(side='left')
        nav = ScrollArea(side, width=174, fg_color='transparent')
        nav.pack(fill='both', expand=True, padx=(4, 2))
        projects = ctk.CTkFrame(side, fg_color='transparent')
        projects.pack(fill='x', padx=12, pady=12)
        button(projects, 'Guardar proyecto', self.save_project, kind='primary').pack(fill='x', pady=(0, 6))
        button(projects, 'Cargar proyecto', self.open_project).pack(fill='x')

        main = ctk.CTkFrame(self, fg_color='transparent')
        main.grid(row=0, column=1, sticky='nsew', padx=20, pady=15)
        self.heading = ctk.CTkLabel(main, text='', anchor='w', font=('Segoe UI', 29, 'bold'))
        self.heading.pack(fill='x', pady=(0, 8))
        self.content = ctk.CTkFrame(main, fg_color='transparent')
        self.content.pack(fill='both', expand=True)
        self.names = {
            'home': 'Inicio', 'wizard': 'Modo guiado', 'ipv4': 'Calculadora IPv4', 'masks': 'Calculadora de máscaras',
            'vlsm': 'VLSM', 'dhcp': 'DHCP', 'cisco': 'Generador Cisco', 'reference': 'Tabla de máscaras',
            'glossary': 'Glosario de redes', 'history': 'Historial de cálculos', 'settings': 'Configuración',
        }
        self.views = {
            'home': self.home(), 'wizard': Wizard(self.content, self), 'ipv4': SubnetView(self.content, self),
            'masks': SubnetView(self.content, self, automatic=True),
            'vlsm': VLSMView(self.content, self), 'dhcp': DHCPView(self.content, self),
            'cisco': CiscoView(self.content, self), 'reference': MasksView(self.content, self),
            'glossary': self.glossary(), 'history': HistoryView(self.content, self),
            'settings': SettingsView(self.content, self),
        }
        self.nav = {}
        for key, title in self.names.items():
            if key == 'ipv4':
                label(nav, 'Herramientas avanzadas', size=11, muted=True, anchor='w').pack(fill='x', pady=(12, 2))
            item = button(nav, f'{ICONS[key]}  {title}', lambda key=key: self.show(key), anchor='w',
                          height=31, kind='quiet')
            item.pack(fill='x', pady=2)
            self.nav[key] = item
        self.current = None
        self.bind('<Control-s>', lambda _: self.save_project())
        self.bind('<Control-o>', lambda _: self.open_project())
        self.show('home')

    def show(self, key):
        if self.current:
            self.views[self.current].pack_forget()
            self.nav[self.current].configure(fg_color='transparent', text_color=('#193753', '#dfecfa'))
        self.current = key
        self.heading.configure(text=self.names[key])
        self.nav[key].configure(fg_color=ACCENT, text_color='white')
        self.views[key].pack(fill='both', expand=True)
        if key == 'wizard':
            self.views[key].render()
        elif key == 'home':
            self.update_recents()
        elif key == 'cisco':
            self.check_address_plan()
        elif key == 'dhcp':
            self.views['dhcp'].refresh()

    def home(self):
        frame = ScrollArea(self.content, fg_color='transparent')
        hero = card(frame)
        hero.pack(fill='x', pady=(0, 10))
        label(hero, 'Diseña tu red desde cero', size=28, bold=True, anchor='w').pack(fill='x', padx=17, pady=(13, 0))
        label(hero, 'Planifica las direcciones, conecta tus switches y genera la configuración para Packet Tracer.',
              muted=True, wraplength=590, justify='left', anchor='w').pack(fill='x', padx=17)
        actions = ctk.CTkFrame(hero, fg_color='transparent')
        actions.pack(fill='x', padx=17, pady=(9, 15))
        for title, action, kind in [('Crear nuevo proyecto', self.new_workspace, 'primary'),
                                    ('Continuar proyecto', self.continue_project, 'secondary'),
                                    ('Abrir proyecto', self.open_project, 'quiet')]:
            button(actions, title, action, kind=kind).pack(side='left', padx=(0, 5))
        label(frame, 'Proyectos recientes', bold=True, size=16).pack(anchor='w')
        self.recent_box = ctk.CTkFrame(frame, fg_color='transparent')
        self.recent_box.pack(fill='x', pady=(2, 9))
        self.home_cards(frame, 'Ejemplos prácticos', [
            ('▦  Práctica 02', 'VLAN aisladas y DHCP centralizado', lambda: self.new_workspace('02')),
            ('⇄  Práctica 03', 'Comunicación entre VLAN, DNS y HTTP', lambda: self.new_workspace('03')),
        ])
        self.home_cards(frame, 'Herramientas individuales', [
            ('⊞  Calculadora IPv4', 'Red, gateway y capacidad disponible', lambda: self.show('ipv4')),
            ('▧  Calculadora de máscaras', 'Elige la máscara según los equipos', lambda: self.show('masks')),
            ('▦  VLSM', 'Divide una red entre departamentos', lambda: self.show('vlsm')),
            ('⇄  DHCP', 'Determina qué direcciones se asignarán', lambda: self.show('dhcp')),
            ('▤  Generador Cisco', 'Configura switches 2960 y 3560', lambda: self.show('cisco')),
            ('?  Glosario', 'Consulta los términos de redes', lambda: self.show('glossary')),
        ])
        return frame

    def home_cards(self, parent, heading, cards):
        label(parent, heading, bold=True, size=16).pack(anchor='w')
        grid = ctk.CTkFrame(parent, fg_color='transparent')
        grid.pack(fill='x', pady=(3, 8))
        for index, (title, explanation, action) in enumerate(cards):
            tile = card(grid)
            tile.grid(row=index//2, column=index%2, sticky='ew', padx=(0, 7), pady=(0, 6))
            grid.grid_columnconfigure(index%2, weight=1, uniform='tiles')
            button(tile, title, action, anchor='w', kind='quiet').pack(fill='x', padx=5, pady=(4, 0))
            label(tile, explanation, size=11, muted=True, anchor='w', wraplength=230,
                  justify='left').pack(fill='x', padx=12, pady=(0, 7))

    def update_recents(self):
        for child in self.recent_box.winfo_children():
            child.destroy()
        paths = [path for path in self.recents if Path(path).is_file()][:4]
        if not paths:
            label(self.recent_box, 'Los proyectos guardados aparecerán aquí.', muted=True).pack(anchor='w')
        for path in paths:
            button(self.recent_box, Path(path).stem, lambda path=path: self.open_path(path), kind='quiet').pack(anchor='w')

    def remember(self, path):
        self.project_path = str(Path(path).resolve())
        self.recents = [self.project_path, *[old for old in self.recents if old != self.project_path]][:10]
        try:
            write(DATA / 'recent.json', self.recents)
        except OSError:
            pass

    def continue_project(self):
        if self.has_project():
            self.show('wizard')
        elif self.recents and Path(self.recents[0]).is_file():
            self.open_path(self.recents[0])
        else:
            self.show('wizard')

    def has_project(self):
        vlsm, cisco, wizard = (self.views[key] for key in ('vlsm', 'cisco', 'wizard'))
        return bool(self.project_path or vlsm.editor.rows or cisco.catalog or wizard.step or
                    cisco.vlans.rows or cisco.links or cisco.trunks.rows or len(cisco.devices) > 1 or
                    self.views['ipv4'].values('ip')[0] or self.views['masks'].values('hosts')[0] or
                    self.views['dhcp'].values('ip')[0])

    def new_workspace(self, example=None):
        if self.has_project() and not messagebox.askyesno(
                'Crear proyecto', 'Esto reemplaza el proyecto abierto. ¿Continuar?', parent=self):
            return
        self.project_path = None
        self.views['ipv4'].restore({'ip': '', 'cidr': '/24', 'mask': '255.255.255.0', 'hosts': '',
                                    'reserved': self.reservations, 'mask_source': 'cidr'})
        self.views['masks'].restore({'hosts': '', 'reserved': self.reservations})
        self.views['dhcp'].restore({'ip': '', 'mask': '/24', 'custom': '', 'reserved': self.reservations})
        self.views['vlsm'].restore({'base': '', 'vlans': []})
        self.views['cisco'].restore(default_device())
        wizard = self.views['wizard']
        wizard.restore({})
        if example:
            wizard.prepare_example(example)
        self.show('wizard')

    def check_address_plan(self):
        try:
            plan = self.views['wizard'].allocation() if self.views['wizard'].fixed else self.views['vlsm'].allocation()
        except ValueError:
            self.views['cisco'].plan_notice.configure(text='')
            return
        cisco = self.views['cisco']
        if not cisco.catalog:
            return
        known = {int(row[0]): row for row in cisco.catalog if row[3] and row[4]}
        if any(item.id not in known or network(known[item.id][3], known[item.id][4]) != subnet.net
               for item, subnet in plan):
            cisco.plan_notice.configure(text='El direccionamiento de los departamentos cambió. Envía los cálculos de nuevo antes de exportar.')
        else:
            cisco.plan_notice.configure(text='')

    def practice(self):
        self.show('vlsm')
        self.views['vlsm'].practice()

    def glossary(self):
        frame = ScrollArea(self.content, fg_color='transparent')
        for term, definition in GLOSSARY.items():
            tile = card(frame)
            tile.pack(fill='x', pady=4)
            label(tile, term, anchor='w', size=16, bold=True).pack(fill='x', padx=12, pady=(7, 2))
            definition_label = label(tile, definition, anchor='w', justify='left', muted=True)
            definition_label.pack(fill='x', padx=12, pady=(0, 8))
            tile.bind('<Configure>', lambda event, item=definition_label: item.configure(wraplength=max(150, event.width - 28)))
        return frame

    def send_to_cisco(self, source, open_generator=True):
        ipv4, masks, vlsm, dhcp, cisco = (self.views[key] for key in ('ipv4', 'masks', 'vlsm', 'dhcp', 'cisco'))
        try:
            host_subnet = ipv4.subnet() if source == 'ipv4' or ipv4.values('ip')[0] else None
            plan = vlsm.allocation() if source == 'vlsm' or vlsm.editor.rows else []
            dhcp_data = None
            if source == 'dhcp' or dhcp.values('ip')[0]:
                dhcp_data = (dhcp.pool_result().subnet, dhcp.values('custom')[0])
            if source == 'masks':
                size = masks.subnet()
                candidates = [subnet for _, subnet in plan]
                if host_subnet:
                    candidates.append(host_subnet)
                match = any((s.hosts, s.reserved, s.net.prefixlen) ==
                            (size.hosts, size.reserved, size.net.prefixlen) for s in candidates)
                if not match:
                    ip = simpledialog.askstring('Red para la máscara',
                                                f'Indica una IPv4 para el prefijo /{size.net.prefixlen}.',
                                                parent=self)
                    if ip is None:
                        return
                    subnet = replace(size, net=network(ip, size.net.prefixlen))
                    plan.append((None, subnet))
            rows = combine(host_subnet, plan, dhcp_data, cisco.catalog)
            generate('3560', 'Plan', rows, [], False, True)
            new_by_net = {network(row[3], row[4]): row for row in rows if row[3] and row[4]}
            overwrites = any(new_by_net.get(network(row[3], row[4]), row) != row
                             for row in cisco.catalog if row[3] and row[4])
            if overwrites and not messagebox.askyesno(
                    'Actualizar proyecto', 'El catálogo ya contiene una de estas subredes. ¿Actualizar sus datos?',
                    parent=self):
                return
            cisco.import_rows(rows)
        except ValueError as error:
            messagebox.showerror('Enviar al generador Cisco', str(error), parent=self)
            return
        if open_generator:
            self.show('cisco')
        else:
            messagebox.showinfo('Proyecto', f'{len(rows)} VLAN en el catálogo del proyecto.', parent=self)

    def record(self, view, result):
        key = next(key for key, item in self.views.items() if item is view)
        item = {'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'view': self.names[key],
                'headers': result.headers, 'rows': [[str(value) for value in row] for row in result.rows],
                'explanation': result.explanation, 'plain': result.plain}
        records = [item, *self.history]
        try:
            write(DATA / 'history.json', records)
        except OSError as error:
            messagebox.showerror('Historial', str(error), parent=self)
            return
        self.history = records
        self.views['history'].reload()
        view.status.set(view.status.get().split(' · Guardado en historial')[0] + ' · Guardado en historial')

    def apply_mode(self, mode):
        self.mode = mode
        ctk.set_appearance_mode('Dark' if mode == 'Oscuro' else 'Light')
        table_theme(mode == 'Oscuro')
        for key in ('ipv4', 'vlsm', 'dhcp'):
            self.views[key].schedule()

    def save_preferences(self, reserved):
        try:
            reserved = str(integer(reserved, 'Reservas'))
            write(DATA / 'settings.json', {'mode': self.mode, 'reserved': reserved})
        except (ValueError, OSError) as error:
            messagebox.showerror('Preferencias', str(error), parent=self)
            return
        old, self.reservations = self.reservations, reserved
        for key in ('ipv4', 'masks', 'dhcp'):
            view = self.views[key]
            if view.vars['reserved'].get() == old and view.result is None:
                view.vars['reserved'].set(reserved)
        messagebox.showinfo('Preferencias', 'Preferencias guardadas.', parent=self)

    def project_views(self):
        return {key: self.views[key] for key in ('ipv4', 'masks', 'vlsm', 'dhcp', 'cisco')}

    def save_project(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension='.json', filetypes=[('Proyecto', '*.json')],
                                            initialfile=Path(self.project_path).name if self.project_path else '')
        if path:
            try:
                write(path, {'version': 2, 'page': self.current,
                             'cisco_project': self.views['cisco'].project_state(),
                             'wizard': self.views['wizard'].state(),
                             'views': {key: view.state() for key, view in self.project_views().items() if key != 'cisco'}})
                self.remember(path)
            except (ValueError, OSError) as error:
                messagebox.showerror('Proyecto', str(error), parent=self)

    def open_project(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[('Proyecto', '*.json')])
        if path:
            self.open_path(path)

    def open_path(self, path):
        try:
            self.load_project(read(path))
            self.remember(path)
        except (ValueError, OSError) as error:
            messagebox.showerror('Proyecto', str(error), parent=self)

    def load_project(self, data):
        if not isinstance(data, dict) or data.get('version') not in (1, 2) or not isinstance(data.get('views'), dict):
            raise ValueError('El archivo no es un proyecto compatible.')
        views = self.project_views()
        states = data['views']
        expected = views.keys() if data['version'] == 1 else views.keys() - {'cisco'}
        if states.keys() != expected:
            raise ValueError('Faltan secciones del proyecto.')
        rows = {'vlsm': {'vlans': 5}, 'cisco': {'vlans': 8, 'trunks': 2}}
        for key in states:
            view = views[key]
            state = states[key]
            if not isinstance(state, dict) or any(not isinstance(state.get(field), str) for field in view.vars
                                                 if key != 'cisco' or field in ('model', 'hostname', 'routing', 'portfast')):
                raise ValueError(f'Hay datos incompletos en {self.names[key]}.')
            for field, width in rows.get(key, {}).items():
                values = state.get(field)
                if not isinstance(values, list) or any(
                        not isinstance(row, (list, tuple)) or len(row) != width
                        or any(not isinstance(value, str) for value in row) for row in values):
                    raise ValueError(f'Tabla inválida en {self.names[key]}.')
        if states['ipv4'].get('mask_source') not in ('cidr', 'mask'):
            raise ValueError('El proyecto contiene una opción de máscara desconocida.')
        if data['version'] == 1:
            legacy = states['cisco']
            role = 'Multicapa' if legacy['model'] == '3560' else 'Acceso'
            project = {'devices': [default_device(**{**legacy, 'role': role})],
                       'catalog': [], 'links': [], 'template': [], 'active': 0}
        else:
            project = data.get('cisco_project')
        validate_project_state(project)
        for key, view in views.items():
            if key == 'cisco':
                view.restore_project(project)
            else:
                view.restore(states[key])
        self.views['wizard'].restore(data.get('wizard', {}) if isinstance(data.get('wizard', {}), dict) else {})
        page = data.get('page')
        self.show(page if isinstance(page, str) and page in self.views else 'home')
