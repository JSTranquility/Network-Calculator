import customtkinter as ctk

BACKGROUND = ('#f5f6fb', '#101118')
SIDEBAR = ('#ecedf7', '#151620')
SURFACE = ('#ffffff', '#191b28')
BORDER = ('#dfe2f0', '#303246')
TEXT = ('#202238', '#f1f2fc')
MUTED = ('#515673', '#b0b4ce')
ACCENT = ('#5344bb', '#6958dc')
HOVER = ('#4233a5', '#6251d0')
VLAN_COLORS = ('#5148ad', '#216596', '#18715e', '#a1572f', '#884474', '#495887')
ICONS = {'home': '⌂', 'wizard': '◇', 'ipv4': '⊞', 'masks': '▧', 'vlsm': '▦',
         'dhcp': '⇄', 'cisco': '▤', 'reference': '≡', 'glossary': '?',
         'history': '◷', 'settings': '⚙'}


def card(parent, **options):
    return ctk.CTkFrame(parent, fg_color=SURFACE, border_width=1,
                        border_color=BORDER, corner_radius=12, **options)


def label(parent, text='', size=13, bold=False, muted=False, **options):
    return ctk.CTkLabel(parent, text=text, text_color=MUTED if muted else TEXT,
                        font=('Segoe UI', size, 'bold' if bold else 'normal'), **options)


def vlan_color(vid):
    return VLAN_COLORS[int(vid) % len(VLAN_COLORS)]

