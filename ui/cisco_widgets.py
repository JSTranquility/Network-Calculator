import customtkinter as ctk

from core.cisco_generator import intervals
from core.cisco_project import device_rows
from .components import button, help_button
from .theme import ACCENT, BORDER, card, label, vlan_color


class IOSCode(ctk.CTkFrame):
    def __init__(self, parent, height=280):
        super().__init__(parent, fg_color='transparent')
        self.numbers = ctk.CTkTextbox(self, height=height, width=48, font=('Consolas', 12),
                                      activate_scrollbars=False, text_color=('#616787', '#a5a9c6'))
        self.numbers.pack(side='left', fill='y', padx=(0, 2))
        self.code = ctk.CTkTextbox(self, height=height, font=('Consolas', 13), wrap='none')
        self.code.pack(side='left', fill='both', expand=True)
        self.code._textbox.configure(yscrollcommand=self.scroll)
        self.numbers._textbox.bind('<MouseWheel>', self.wheel)
        self.show('')

    def wheel(self, event):
        self.code._textbox.yview_scroll(int(-event.delta / 120), 'units')
        return 'break'

    def scroll(self, first, last):
        self.code._y_scrollbar.set(first, last)
        self.numbers._textbox.yview_moveto(first)

    def show(self, cli):
        self.code.configure(state='normal')
        self.numbers.configure(state='normal')
        self.code.delete('1.0', 'end')
        self.numbers.delete('1.0', 'end')
        dark = ctk.get_appearance_mode() == 'Dark'
        self.code._textbox.tag_configure('command', foreground='#b0a7ff' if dark else '#4935a5')
        self.code._textbox.tag_configure('interface', foreground='#72d9eb' if dark else '#176478')
        for i, line in enumerate(cli.splitlines(), 1):
            trimmed = line.lstrip()
            keyword, _, _ = trimmed.partition(' ')
            tag = 'interface' if keyword in ('interface', 'vlan', 'hostname') else 'command'
            if keyword:
                indent = len(line) - len(trimmed)
                self.code.insert('end', line[:indent])
                self.code._textbox.insert('end', keyword, tag)
                self.code.insert('end', trimmed[len(keyword):] + '\n')
            self.numbers.insert('end', f'{i:>3}\n')
        self.code.configure(state='disabled')
        self.numbers.configure(state='disabled')


