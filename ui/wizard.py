import customtkinter as ctk
from tkinter import messagebox

from core.cisco_generator import HOSTNAME, generate, identifier
from core.cisco_plan import combine
from core.cisco_project import ROLES, apply_template, project_outputs
from core.subnetting import calculate, span
from core.validators import address, integer, network
from core.vlsm import allocate, vlan
from .cisco_view import TEMPLATE, default_device
from .cisco_widgets import IOSCode, PortPanel, device_cards
from .components import ScrollArea, Table, button, field, help_button
from .department_editor import DepartmentEditor
from .theme import ACCENT, card, label
from .vlsm_view import PRACTICE


GOALS = (
    ('VLAN', 'Separa los departamentos en redes independientes.'),
    ('DHCP centralizado', 'Un switch entrega las direcciones IP automáticamente.'),
    ('Comunicación entre VLAN', 'Un switch multicapa permite que las redes se comuniquen.'),
    ('Cálculos individuales', 'Abre una calculadora sin crear una topología.'),
    ('Proyecto personalizado', 'Elige tus propios equipos, direcciones y enlaces.'),
)

STEPS = (
    ('¿Qué quieres hacer?', 'Elige el objetivo que mejor describe tu red.'),
    ('¿Qué dispositivos tienes?', 'Agrega los switches que vas a conectar. Un 3560 puede actuar como puerta de enlace.'),
    ('¿Cuántos departamentos tienes?', 'Agrega una VLAN por departamento y escribe el número de equipos.'),
    ('Diseñar el direccionamiento IP', 'Comprueba dónde empieza y termina cada subred.'),
    ('Configurar los puertos', 'Selecciona un switch y vincula sus puertos de acceso con una VLAN.'),
    ('Conectar los dispositivos', 'Indica qué puertos GigabitEthernet unen los switches.'),
    ('Generar configuración', 'Copia o exporta la configuración correspondiente a cada switch.'),
    ('Verificar la red', 'Comprueba en Packet Tracer que los enlaces y las direcciones funcionen como esperas.'),
)


