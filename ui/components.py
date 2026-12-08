from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import customtkinter as ctk

from core.subnetting import binary
from utils.exporters import export, tabular
from .theme import ACCENT, BORDER, HOVER, MUTED, TEXT, label
from .education import GLOSSARY


COLORS = {'Red / broadcast': '#8793a3', 'Reservadas': '#df812b',
          'DHCP': '#17865f', 'Exclusiones': '#9b65da', 'Gateway': '#3679da', 'Capacidad insuficiente': '#c33f50'}


@dataclass
class Result:
    headers: tuple
    rows: list
    explanation: str = ''
    plain: str | None = None

    def text(self):
        return self.plain if self.plain is not None else tabular(self.headers, self.rows)


def button(parent, title, action, *, kind='secondary', **options):
    colors = {'primary': (ACCENT, HOVER, '#ffffff'),
              'secondary': (('#e8eaf7', '#292b40'), ('#dce0f7', '#383b56'), TEXT),
              'danger': (('#f9e8ef', '#402331'), ('#f4d1e1', '#583043'), ('#892344', '#ffc4d5')),
              'quiet': ('transparent', ('#e0e3f4', '#26283c'), MUTED)}
    fg, hover, text = colors[kind]
    widget = ctk.CTkButton(parent, text=title, command=action, fg_color=fg, hover_color=hover,
                           text_color=text, corner_radius=7,
                           **({'width': 72, 'height': 32, **options}))
    tk.Frame.configure(widget, takefocus=True)
    tk.Misc.bind(widget, '<FocusIn>', lambda _: widget.configure(border_width=2, border_color=ACCENT))
    tk.Misc.bind(widget, '<FocusOut>', lambda _: widget.configure(border_width=0))
    tk.Misc.bind(widget, '<Return>', lambda _: widget.invoke())
    tk.Misc.bind(widget, '<space>', lambda _: widget.invoke())
    return widget


HELP = {'PortFast': 'Un puerto de acceso puede pasar antes a reenviar tráfico. Se usa con equipos finales.',
        'Enrutamiento entre VLAN': 'Permite que un switch multicapa reenvíe paquetes entre VLAN.',
        'Trunk': 'Enlace entre switches que transporta varias VLAN.',
        'SVI': 'Interfaz virtual del switch. Su IP puede ser la puerta de enlace de una VLAN.'}


def help_button(parent, term):
    return button(parent, '?', lambda: dialog(parent, term, GLOSSARY.get(term, HELP.get(term, term))),
                  kind='quiet', width=24, height=24)


def field(parent, title, variable, placeholder='', topic=None):
    heading = ctk.CTkFrame(parent, fg_color='transparent')
    heading.pack(fill='x', padx=12, pady=(8, 0))
    label(heading, title, bold=True, anchor='w').pack(side='left')
    if topic:
        help_button(heading, topic).pack(side='left', padx=4)
    entry = ctk.CTkEntry(parent, textvariable=variable, height=34, border_color=BORDER)
    entry.pack(fill='x', padx=12, pady=(2, 6))
    if placeholder:
        ghost = label(entry, placeholder, size=12, muted=True, height=22, anchor='w',
                      fg_color=('#f9f9fa', '#343638'))
        def update(*_):
            if variable.get() or entry.focus_get() == entry._entry:
                ghost.place_forget()
            else:
                ghost.place(x=10, rely=0.5, anchor='w')
        trace = variable.trace_add('write', update)
        tk.Misc.bind(entry, '<Destroy>', lambda _: variable.trace_remove('write', trace))
        entry.bind('<FocusIn>', update, add='+')
        entry.bind('<FocusOut>', update, add='+')
        ghost.bind('<Button-1>', lambda _: entry.focus_set())
        update()
    return entry


def table_theme(dark):
    style = ttk.Style()
    style.theme_use('clam')
    bg, fg, header = ('#191b28', '#f1f2fc', '#252739') if dark else ('#ffffff', '#202238', '#eceefa')
    style.configure('Treeview', background=bg, foreground=fg, fieldbackground=bg,
                    borderwidth=0, rowheight=31, font=('Segoe UI', 10))
    style.configure('Treeview.Heading', background=header, foreground=fg,
                    relief='flat', font=('Segoe UI', 10, 'bold'))
    style.map('Treeview', background=[('selected', '#5850b2')], foreground=[('selected', 'white')])


class ScrollArea(ctk.CTkScrollableFrame):
    def __init__(self, parent, **options):
        super().__init__(parent, **options)
        self._parent_canvas.configure(yscrollcommand=self.scrollbar_visibility)

    def scrollbar_visibility(self, first, last):
        self._scrollbar.set(first, last)
        if float(first) == 0 and float(last) == 1:
            if self._scrollbar.winfo_manager():
                self._scrollbar.grid_remove()
        elif not self._scrollbar.winfo_manager():
            self._scrollbar.grid()


