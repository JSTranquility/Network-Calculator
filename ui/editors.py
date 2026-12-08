from tkinter import messagebox
import customtkinter as ctk
from .components import Table, button, field
from .theme import SURFACE, BORDER


class RowEditor(ctk.CTkFrame):
    def __init__(self, parent, title, headers, change, defaults, validate=None, choices=None, add_label='Agregar'):
        super().__init__(parent, fg_color=SURFACE, border_color=BORDER, border_width=1)
        self.rows = []
        self.change = change
        self.defaults = defaults
        self.validate = validate
        self.choices = choices or {}
        self.editor = None
        ctk.CTkLabel(self, text=title, font=('Segoe UI', 17, 'bold')).pack(anchor='w', padx=10, pady=(9, 4))
        controls = ctk.CTkFrame(self, fg_color='transparent')
        controls.pack(fill='x', padx=10, pady=7)
        for title, function in [(add_label, self.open), ('Editar', self.edit), ('Quitar', self.remove)]:
            button(controls, title, function, kind='danger' if title == 'Quitar' else 'secondary').pack(side='left', padx=(0, 6))
        self.table = Table(self, headers, wide=True, height=4)
        self.table.pack(fill='x', padx=10, pady=(0, 8))
        self.table.tree.bind('<Double-1>', lambda _: self.edit())

    def replace(self, rows):
        self.rows = [tuple(row) for row in rows]
        self.table.fill(self.rows)
        self.change()

    def selection(self):
        try:
            return self.table.selected()
        except ValueError as error:
            messagebox.showinfo('Filas', str(error), parent=self)
            return None

    def edit(self):
        index = self.selection()
        if index is not None:
            self.open(index)

    def remove(self):
        index = self.selection()
        if index is not None:
            self.replace(self.rows[:index] + self.rows[index+1:])

    def open(self, index=None):
        if self.editor is not None and self.editor.winfo_exists():
            self.editor.lift()
            return
        values = self.defaults() if index is None else self.rows[index]
        win = self.editor = ctk.CTkToplevel(self)
        win.title('Agregar fila' if index is None else 'Editar fila')
        win.geometry(f'{min(600, win.winfo_screenwidth()-60)}x{min(720, 120 + len(values)*65, win.winfo_screenheight()-100)}')
        win.transient(self.winfo_toplevel())
        area = ctk.CTkScrollableFrame(win)
        area.pack(fill='both', expand=True, padx=12, pady=12)
        variables = [ctk.StringVar(value=value) for value in values]
        for field_index, (label, var) in enumerate(zip(self.table.headers, variables)):
            if field_index in self.choices:
                ctk.CTkLabel(area, text=label, anchor='w').pack(fill='x', padx=10, pady=(6, 0))
                ctk.CTkOptionMenu(area, values=self.choices[field_index], variable=var).pack(fill='x', padx=10, pady=(2, 6))
            else:
                field(area, label, var)
        notice = ctk.CTkLabel(win, text='', text_color=('#a72138', '#ff8f9d'), wraplength=550)
        notice.pack()

        previous_grab = self.grab_current()

        def close():
            win.destroy()
            if previous_grab and previous_grab.winfo_exists():
                previous_grab.grab_set()

        win.protocol('WM_DELETE_WINDOW', close)

        def accept():
            row = tuple(var.get().strip() for var in variables)
            candidate = self.rows.copy()
            if index is None:
                candidate.append(row)
            else:
                candidate[index] = row
            try:
                if self.validate:
                    self.validate(candidate)
            except ValueError as error:
                notice.configure(text=str(error))
                return
            self.replace(candidate)
            close()

        button(win, 'Guardar fila', accept).pack(pady=(0, 12))
        win.grab_set()
        win.focus_set()