class Wizard(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color='transparent')
        self.app = app
        self.step = 0
        self.goal = ctk.StringVar(value='DHCP centralizado')
        self.disabled = set()
        self.fixed = {}
        self.example = ''
        self.has_design = False
        self.progress_label = label(self, '', size=12, muted=True, anchor='w')
        self.progress_label.pack(fill='x')
        self.progress = ctk.CTkProgressBar(self, height=6, progress_color=ACCENT)
        self.progress.pack(fill='x', pady=(4, 8))
        self.title_label = label(self, '', size=23, bold=True, anchor='w')
        self.title_label.pack(fill='x')
        self.description = label(self, '', muted=True, anchor='w', justify='left', wraplength=650)
        self.description.pack(fill='x', pady=(0, 8))
        self.footer = ctk.CTkFrame(self, fg_color='transparent')
        self.footer.pack(fill='x', side='bottom', pady=(8, 0))
        self.back = button(self.footer, 'Anterior', self.previous)
        self.back.pack(side='left')
        self.next = button(self.footer, 'Continuar', self.advance, kind='primary')
        self.next.pack(side='right')
        self.error_label = label(self.footer, '', muted=True, wraplength=440)
        self.error_label.pack(side='left', fill='x', expand=True)
        self.body = ScrollArea(self, fg_color='transparent')
        self.body.pack(fill='both', expand=True)

    @property
    def cisco(self):
        return self.app.views['cisco']

    @property
    def vlsm(self):
        return self.app.views['vlsm']

    def state(self):
        return {'step': self.step, 'goal': self.goal.get(), 'disabled': sorted(self.disabled),
                'fixed': self.fixed, 'example': self.example, 'has_design': self.has_design,
                'device_draft': getattr(self, 'device_draft', {}), 'draft_index': getattr(self, 'draft_index', None)}

    def restore(self, value):
        self.step = value.get('step', 0)
        if type(self.step) is not int or not 0 <= self.step < len(STEPS):
            self.step = 0
        self.goal.set(value.get('goal', 'DHCP centralizado'))
        self.disabled = set(value.get('disabled', []))
        self.fixed = dict(value.get('fixed', {}))
        self.example = value.get('example', '')
        self.has_design = value.get('has_design', False)
        self.draft_index = value.get('draft_index')
        self.device_draft = value.get('device_draft', {})

    def prepare_example(self, number):
        self.restore({'example': number, 'goal': 'DHCP centralizado' if number == '02' else 'Comunicación entre VLAN'})
        if number == '02':
            rows = [(*row[:4], f'DHCP-{row[0]}') for row in PRACTICE]
            self.vlsm.vars['base'].set('192.168.0.0/23')
        else:
            rows = [(str(vid), name, '6', '5', f'DHCP-{vid}') for vid, name in
                    [(10, 'Administración'), (20, 'Ventas'), (30, 'Soporte'), (40, 'Servidores')]]
            self.fixed = {row[0]: f'192.168.{row[0]}.0/24' for row in rows}
            self.disabled = {'40'}
        self.vlsm.editor.replace(rows)
        devices = [default_device(model='3560', role='Multicapa', hostname='Switch-Host',
                                  dns='192.168.40.2' if number == '03' else ''),
                   default_device(hostname='Switch-01')]
        links = [('Switch-Host', '1', 'Switch-01', '1', '10,20,30,40')]
        if number == '02':
            devices.append(default_device(hostname='Switch-02'))
            links.append(('Switch-Host', '2', 'Switch-02', '1', '10,20,30,40'))
        self.cisco.restore_project({'devices': devices, 'catalog': [], 'links': links,
                                   'template': TEMPLATE, 'active': 0})

    def render(self):
        for child in self.body.winfo_children():
            child.destroy()
        self.body._parent_canvas.yview_moveto(0)
        self.animate_progress((self.step+1) / len(STEPS))
        prefix = f'Práctica {self.example}  ·  ' if self.example else ''
        self.progress_label.configure(text=f'{prefix}Paso {self.step+1} de {len(STEPS)}')
        self.title_label.configure(text=STEPS[self.step][0])
        self.description.configure(text=STEPS[self.step][1])
        self.back.configure(state='normal' if self.step else 'disabled')
        self.next.configure(text='Finalizar' if self.step == 7 else 'Continuar')
        self.error_label.configure(text='')
        try:
            (self.goals, self.devices, self.departments, self.addressing,
             self.ports, self.links, self.commands, self.verify)[self.step]()
        except ValueError as error:
            self.error_label.configure(text=str(error))

    def animate_progress(self, target):
        if getattr(self, 'progress_job', None):
            self.after_cancel(self.progress_job)
        start = self.progress.get()
        def tick(index):
            self.progress.set(start + (target-start) * index/5)
            self.progress_job = self.after(18, tick, index+1) if index < 5 else None
        tick(1)

    def previous(self):
        if self.step and self.commit_department():
            self.step -= 1
            self.render()

    def commit_department(self):
        return self.step != 2 or not self.department_editor.panel.winfo_manager() or self.department_editor.accept()

    def advance(self):
        if not self.commit_department():
            return
        try:
            if self.step == 0 and self.goal.get() == 'Cálculos individuales':
                self.app.show('ipv4')
                return
            if self.step == 1:
                self.cisco.capture()
                if self.goal.get() in ('DHCP centralizado', 'Comunicación entre VLAN') and not self.hosts():
                    raise ValueError('Agrega un Cisco 3560 con función Multicapa o Principal.')
            if self.step == 2 and not self.vlsm.editor.rows:
                raise ValueError('Agrega al menos un departamento.')
            if self.step == 3 and not self.publish():
                return
            if self.step in (4, 5, 6):
                self.cisco.capture()
                project_outputs(self.cisco.devices, self.cisco.catalog, self.cisco.links)
        except ValueError as error:
            self.error_label.configure(text=str(error))
            return
        if self.step == 7:
            self.app.show('cisco')
            return
        self.step += 1
        self.render()

    def goals(self):
        for title, desc in GOALS:
            tile = card(self.body)
            tile.pack(fill='x', pady=4)
            ctk.CTkRadioButton(tile, text=title, value=title, variable=self.goal,
                               fg_color=ACCENT, font=('Segoe UI', 14, 'bold')).pack(anchor='w', padx=12, pady=(9, 0))
            label(tile, desc, muted=True).pack(anchor='w', padx=12, pady=(0, 8))

    def hosts(self):
        return [d for d in self.cisco.devices if d['model'] == '3560' and d['role'] != 'Acceso']

    def devices(self):
        cisco = self.cisco
        grid = ctk.CTkFrame(self.body, fg_color='transparent')
        grid.pack(fill='x')
        def choose(index):
            cisco.load_device(index)
            self.render()
        device_cards(grid, cisco.devices, cisco.active, choose, cisco.catalog, cisco.links)
        current = cisco.devices[cisco.active]
        draft = getattr(self, 'device_draft', {}) if getattr(self, 'draft_index', None) == cisco.active else {}
        form = card(self.body)
        form.pack(fill='x', pady=6)
        label(form, 'Agregar o editar un dispositivo', size=16, bold=True).pack(anchor='w', padx=12)
        model = ctk.StringVar(value=draft.get('model', current['model']))
        role = ctk.StringVar(value=draft.get('role', current['role']))
        row = ctk.CTkFrame(form, fg_color='transparent')
        row.pack(fill='x', padx=12)
        ctk.CTkOptionMenu(row, variable=model, values=['2960', '3560']).pack(side='left', padx=(0, 5))
        ctk.CTkOptionMenu(row, variable=role, values=list(ROLES)).pack(side='left')
        name = ctk.StringVar(value=draft.get('hostname', current['hostname']))
        count = ctk.StringVar(value=draft.get('count', '1'))
        def track(*_):
            self.draft_index = cisco.active
            self.device_draft = {'model': model.get(), 'role': role.get(), 'hostname': name.get(), 'count': count.get()}
        for variable in (model, role, name, count):
            variable.trace_add('write', track)
        field(form, 'Hostname del switch', name)
        field(form, 'Cantidad al agregar', count)
        actions = ctk.CTkFrame(form, fg_color='transparent')
        actions.pack(fill='x', padx=12, pady=8)

        def save(add):
            try:
                base = identifier(name.get().strip(), 'Hostname', HOSTNAME)
                total = integer(count.get(), 'Cantidad', 1, 1000) if add else 1
                names = [f'{base}-{i}' for i in range(1, total+1)] if total > 1 else [base]
                for hostname in names:
                    identifier(hostname, 'Hostname', HOSTNAME)
                if any(d['hostname'].casefold() in {n.casefold() for n in names}
                       for index, d in enumerate(cisco.devices) if add or index != cisco.active):
                    raise ValueError('Ese hostname ya existe. Escribe un nombre distinto.')
                if add:
                    cisco.devices.extend(default_device(model=model.get(), hostname=n, role=role.get()) for n in names)
                    cisco.load_device(len(cisco.devices)-total)
                else:
                    for key, value in [('hostname', base), ('model', model.get()), ('role', role.get())]:
                        cisco.vars[key].set(value)
                    cisco.capture()
                self.device_draft = {}
                self.render()
            except ValueError as error:
                self.error_label.configure(text=str(error))
        button(actions, 'Agregar', lambda: save(True), kind='primary').pack(side='left', padx=(0, 5))
        button(actions, 'Guardar cambios', lambda: save(False)).pack(side='left', padx=(0, 5))
        button(actions, 'Eliminar', lambda: (cisco.remove_device(), self.render()), kind='danger').pack(side='left')

    def departments(self):
        titles = ('VLAN ID', 'Departamento', 'Equipos', 'Reservas', 'Pool DHCP')
        editor = DepartmentEditor(self.body, titles, lambda: None,
                                  lambda: ('', '', '', self.app.reservations, ''), self.vlsm.validate)
        self.department_editor = editor
        editor.replace(self.vlsm.editor.rows)

        def update():
            self.vlsm.editor.replace(editor.rows)
            dhcp_options()
        editor.change = update
        editor.pack(fill='x')
        flags = card(self.body)
        flags.pack(fill='x', pady=8)

        def dhcp_options():
            for child in flags.winfo_children():
                child.destroy()
            label(flags, 'Departamentos que recibirán IP por DHCP', bold=True).pack(anchor='w', padx=12)
            for vid, name, *_ in editor.rows:
                enabled = ctk.BooleanVar(value=vid not in self.disabled)
                def toggle(vid=vid, enabled=enabled):
                    if enabled.get():
                        self.disabled.discard(vid)
                    else:
                        self.disabled.add(vid)
                ctk.CTkCheckBox(flags, text=f'VLAN {vid} · {name}', variable=enabled,
                                command=toggle).pack(anchor='w', padx=12, pady=4)
        dhcp_options()

    def allocation(self):
        vlans = [vlan(row) for row in self.vlsm.editor.rows]
        if not vlans:
            raise ValueError('Agrega un departamento para calcular el plan.')
        if not self.fixed:
            return allocate(self.vlsm.values('base')[0], vlans)
        plan = []
        for item in vlans:
            if str(item.id) not in self.fixed:
                raise ValueError(f'Indica una subred para la VLAN {item.id}.')
            subnet = calculate(network(self.fixed[str(item.id)], aligned=True), item.hosts, item.reserved)
            if not subnet.fits:
                raise ValueError(f'La subred de VLAN {item.id} no tiene capacidad suficiente.')
            if any(subnet.net.overlaps(old.net) for _, old in plan):
                raise ValueError(f'La VLAN {item.id} se solapa con otra subred.')
            plan.append((item, subnet))
        return plan

    def addressing(self):
        form = card(self.body)
        form.pack(fill='x', pady=(0, 8))
        if self.fixed:
            for vid, name, *_ in self.vlsm.editor.rows:
                value = ctk.StringVar(value=self.fixed.get(vid, ''))
                value.trace_add('write', lambda *_, vid=vid, value=value: self.fixed.__setitem__(vid, value.get()))
                field(form, f'Red de VLAN {vid} · {name}', value, '192.168.10.0/24', 'CIDR')
        else:
            base = ctk.StringVar(value=self.vlsm.vars['base'].get())
            base.trace_add('write', lambda *_: self.vlsm.vars['base'].set(base.get()))
            field(form, 'Red base que quieres dividir', base, '192.168.0.0/23', 'CIDR')
        if self.hosts():
            host = self.hosts()[0]
            dns = ctk.StringVar(value=host['dns'])
            def save_dns(*_):
                value = dns.get().strip()
                host['dns'] = value
                if self.cisco.devices[self.cisco.active]['hostname'] == host['hostname']:
                    self.cisco.vars['dns'].set(value)
            dns.trace_add('write', save_dns)
            field(form, 'Servidor DNS anunciado por DHCP (opcional)', dns, '192.168.40.2', 'DHCP')
        preview = ctk.CTkFrame(self.body, fg_color='transparent')
        preview.pack(fill='x')

        def refresh():
            for child in preview.winfo_children():
                child.destroy()
            try:
                plan = self.allocation()
            except ValueError as error:
                label(preview, str(error), muted=True, wraplength=550).pack(anchor='w')
                return
            table = Table(preview, ('VLAN', 'Red / CIDR', 'Máscara', 'Gateway', 'Broadcast',
                                    'IP utilizables', 'Reservadas', 'Rango DHCP'), height=8, wide=True)
            table.pack(fill='x')
            procedure = []
            rows = []
            for item, subnet in plan:
                rows.append((item.id, subnet.net, subnet.net.netmask, subnet.first, subnet.net.broadcast_address,
                             subnet.usable, span((subnet.first, subnet.first+subnet.held-1)),
                             'Desactivado' if str(item.id) in self.disabled else span(subnet.available)))
                procedure.append(f'VLAN {item.id}. 2^{subnet.bits} − 2 = {subnet.usable} utilizables. '
                                 f'Resta {subnet.held} reservas para obtener {subnet.capacity} IP disponibles.')
            table.fill(rows)
            details = label(preview, '\n'.join(procedure), muted=True, wraplength=600, justify='left', anchor='w')
            def toggle():
                if details.winfo_manager():
                    details.pack_forget()
                else:
                    details.pack(fill='x', pady=5)
            button(preview, 'Ver procedimiento', toggle).pack(anchor='w', pady=5)
        button(form, 'Calcular subredes', refresh, kind='primary').pack(anchor='w', padx=12, pady=8)
        refresh()

    def publish(self):
        cisco = self.cisco
        plan = self.allocation()
        cisco.capture()
        # Confirm replacements in existing address plans before changing any settings.
        old_by_id = {row[0]: row for row in cisco.catalog}
        if any(str(item.id) in old_by_id and old_by_id[str(item.id)][3]
               and network(old_by_id[str(item.id)][3], old_by_id[str(item.id)][4]) != subnet.net
               for item, subnet in plan):
            if not messagebox.askyesno('Actualizar direccionamiento', '¿Reemplazar las subredes que cambiaron en el catálogo?', parent=self):
                return False
        peers = {str(item.id): subnet.net for item, subnet in plan}
        retained = [row for row in cisco.catalog if row[0] not in peers or
                    (row[3] and network(row[3], row[4]) == peers[row[0]])]
        rows = combine(None, plan, None, retained)
        if self.goal.get() == 'VLAN':
            disabled = set(peers)
        else:
            disabled = self.disabled
        rows = [(*row[:5], '', '', '') if row[0] in disabled else row for row in rows]
        generate('3560', 'Plan', rows, [], False, False)
        hosts = self.hosts()
        gateway_owner = hosts[0] if hosts else None
        if gateway_owner and gateway_owner['dns'] and self.goal.get() != 'VLAN':
            address(gateway_owner['dns'])
        for device in cisco.devices:
            if device['model'] == '3560' and device['role'] != 'Acceso':
                if device is not gateway_owner and not device['catalog_vlans']:
                    device['svi'] = '0'
                elif device is gateway_owner:
                    device['svi'] = '1'
                device['routing'] = '1' if device is gateway_owner and self.goal.get() == 'Comunicación entre VLAN' else '0'
                device['dhcp'] = '1' if device is gateway_owner and self.goal.get() != 'VLAN' else '0'
        cisco.load_device(cisco.active)
        cisco.import_rows(rows, upgrade=False)
        self.has_design = True
        return True

    def ports(self):
        menu = ctk.CTkOptionMenu(self.body, values=[d['hostname'] for d in self.cisco.devices],
                                command=lambda value: choose(value))
        menu.set(self.cisco.devices[self.cisco.active]['hostname'])
        menu.pack(anchor='w', pady=5)
        panel = PortPanel(self.body, self.cisco)
        panel.pack(fill='x', pady=10)
        panel.refresh()

        def choose(name):
            for index, device in enumerate(self.cisco.devices):
                if device['hostname'] == name:
                    self.cisco.load_device(index)
                    panel.refresh()
                    break

        def template():
            self.cisco.open_template()

        button(self.body, 'Plantilla de puertos', template).pack(anchor='w')
        if self.example:
            def apply_example():
                try:
                    self.cisco.devices = [apply_template(d, self.cisco.catalog, TEMPLATE) if d['role'] == 'Acceso' else d
                                          for d in self.cisco.devices]
                    self.cisco.load_device(self.cisco.active)
                    panel.refresh()
                except ValueError as error:
                    self.error_label.configure(text=str(error))
            button(self.body, 'Aplicar distribución del ejemplo', apply_example, kind='primary').pack(anchor='w', pady=5)
        button(self.body, 'Actualizar mapa de puertos', panel.refresh).pack(anchor='w', pady=4)

    def links(self):
        table = Table(self.body, ('Origen', 'Puerto', 'Destino', 'Puerto', 'VLAN'), wide=True, height=8)
        table.pack(fill='x', pady=5)
        def refresh():
            _, links = self.cisco.wiring_rows()
            table.fill(links)
        refresh()
        buttons = ctk.CTkFrame(self.body, fg_color='transparent')
        buttons.pack(fill='x')
        button(buttons, 'Editar enlaces troncales', self.cisco.open_links, kind='primary').pack(side='left', padx=(0, 5))
        button(buttons, 'Actualizar lista', refresh).pack(side='left')
        help_button(buttons, 'Trunk').pack(side='left')

    def commands(self):
        self.cisco.capture()
        configs = project_outputs(self.cisco.devices, self.cisco.catalog, self.cisco.links)
        top = ctk.CTkFrame(self.body, fg_color='transparent')
        top.pack(fill='x', pady=4)
        choice = ctk.CTkOptionMenu(top, values=list(configs), command=lambda name: code.show(configs[name]))
        choice.pack(side='left', padx=(0, 5))
        button(top, 'Copiar', lambda: self.cisco.copy_cli(configs[choice.get()])).pack(side='left', padx=(0, 5))
        button(top, 'Exportar todos', self.cisco.generate_all, kind='primary').pack(side='left')
        code = IOSCode(self.body, height=240)
        code.pack(fill='x')
        code.show(configs[choice.get()])

    def verify(self):
        checks = [
            ('show vlan brief', 'Cada puerto FastEthernet aparece en la VLAN que le asignaste.'),
            ('show interfaces trunk', 'Los puertos GigabitEthernet aparecen como troncales con las VLAN permitidas.'),
            ('show ip interface brief', 'En el 3560, las interfaces VLAN activas muestran su IP y estado up/up.'),
            ('show ip dhcp binding', 'En el servidor DHCP aparecen las concesiones. En cada PC elige DHCP y ejecuta ipconfig.'),
            ('ping <IP de otra PC>', 'Prueba primero entre PC de la misma VLAN. Entre VLAN debe responder solamente si el enrutamiento está habilitado.'),
        ]
        if self.example == '03':
            checks.append(('HTTP y DNS · Packet Tracer',
                           'En VLAN 40 configura DNS con 192.168.40.2 y HTTP con 192.168.40.3, máscara /24 y gateway 192.168.40.1. '
                           'Activa DNS y crea un registro A www.empresa.test → 192.168.40.3. Activa HTTP en el otro servidor. '
                           'En una PC cliente DHCP confirma el DNS y abre http://www.empresa.test.'))
        for command, outcome in checks:
            tile = card(self.body)
            tile.pack(fill='x', pady=4)
            label(tile, command, bold=True).pack(anchor='w', padx=12, pady=(5, 0))
            label(tile, outcome, muted=True, wraplength=565, justify='left', anchor='w').pack(fill='x', padx=12, pady=(0, 5))
