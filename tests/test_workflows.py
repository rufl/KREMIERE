import configparser
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import workflows
from desktop import desktop_entry, install_desktop


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='kremiere-workflows-')
        self.root=Path(self.temp.name).resolve()
        self.rc=self.root/'kdenliverc'; self.rc.write_text('[env]\ndefaultimageapp=MyExistingEditor\n',encoding='utf-8')
        self.exe=self.root/'a tool.exe'; self.exe.write_bytes(b'fake tool')
    def tearDown(self): self.temp.cleanup()

    def test_native_bindings_preserve_existing_editor(self):
        found={key:None for key in workflows.TOOLS}; found['inkscape']=str(self.exe)
        with patch.object(workflows,'discover_tools',return_value=found):
            applied=workflows.configure_native(self.rc,{},self.exe)
        self.assertNotIn('defaultimageapp',applied)
        self.assertEqual(applied['defaultvideoapp'],str(self.exe))
        cp=configparser.ConfigParser(); cp.read(self.rc,encoding='utf-8')
        self.assertEqual(cp['env']['defaultimageapp'],'MyExistingEditor')

    def test_replace_is_explicit_and_unavailable_tools_are_not_invented(self):
        found={key:None for key in workflows.TOOLS}; found['inkscape']=str(self.exe)
        with patch.object(workflows,'discover_tools',return_value=found):
            applied=workflows.configure_native(self.rc,{'replace_existing':True},None)
        self.assertEqual(set(applied),{'defaultimageapp'})

    def test_owned_hub_is_updated_but_a_later_user_override_is_preserved(self):
        old=str(self.root/'old-launcher.exe')
        cp=configparser.ConfigParser(); cp.optionxform=str; cp['env']={'defaultvideoapp':old.replace('\\','\\\\')}
        with self.rc.open('w',encoding='utf-8') as f: cp.write(f)
        with patch.object(workflows,'discover_tools',return_value={key:None for key in workflows.TOOLS}):
            applied=workflows.configure_native(self.rc,{},self.exe,{'defaultvideoapp':old})
            self.assertEqual(applied['defaultvideoapp'],str(self.exe))
            cp=configparser.ConfigParser(); cp.optionxform=str; cp['env']={'defaultvideoapp':'MyOwnEditor'}
            with self.rc.open('w',encoding='utf-8') as f: cp.write(f)
            applied=workflows.configure_native(self.rc,{},self.exe,{'defaultvideoapp':old})
            self.assertEqual(applied,{})

    def test_disabled_companions_leave_settings_byte_identical(self):
        before=self.rc.read_bytes()
        self.assertEqual(workflows.configure_native(self.rc,{'enabled':False},self.exe),{})
        self.assertEqual(self.rc.read_bytes(),before)

    def test_media_arguments_remain_separate_and_unsupported_types_are_not_passed(self):
        media=self.root/'a clip; $(unused).mov'; media.write_bytes(b'fake video')
        command=workflows.tool_command('gyroflow',self.exe,media)
        self.assertEqual(command,[str(self.exe),str(media)])
        self.assertEqual(workflows.tool_command('natron',self.exe,media),[str(self.exe)])
        with self.assertRaises(ValueError): workflows.tool_command('unknown',self.exe,media)

    def test_identity_cube_order_and_sample_count(self):
        target=self.root/'identity.cube'
        self.assertEqual(workflows.write_cube(target),17**3)
        rows=[line for line in target.read_text().splitlines() if line and line[0].isdigit()]
        self.assertEqual(len(rows),17**3)
        self.assertEqual(rows[0],'0.00000000 0.00000000 0.00000000')
        self.assertEqual(rows[1],'0.06250000 0.00000000 0.00000000')
        self.assertEqual(rows[-1],'1.00000000 1.00000000 1.00000000')

    def test_color_controls_have_limits_and_neutral_saturation(self):
        values=workflows.transform_rgb((.2,.4,.6),saturation=0)
        self.assertAlmostEqual(values[0],values[1]); self.assertAlmostEqual(values[1],values[2])
        self.assertEqual(workflows.transform_rgb((1,1,1),exposure=2),(1,1,1))
        for control in [{'exposure':float('nan')},{'saturation':3},{'warmth':1}]:
            with self.assertRaises(ValueError): workflows.transform_rgb((.2,.4,.6),**control)

    def test_user_desktop_entry_quotes_paths_and_retains_previous_entry(self):
        command=[str(self.root/'folder with spaces/kremiere%launcher')]
        text=desktop_entry(command)
        self.assertIn('%%launcher',text); self.assertIn('Exec="',text)
        path=install_desktop(command,self.root/'share')
        install_desktop([str(self.exe)],self.root/'share')
        self.assertEqual(path.with_suffix('.desktop.previous').read_text(encoding='utf-8'),text)
        with self.assertRaises(ValueError): desktop_entry(['bad\npath'])


class FrozenEnvironmentTest(unittest.TestCase):
    def test_frozen_child_restores_host_libraries_and_removes_bundle_path(self):
        import os, processes
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            source={"LD_LIBRARY_PATH":str(root), "LD_LIBRARY_PATH_ORIG":"host-libraries", "PATH":str(root/"bin")+os.pathsep+str(root.parent/"system-bin")}
            with patch.object(processes.sys,"frozen",True,create=True), patch.object(processes.sys,"_MEIPASS",str(root),create=True):
                cleaned=processes.clean_environment(source)
            self.assertEqual(cleaned["LD_LIBRARY_PATH"],"host-libraries")
            self.assertEqual(cleaned["PATH"],str(root.parent/"system-bin"))
            self.assertEqual(source["LD_LIBRARY_PATH"],str(root))

    def test_frozen_child_unsets_loader_path_when_no_original_exists(self):
        import processes
        with patch.object(processes.sys,"frozen",True,create=True):
            self.assertNotIn("LD_LIBRARY_PATH",processes.clean_environment({"LD_LIBRARY_PATH":"bundle"}))

    def test_source_mode_keeps_user_environment(self):
        import processes
        source={"LD_LIBRARY_PATH":"custom", "PATH":"custom-path"}
        with patch.object(processes.sys,"frozen",False,create=True):
            self.assertEqual(processes.clean_environment(source),source)