def device_cards(parent, devices, selected, choose, catalog=(), links=()):
    for child in parent.winfo_children():
        child.destroy()
    for index, device in enumerate(devices):
        tile = card(parent)
        tile.grid(row=index // 2, column=index % 2, sticky='nsew', padx=(0, 6), pady=(0, 6))
        parent.grid_columnconfigure(index % 2, weight=1, uniform='device')
        invalid = False
        try:
            rows = device_rows(device, catalog)
            access = sum(len(intervals(row[2], 'Puerto', 24)[1]) for row in rows if row[2])
            vids = ', '.join(row[0] for row in rows)
        except ValueError:
            access, vids, invalid = 0, '', True
        trunk_count = sum(device['hostname'].casefold() in (a.casefold(), b.casefold()) for a, _, b, _, _ in links)
        trunk_count += len(device['trunks'])
        button(tile, f'▤  {device["hostname"]}', lambda index=index: choose(index),
               kind='primary' if index == selected else 'quiet', anchor='w').pack(fill='x', padx=6, pady=(6, 0))
        label(tile, f'Cisco {device["model"]} · {device["role"]}', muted=True).pack(anchor='w', padx=10)
        label(tile, f'{access} accesos · {trunk_count} troncales', size=11, muted=True).pack(anchor='w', padx=10)
        label(tile, ('Revisar configuración' if invalid else f'VLAN {vids[:34]}' if vids else 'Sin VLAN asignadas'),
              size=11, muted=True).pack(anchor='w', padx=10, pady=(0, 6))


class PortPanel(ctk.CTkFrame):
    def __init__(self, parent, cisco):
        super().__init__(parent, fg_color='transparent')
        self.cisco = cisco
        self.selected = set()
        self.controls = ctk.CTkFrame(self, fg_color='transparent')
        self.controls.pack(fill='x')
        label(self.controls, 'Asignar puertos a una VLAN', bold=True, size=16).pack(side='left')
        help_button(self.controls, 'VLAN').pack(side='left')
        self.map = ctk.CTkFrame(self, fg_color='transparent')
        self.map.pack(fill='x', pady=5)
        actions = ctk.CTkFrame(self, fg_color='transparent')
        actions.pack(fill='x')
        self.vlan = ctk.CTkOptionMenu(actions, values=['Sin VLAN'], width=145)
        self.vlan.pack(side='left', padx=(0, 5))
        button(actions, 'Asignar selección', self.apply, kind='primary').pack(side='left', padx=(0, 5))
        button(actions, 'Liberar puertos', lambda: self.apply(clear=True)).pack(side='left')
        range_actions = ctk.CTkFrame(self, fg_color='transparent')
        range_actions.pack(fill='x', pady=4)
        self.range = ctk.CTkEntry(range_actions, placeholder_text='Rango p. ej. 1-6,9', width=155)
        self.range.pack(side='left', padx=(0, 5))
        button(range_actions, 'Seleccionar rango', self.select_range).pack(side='left')
        self.trunk_map = ctk.CTkFrame(self, fg_color='transparent')
        self.trunk_map.pack(fill='x', pady=3)
        self.hint = label(self, '', muted=True, anchor='w')
        self.hint.pack(fill='x')
        self.device_name = None

    def select_range(self):
        try:
            _, ports = intervals(self.range.get(), 'Puerto FastEthernet', 24)
        except ValueError as error:
            self.cisco.error(error)
            return
        self.selected = ports
        self.refresh()

    def refresh(self):
        device = self.cisco.devices[self.cisco.active]
        name = device['hostname']
        if self.device_name != name:
            self.selected.clear()
            self.device_name = name
        assigned = {}
        try:
            rows = device_rows(device, self.cisco.catalog)
            for row in rows:
                if row[2]:
                    _, ports = intervals(row[2], 'Puerto FastEthernet', 24)
                    assigned.update(dict.fromkeys(ports, row[0]))
        except ValueError as error:
            self.hint.configure(text=str(error))
            return
        self.rows = rows
        values = [f'{row[0]} · {row[1]}' for row in rows] or ['Sin VLAN']
        previous = self.vlan.get()
        self.vlan.configure(values=values)
        self.vlan.set(previous if previous in values else values[0])
        for child in self.map.winfo_children():
            child.destroy()
        for number in range(1, 25):
            vid = assigned.get(number)
            widget = button(self.map, str(number), lambda number=number: self.toggle(number),
                            width=34, height=28)
            if vid:
                widget.configure(fg_color=vlan_color(vid), text_color='white')
            if number in self.selected:
                widget.configure(border_width=2, border_color=('#181831', '#ffffff'))
            widget.grid(row=(number-1)//8, column=(number-1)%8, padx=2, pady=2, sticky='ew')
            self.map.grid_columnconfigure((number-1)%8, weight=1)
        local_trunks = set()
        for ports, _ in device['trunks']:
            try:
                local_trunks.update(intervals(ports, 'Puerto GigabitEthernet', 2)[1])
            except ValueError:
                continue
        for a, p, b, q, _ in self.cisco.links:
            if a == name:
                local_trunks.add(int(p))
            if b == name:
                local_trunks.add(int(q))
        for child in self.trunk_map.winfo_children():
            child.destroy()
        for number in (1, 2):
            trunk = button(self.trunk_map, f'Gi0/{number} · ' + ('Troncal' if number in local_trunks else 'Libre'),
                           self.cisco.open_links, kind='quiet')
            if number in local_trunks:
                trunk.configure(fg_color=('#423187', '#463882'), text_color='white')
            trunk.pack(side='left', padx=(0, 4))
        self.hint.configure(text=f'FastEthernet 0/1 a 0/24 · {len(self.selected)} seleccionados • '
                            f'Troncales: {", ".join(f"Gi0/{port}" for port in sorted(local_trunks)) or "ninguno"}')

    def toggle(self, number):
        self.selected.symmetric_difference_update({number})
        self.refresh()

    def apply(self, clear=False):
        if not self.selected or not self.cisco.try_capture():
            return
        target = self.vlan.get().partition(' · ')[0] if not clear else None
        if not clear and target == 'Sin VLAN':
            self.cisco.error('Agrega una VLAN al proyecto antes de asignar puertos.')
            return
        try:
            current = device_rows(self.cisco.devices[self.cisco.active], self.cisco.catalog)
            original = {str(int(row[0])): row for row in self.cisco.vlans.rows}
        except ValueError as error:
            self.cisco.error(error)
            return
        rows = []
        for row in current:
            vid = str(int(row[0]))
            raw = original.get(vid, (row[0], '', '', '', '', '', '', ''))
            _, ports = intervals(row[2], 'Puerto FastEthernet', 24) if row[2] else ([], set())
            ports -= self.selected
            if vid == target:
                ports |= self.selected
            if ports or vid in original:
                rows.append((*raw[:2], ','.join(map(str, sorted(ports))), *raw[3:]))
        self.cisco.vlans.replace(rows)
        self.cisco.capture()
        self.selected.clear()
        self.refresh()
