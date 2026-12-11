"""User-local Linux desktop integration, called explicitly by the user."""
import os
from pathlib import Path
import shutil


def desktop_entry(command):
    def quote(value):
        value=str(value)
        if '\n' in value or '\r' in value:
            raise ValueError("Desktop command paths must not contain newlines.")
        value=value.replace('%','%%').replace('\\','\\\\').replace('"','\\"').replace('$','\\$').replace('`','\\`')
        return '"'+value+'"'
    return '[Desktop Entry]\nType=Application\nName=Kremiere\nComment=Reversible Kdenlive workspace pack and companion workflows\nExec='+' '.join(quote(arg) for arg in command)+'\nIcon=video-x-generic\nTerminal=false\nCategories=AudioVideo;Video;\nStartupNotify=true\n'


def install_desktop(command, data_home=None):
    import patcher
    base=Path(data_home or os.environ.get('XDG_DATA_HOME', Path.home()/'.local/share'))
    path=base/'applications/kremiere.desktop'; path.parent.mkdir(parents=True,exist_ok=True)
    payload=desktop_entry(command)
    if path.is_file() and path.read_text(encoding='utf-8') != payload:
        shutil.copy2(path,path.with_suffix('.desktop.previous'))
    patcher.write_text_atomic(path,payload)
    return path
