import csv
import customtkinter as ctk
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import TclError
import unittest
from zipfile import ZipFile
from unittest.mock import patch

from ui.main_window import NetworkCalculator
from utils.storage import read


def descendants(widget, kind):
    for child in widget.winfo_children():
        if isinstance(child, kind):
            yield child
        yield from descendants(child, kind)


class GraphicWorkflow(unittest.TestCase):
    def save_vlan_row(self, editor, row, action):
        buttons = descendants(editor, ctk.CTkButton)
        next(button for button in buttons if button.cget('text') == action).invoke()
        panel = editor.panel
        panel.update()
        entries = list(descendants(panel, ctk.CTkEntry))
        self.assertEqual(len(entries), len(row))
        for entry, value in zip(entries, row):
            entry.delete(0, 'end')
            entry.insert(0, value)
        save = next(button for button in descendants(panel, ctk.CTkButton)
                    if button.cget('text') == 'Guardar fila')
        save.invoke()
        return panel

    def test_app_workflow(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with patch('ui.main_window.DATA', root):
                try:
                    app = NetworkCalculator()
                except TclError as error:
                    self.skipTest(f'Pantalla gráfica no disponible: {error}')
                try:
                    app.geometry('945x675')
                    self.exercise(app, root)
                finally:
                    app.destroy()

    def exercise(self, app, root):
        for key in app.views:
            app.show(key)
            app.update()
            self.assertTrue(app.views[key].winfo_ismapped(), key)
        app.show('ipv4')
        ipv4 = app.views['ipv4']
        ipv4.vars['ip'].set('192.168.0.219')
        ipv4.vars['hosts'].set('30')
        ipv4.vars['mask'].set('255.255.255.192')
        self.assertEqual(ipv4.vars['cidr'].get(), '/26')
        ipv4.calculate()
        self.assertEqual(str(dict(ipv4.result.rows)['Dirección de red']), '192.168.0.192')
        ipv4.copy()
        self.assertIn('192.168.0.192', app.clipboard_get())
        ipv4.explain()
        app.update()
        dialogs = [child for child in ipv4.winfo_children() if child.winfo_toplevel() is child]
        self.assertEqual(len(dialogs), 1)
        self.assertEqual(dialogs[0].title(), 'Ver procedimiento')
        dialogs[0].destroy()

        app.show('masks')
        masks = app.views['masks']
        masks.vars['hosts'].set('30')
        masks.calculate()
        self.assertEqual(dict(masks.result.rows)['Prefijo CIDR'], '/26')

        app.show('dhcp')
        dhcp = app.views['dhcp']
        dhcp.vars['ip'].set('192.168.0.192')
        dhcp.vars['mask'].set('/26')
        dhcp.vars['custom'].set('192.168.0.201')
        dhcp.calculate()
        self.assertEqual(dict(dhcp.result.rows)['Capacidad máxima del pool'], 56)
        self.assertEqual(sum(row[0] == 'Rango DHCP' for row in dhcp.result.rows), 2)

        app.show('vlsm')
        vlsm = app.views['vlsm']
        vlsm.vars['base'].set('192.168.0.0/23')
        new_row = ('11', 'Laboratorio', '30', '5', 'LAB')
        modal = self.save_vlan_row(vlsm.editor, new_row, 'Agregar departamento')
        self.assertFalse(modal.winfo_manager())
        self.assertEqual(vlsm.editor.rows, [new_row])
        vlsm.editor.table.tree.selection_set('0')
        edited = ('11', 'Laboratorio', '40', '5', 'LAB')
        modal = self.save_vlan_row(vlsm.editor, edited, 'Editar')
        self.assertFalse(modal.winfo_manager())
        self.assertEqual(vlsm.editor.rows, [edited])
        duplicate = self.save_vlan_row(vlsm.editor, edited, 'Agregar departamento')
        self.assertTrue(duplicate.winfo_manager())
        self.assertEqual(vlsm.editor.rows, [edited])
        self.assertTrue(any('duplicados' in label.cget('text')
                            for label in descendants(duplicate, ctk.CTkLabel)))
        duplicate.pack_forget()
        app.practice()
        vlsm.calculate()
        self.assertEqual(len(vlsm.result.rows), 4)
        self.assertIn('VLAN 30', vlsm.diagram_label.cget('text'))
        vlsm.table.tree.selection_set('3')
        vlsm.show_selection()
        self.assertIn('VLAN 40', vlsm.diagram_label.cget('text'))
        vlsm.record()
        self.assertEqual(len(read(root / 'history.json')), 1)
        app.show('history')
        history = app.views['history']
        history.table.tree.selection_set('0')
        history.select()
        self.assertEqual(len(history.result.rows), 4)

        vlsm.send()
        cisco = app.views['cisco']
        cisco.calculate()
        self.assertIn('ip dhcp pool SOPORTE', cisco.result.text())
        text_file = root / 'ios.txt'
        csv_file = root / 'vlsm.csv'
        with patch('ui.components.filedialog.asksaveasfilename', return_value=str(text_file)):
            cisco.save('TXT')
        with patch('ui.components.filedialog.asksaveasfilename', return_value=str(csv_file)):
            vlsm.save('CSV')
        self.assertEqual(text_file.read_text(encoding='utf-8'), cisco.result.text())
        with csv_file.open(encoding='utf-8-sig', newline='') as file:
            self.assertEqual(len(list(csv.reader(file))), 5)

        project = root / 'practice.json'
        with patch('ui.main_window.filedialog.asksaveasfilename', return_value=str(project)):
            app.save_project()
        vlsm.editor.replace([])
        with patch('ui.main_window.filedialog.askopenfilename', return_value=str(project)):
            app.open_project()
        vlsm.calculate()
        self.assertEqual(len(vlsm.result.rows), 4)

        app.show('settings')
        app.apply_mode('Claro')
        with patch('ui.main_window.messagebox.showinfo'):
            app.save_preferences('6')
        self.assertEqual(read(root / 'settings.json'), {'mode': 'Claro', 'reserved': '6'})
        app.apply_mode('Oscuro')
        app.show('cisco')
        app.geometry('840x560')
        app.update()
        self.assertTrue(cisco.add_trunk.winfo_viewable())
        cisco.add_trunk.invoke()
        app.update()
        self.assertTrue(cisco.topology_window.winfo_viewable())
        cisco.topology_window.destroy()

        with patch('ui.cisco_view.messagebox.askyesno', return_value=True):
            cisco.load_practice()
        app.update()
        access, links = cisco.wiring_rows()
        self.assertEqual(len(access), 8)
        self.assertIn(('Switch-01', 'Fa0/1 – Fa0/6', '10', 'Gerencia'), access)
        self.assertIn(('Switch-02', 'Fa0/19 – Fa0/24', '40', 'Soporte'), access)
        self.assertEqual(links, [
            ('Switch-Host', 'Gi0/1', 'Switch-01', 'Gi0/1', '10,20,30,40'),
            ('Switch-Host', 'Gi0/2', 'Switch-02', 'Gi0/1', '10,20,30,40'),
        ])
        wiring = [child for child in cisco.winfo_children()
                  if child.winfo_toplevel() is child and child.title() == 'Cableado del proyecto']
        self.assertEqual(len(wiring), 1)
        wiring[0].destroy()
        cisco.generate_all()
        app.update()
        windows = [child for child in cisco.winfo_children()
                   if child.winfo_toplevel() is child and child.title() == 'Configuraciones Cisco del proyecto']
        self.assertEqual(len(windows), 1)
        windows[0].destroy()

        from core.cisco_project import project_outputs
        configs = project_outputs(cisco.devices, cisco.catalog, cisco.links)
        self.assertIn('ip dhcp pool DHCP-30', configs['Switch-Host'])
        self.assertIn('no ip routing', configs['Switch-Host'])
        archive = root / 'Cisco.zip'
        with patch('ui.cisco_view.filedialog.asksaveasfilename', return_value=str(archive)):
            cisco.export_zip(app, configs)
        with ZipFile(archive) as file:
            self.assertEqual(set(file.namelist()), {f'{host}.txt' for host in configs})
            for host, cli in configs.items():
                self.assertEqual(file.read(f'{host}.txt').decode(), cli)

        with patch('ui.main_window.filedialog.asksaveasfilename', return_value=str(project)):
            app.save_project()
        saved = read(project)
        old_state = cisco.state()
        cisco.restore(old_state)
        self.assertEqual(len(cisco.devices), 1)
        app.load_project(saved)
        self.assertEqual(len(cisco.devices), 3)
        self.assertEqual(len(cisco.links), 2)
        self.assertEqual(len(cisco.template), 4)
        legacy = {**saved, 'version': 1}
        del legacy['cisco_project']
        legacy['views']['cisco'] = {key: value for key, value in old_state.items()
                                     if key not in ('role', 'dhcp', 'catalog_vlans')}
        app.load_project(legacy)
        self.assertEqual(len(cisco.devices), 1)
        self.assertEqual(cisco.devices[0]['hostname'], old_state['hostname'])
        app.update()
        wizard = app.views['wizard']
        for example in ('02', '03'):
            with patch('ui.main_window.messagebox.askyesno', return_value=True):
                app.new_workspace(example)
            self.assertEqual(app.current, 'wizard')
            self.assertEqual(len(wizard.vlsm.editor.rows), 4)
            initial_children = len(wizard.winfo_children())
            for step in range(1, 8):
                wizard.advance()
                app.update()
                self.assertEqual(wizard.step, step, wizard.error_label.cget('text'))
                if step == 4:
                    from ui.cisco_widgets import PortPanel
                    cisco.load_device(1)
                    wizard.render()
                    panel = next(descendants(wizard.body, PortPanel))
                    panel.range.insert(0, '1-2')
                    panel.select_range()
                    panel.vlan.set('10 · ' + ('Gerencia' if example == '02' else 'Administracion'))
                    panel.apply()
                    self.assertEqual(cisco.devices[1]['vlans'][0][2], '1,2')
                    template = next(widget for widget in descendants(wizard.body, ctk.CTkButton)
                                    if widget.cget('text') == 'Aplicar distribución del ejemplo')
                    template.invoke()
            configs = project_outputs(cisco.devices, cisco.catalog, cisco.links)
            host = configs['Switch-Host']
            self.assertEqual(host.count('ip dhcp pool'), 4 if example == '02' else 3)
            if example == '03':
                self.assertIn('ip routing', host.splitlines())
                self.assertIn('dns-server 192.168.40.2', host)
                self.assertTrue(any('www.empresa.test' in widget.cget('text')
                                    for widget in descendants(wizard.body, ctk.CTkLabel)))
            else:
                self.assertIn('no ip routing', host.splitlines())
            self.assertIn('switchport access vlan 40', configs['Switch-01'])
            wizard.previous()
            self.assertEqual(wizard.step, 6)
            self.assertEqual(wizard.state()['example'], example)
            self.assertEqual(len(wizard.winfo_children()), initial_children)
        with patch('ui.main_window.filedialog.asksaveasfilename', return_value=str(project)):
            app.save_project()
        guided = read(project)
        wizard.restore({})
        app.load_project(guided)
        self.assertEqual(wizard.step, 6)
        self.assertEqual(wizard.example, '03')
        self.assertTrue(app.recents)
        app.show('masks')
        masks.vars['hosts'].set('30')
        with patch('tkinter.messagebox.askyesno', return_value=True):
            masks.use_mask()
        self.assertEqual(ipv4.vars['cidr'].get(), '/26')
        self.assertEqual(app.current, 'ipv4')