class Table(ctk.CTkFrame):
    def __init__(self, parent, headers, *, height=8, wide=False):
        super().__init__(parent, fg_color='transparent')
        self.headers = headers
        self.maximum_height = height
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        columns = tuple(range(len(headers)))
        self.tree = ttk.Treeview(self, columns=columns, show='headings', height=height)
        for col, name in enumerate(headers):
            self.tree.heading(col, text=name)
            self.tree.column(col, width=max(110, len(name) * 8 + 22) if wide else 100,
                             minwidth=85, stretch=not wide, anchor='w')
        vertical = ttk.Scrollbar(self, orient='vertical', command=self.tree.yview)
        horizontal = ttk.Scrollbar(self, orient='horizontal', command=self.tree.xview)
        self.tree.grid(row=0, column=0, sticky='nsew')
        def scroll_state(scrollbar, row, col, sticky, first, last):
            scrollbar.set(first, last)
            if float(first) == 0 and float(last) == 1:
                scrollbar.grid_remove()
            else:
                scrollbar.grid(row=row, column=col, sticky=sticky)
        self.tree.configure(yscrollcommand=lambda a, b: scroll_state(vertical, 0, 1, 'ns', a, b),
                            xscrollcommand=lambda a, b: scroll_state(horizontal, 1, 0, 'ew', a, b))

    def fill(self, rows):
        self.tree.configure(height=max(1, min(self.maximum_height, len(rows))))
        self.tree.delete(*self.tree.get_children())
        for index, row in enumerate(rows):
            self.tree.insert('', 'end', iid=str(index), values=row)

    def selected(self):
        items = self.tree.selection()
        if not items:
            raise ValueError('Selecciona una fila de la tabla.')
        return int(items[0])


def dialog(parent, title, value):
    win = ctk.CTkToplevel(parent)
    win.title(title)
    win.geometry('640x430')
    win.transient(parent.winfo_toplevel())
    area = ctk.CTkTextbox(win, wrap='word', font=('Segoe UI', 14))
    area.pack(fill='both', expand=True, padx=18, pady=18)
    area.insert('1.0', value)
    area.configure(state='disabled')
    button(win, 'Cerrar', win.destroy).pack(pady=(0, 16))
    win.focus_set()


def save_result(parent, result, kind):
    suffix = f'.{kind.lower()}'
    path = filedialog.asksaveasfilename(parent=parent, defaultextension=suffix,
                                        filetypes=[(kind, f'*{suffix}')])
    if path:
        export(path, result.headers, result.rows, result.plain)


