import customtkinter as ctk

from core.subnetting import smallest
from .components import button, help_button
from .editors import RowEditor
from .theme import label, BORDER


class DepartmentEditor(RowEditor):
    def __init__(self, parent, headers, change, defaults, validate):
        super().__init__(parent, 'Departamentos', headers, change, defaults, validate,
                         add_label='Agregar departamento')
        self.panel = ctk.CTkFrame(self, fg_color='transparent')
        self.row_index = None
        self.inputs = []
        self.auto_pool = False

    def replace(self, rows):
        if hasattr(self, 'panel'):
            self.panel.pack_forget()
        super().replace(rows)

    def open(self, index=None):
        self.row_index = index
        values = self.defaults() if index is None else self.rows[index]
        for child in self.panel.winfo_children():
            child.destroy()
        self.inputs = [ctk.StringVar(value=value) for value in values]
        self.auto_pool = not values[4] or values[4] == f'DHCP-{values[0]}'
        fields = ctk.CTkFrame(self.panel, fg_color='transparent')
        fields.pack(fill='x', padx=10)
        for col, (title, var) in enumerate(zip(self.table.headers, self.inputs)):
            fields.grid_columnconfigure(col, weight=2 if col in (1, 4) else 1)
            label(fields, title, size=11, anchor='w').grid(row=0, column=col, sticky='ew', padx=3)
            entry = ctk.CTkEntry(fields, textvariable=var, width=58, border_color=BORDER)
            entry.grid(row=1, column=col, sticky='ew', padx=3)
            if col == 0:
                entry.focus_set()
            entry.bind('<Return>', lambda _: self.accept())
        actions = ctk.CTkFrame(self.panel, fg_color='transparent')
        actions.pack(fill='x', padx=10, pady=6)
        button(actions, 'Guardar fila', self.accept, kind='primary').pack(side='left', padx=3)
        button(actions, 'Cancelar', self.panel.pack_forget).pack(side='left')
        help_button(actions, 'VLAN').pack(side='left')
        self.note = label(self.panel, '', muted=True, anchor='w', justify='left', wraplength=480)
        self.note.pack(fill='x', padx=12)
        for var in self.inputs[:4]:
            var.trace_add('write', self.preview)
        self.inputs[4].trace_add('write', self.read_pool)
        self.panel.pack(fill='x', before=self.table, pady=(0, 6))
        self.preview()

    def read_pool(self, *_):
        value = self.inputs[4].get()
        self.auto_pool = not value or value == f'DHCP-{self.inputs[0].get()}'

    def preview(self, *_):
        vid, _, hosts, reserved, _ = [item.get().strip() for item in self.inputs]
        if vid and self.auto_pool:
            self.inputs[4].set(f'DHCP-{vid}')
        try:
            size = smallest(hosts, reserved)
        except ValueError:
            self.note.configure(text='Escribe cuántos equipos y reservas necesita el departamento.')
            return
        self.note.configure(text=f'Máscara mínima /{size.net.prefixlen} · {size.capacity} IP para DHCP')

    def accept(self):
        row = tuple(item.get().strip() for item in self.inputs)
        candidate = self.rows.copy()
        if self.row_index is None:
            candidate.append(row)
        else:
            candidate[self.row_index] = row
        try:
            self.validate(candidate)
        except ValueError as error:
            self.note.configure(text=str(error))
            return False
        self.replace(candidate)
        return True
