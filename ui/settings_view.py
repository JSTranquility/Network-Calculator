import customtkinter as ctk
from .components import button, field
from .theme import card


class SettingsView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color='transparent')
        panel = card(self)
        panel.pack(fill='x')
        self.mode = ctk.StringVar(value=app.mode)
        self.reserve = ctk.StringVar(value=app.reservations)
        ctk.CTkLabel(panel, text='Apariencia', anchor='w').pack(fill='x', padx=10, pady=(10, 2))
        ctk.CTkOptionMenu(panel, variable=self.mode, values=['Claro', 'Oscuro'],
                          command=app.apply_mode).pack(anchor='w', padx=10)
        field(panel, 'IP reservadas por defecto (nuevas entradas)', self.reserve)
        button(panel, 'Guardar preferencias', lambda: app.save_preferences(self.reserve.get())).pack(
            anchor='w', padx=10, pady=(0, 12))