class Distribution(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color=('#ffffff', '#191b28'), border_color=BORDER, border_width=1)
        self.segments = []
        self.canvas = tk.Canvas(self, height=26, highlightthickness=0)
        self.canvas.pack(fill='x', padx=12, pady=(12, 4))
        self.canvas.bind('<Configure>', self.draw)
        self.legend = ctk.CTkFrame(self, fg_color='transparent')
        self.legend.pack(fill='x', padx=12)
        for index, (name, color) in enumerate(COLORS.items()):
            ctk.CTkLabel(self.legend, text=f'● {name}', text_color=(color, '#d5d7ea')).grid(
                row=index//3, column=index%3, sticky='w', padx=(0, 12))
        self.bits = tk.Text(self, height=3, wrap='none', borderwidth=0, highlightthickness=0,
                            font=('Consolas', 11), padx=6, pady=4)
        self.bits.pack(fill='x', padx=12, pady=(5, 12))
        self.bits.configure(state='disabled')
        self.clear()

    def clear(self, error=False):
        self.segments = [('Capacidad insuficiente', 1)] if error else []
        self.write_bits(None, None)
        self.draw()

    def write_bits(self, ip, net):
        dark = ctk.get_appearance_mode() == 'Dark'
        self.bits.configure(state='normal', bg='#202c3d' if dark else '#f0f5fb',
                            fg='#ecf4ff' if dark else '#162840')
        self.bits.tag_config('network', foreground='#81bdff' if dark else '#124d9c')
        self.bits.tag_config('host', foreground='#ffb66d' if dark else '#8f4605')
        self.bits.delete('1.0', 'end')
        if net:
            for label, item in [('IPv4    ', ip), ('Máscara ', net.netmask)]:
                self.bits.insert('end', label)
                count = 0
                for char in binary(item):
                    self.bits.insert('end', char, 'network' if count < net.prefixlen else 'host')
                    count += char != '.'
                self.bits.insert('end', '\n')
            self.bits.insert('end', 'Red', 'network')
            self.bits.insert('end', '  /  ')
            self.bits.insert('end', 'Host', 'host')
        self.bits.configure(state='disabled')

    def show(self, s, ip=None, excluded=None):
        ranges = excluded if excluded is not None else [(s.first, s.first + s.held - 1)]
        self.segments = [('Red / broadcast', 1), ('Gateway', 1)]
        cursor = int(s.first) + 1
        for first, last in ranges:
            lo, hi = max(cursor, int(first)), int(last)
            if hi < lo:
                continue
            if lo > cursor:
                self.segments.append(('DHCP', lo - cursor))
            cutoff = int(s.first) + s.held - 1
            if lo <= cutoff:
                reserved_end = min(hi, cutoff)
                self.segments.append(('Reservadas', reserved_end - lo + 1))
                lo = reserved_end + 1
            if lo <= hi:
                self.segments.append(('Exclusiones', hi - lo + 1))
            cursor = hi + 1
        if cursor <= int(s.last):
            self.segments.append(('DHCP', int(s.last) - cursor + 1))
        self.segments.append(('Red / broadcast', 1))
        if not s.fits:
            self.segments.append(('Capacidad insuficiente', 1))
        self.write_bits(ip or s.net.network_address, s.net)
        self.draw()

    def draw(self, event=None):
        self.canvas.delete('all')
        self.canvas.configure(bg='#202c3d' if ctk.get_appearance_mode() == 'Dark' else '#e4edf8')
        total = sum(size for _, size in self.segments)
        if total:
            width = max(1, self.canvas.winfo_width())
            minimum = min(8, width / len(self.segments))
            available = width - minimum * len(self.segments)
            x = 0
            for name, size in self.segments:
                end = x + minimum + available * size / total
                self.canvas.create_rectangle(x, 0, end, 26, fill=COLORS[name], width=0)
                x = end


class View(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color='transparent')
        self.app = app
        self.result = None
        self.job = None
        self.vars = {}
        self.status = ctk.StringVar()
        self.head = ctk.CTkFrame(self, fg_color='transparent')
        self.head.pack(fill='x', pady=(0, 8))
        self.body = ScrollArea(self, fg_color='transparent')
        self.body.pack(fill='both', expand=True)

    def var(self, name, initial, callback=None):
        value = self.vars[name] = ctk.StringVar(value=initial)
        value.trace_add('write', callback or self.schedule)
        return value

    def schedule(self, *_):
        if self.job:
            self.after_cancel(self.job)
        self.job = self.after(140, self.refresh)

    def toolbar(self, educational=True, history=True):
        bar = ctk.CTkFrame(self.head, fg_color='transparent')
        bar.pack(fill='x')
        self.actions = []
        commands = [('Copiar', self.copy), ('TXT', lambda: self.save('TXT')),
                    ('CSV', lambda: self.save('CSV'))]
        if educational:
            commands.append(('¿Cómo se calculó?', self.explain))
        if history:
            commands.append(('Guardar en historial', self.record))
        for title, action in commands:
            widget = button(bar, title, action)
            widget.pack(side='left', padx=(0, 5))
            self.actions.append(widget)
        self.alert = ctk.CTkLabel(self.head, textvariable=self.status, anchor='w', justify='left', wraplength=720)
        self.alert.pack(fill='x', pady=(5, 0))
        self.head.bind('<Configure>', lambda event: self.alert.configure(wraplength=max(200, event.width - 10)))

    def transfer_buttons(self, source):
        bar = ctk.CTkFrame(self.head, fg_color='transparent')
        bar.pack(fill='x', pady=(4, 0))
        actions = []
        for title, open_generator in [('Enviar al proyecto', False), ('Continuar al generador Cisco', True)]:
            item = button(bar, title, lambda open_generator=open_generator:
                          self.app.send_to_cisco(source, open_generator),
                          kind='primary' if open_generator else 'secondary')
            item.pack(side='left', padx=(0, 5))
            actions.append(item)
        self.transfer_actions = actions

    def enable_transfer(self, enabled):
        for item in self.transfer_actions:
            item.configure(state='normal' if enabled else 'disabled')

    def set_result(self, result, status='', error=False):
        self.result = result
        self.status.set(status)
        self.alert.configure(text_color=('#a72138', '#ff8f9d') if error else MUTED)
        for widget in self.actions:
            widget.configure(state='normal' if result is not None else 'disabled')

    def refresh(self):
        if self.job:
            self.after_cancel(self.job)
        self.job = None
        try:
            self.calculate()
        except ValueError as error:
            self.set_result(None, str(error), True)
            self.clear()

    def values(self, *keys):
        return [self.vars[key].get().strip() for key in keys]

    def state(self):
        return {key: value.get() for key, value in self.vars.items()}

    def restore(self, state):
        for key in self.vars.keys() & state.keys():
            self.vars[key].set(state[key])
        self.schedule()

    def copy(self):
        if self.result:
            self.clipboard_clear()
            self.clipboard_append(self.result.text())

    def save(self, kind):
        if self.result:
            try:
                save_result(self, self.result, kind)
            except OSError as error:
                messagebox.showerror('Exportación', str(error), parent=self)

    def explain(self):
        if self.result:
            dialog(self, 'Ver procedimiento', self.result.explanation)

    def record(self):
        if self.result:
            self.app.record(self, self.result)

    def clear(self):
        pass