class WorkflowRecipeTest(unittest.TestCase):
    def test_title_escapes_text_and_has_no_external_resources(self):
        import xml.etree.ElementTree as ET
        from workflow_recipes import lower_third_svg
        name='A & B <Studio> "name"'
        xml=lower_third_svg(name, "Director / editor", "#abcdef")
        svg=ET.fromstring(xml); ns={"s":"http://www.w3.org/2000/svg"}
        self.assertEqual(svg.attrib["viewBox"],"0 0 1920 1080")
        self.assertEqual(svg.find(".//s:text[@id='name']",ns).text,name)
        self.assertEqual(svg.find(".//s:rect[@id='accent']",ns).attrib["fill"],"#ABCDEF")
        self.assertNotIn("<script",xml); self.assertNotIn("href=",xml)
        self.assertNotIn("font-face",xml)
        self.assertEqual(len(svg.findall("s:rect",ns)),2)

    def test_title_rejects_invalid_input_without_overwriting_target(self):
        from workflow_recipes import write_lower_third
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"title.svg"; path.write_text("original",encoding="utf-8")
            for values in [{"name":""},{"name":"x"*49},{"name":"Valid","detail":"x"*81},{"name":"Invalid\x00"},{"name":"Two\nlines"},{"name":"Valid","accent":"red;bad"}]:
                with self.assertRaises(ValueError): write_lower_third(path,**values)
                self.assertEqual(path.read_text(encoding="utf-8"),"original")
            with self.assertRaises(ValueError): write_lower_third(Path(temp)/"clip.mov","Name")
            write_lower_third(path,"Name")
            self.assertIn("Kremiere lower third",path.read_text(encoding="utf-8"))

    def test_workflow_chooser_and_title_dialog_initialize(self):
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest("Tcl/Tk is not installed")
        from tkinter import ttk
        from theme import apply_theme
        from workflow_recipes import RECIPES, show_recipe_panel, show_title_builder
        root=tk.Tk(); root.withdraw()
        try:
            apply_theme(root)
            frame=ttk.Frame(root); frame.pack()
            chooser=show_recipe_panel(frame,root,lambda _:None)
            for name in RECIPES:
                chooser.set(name); chooser.event_generate("<<ComboboxSelected>>"); root.update()
            from roughcut import show_roughcut
            with tempfile.TemporaryDirectory() as temp:
                media=Path(temp)/"in.mov"; media.touch()
                show_roughcut(root,Path(temp)/"tool",str(media))
            show_title_builder(root,lambda _:None); root.update()
            self.assertTrue(any(child.winfo_class()=="Toplevel" for child in root.winfo_children()))
        finally:
            root.destroy()


class RoughCutTest(unittest.TestCase):
    def test_explicit_export_is_isolated_and_arguments_are_not_shell_text(self):
        import roughcut
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp).resolve(); exe=base/'auto editor.exe'; exe.write_bytes(b'tool')
            media=base/'source & $(unused).mov'; media.write_bytes(b'original')
            folder,job=roughcut.prepare_job(exe,media,base)
            other,_=roughcut.prepare_job(exe,media,base)
            self.assertNotEqual(folder,other)
            self.assertEqual(job['command'][:2],[str(exe),str(media)])
            self.assertEqual(job['command'][6:8],['--export','kdenlive'])
            self.assertEqual(Path(job['output']).parent,folder)
            self.assertEqual(media.read_bytes(),b'original')
            self.assertTrue((folder/'job.json').is_file())
            with patch('processes.spawn_external') as spawn:
                spawn.return_value.pid=123
                roughcut.start_job(folder,job)
                self.assertEqual(spawn.call_args.args[0],job['command'])
                self.assertEqual(job['status'],'running')
                self.assertTrue((folder/'auto-editor.log').is_file())

    def test_export_failure_and_malformed_outputs_are_not_successes(self):
        import roughcut
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp).resolve(); exe=base/'tool'; exe.touch(); media=base/'in.wav'; media.touch()
            folder,job=roughcut.prepare_job(exe,media,base)
            output=Path(job['output'])
            self.assertFalse(roughcut.finish_job(folder,job,0))
            output.write_text('<not-a-project/>',encoding='utf-8')
            self.assertFalse(roughcut.finish_job(folder,job,0))
            output.write_text('<mlt/>',encoding='utf-8')
            self.assertFalse(roughcut.finish_job(folder,job,1))
            self.assertTrue(roughcut.finish_job(folder,job,0))
            self.assertEqual(job['status'],'exported')

    def test_invalid_controls_do_not_create_output_jobs(self):
        import roughcut
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp); exe=base/'tool'; exe.touch(); media=base/'in.mov'; media.touch()
            before=set(base.iterdir())
            for threshold,margin in [(0,.2),(1,.2),(.04,-1),(.04,11),(float('nan'),.2),(.04,float('inf'))]:
                with self.assertRaises(ValueError): roughcut.prepare_job(exe,media,base,threshold,margin)
            self.assertEqual(set(base.iterdir()),before)
            with self.assertRaises(ValueError): workflows.tool_command('autoeditor',exe,media)
