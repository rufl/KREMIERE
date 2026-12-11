"""Launch system programs without leaking the frozen app's bundled library paths."""
from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import threading

_DLL_LOCK=threading.Lock()


def clean_environment(source=None):
    env=dict(os.environ if source is None else source)
    if not getattr(sys,'frozen',False):
        return env
    for name in ('LD_LIBRARY_PATH','LIBPATH'):
        original=env.get(name+'_ORIG')
        if original:
            env[name]=original
        else:
            env.pop(name,None)
    root=getattr(sys,'_MEIPASS',None)
    if root and env.get('PATH'):
        bundle=Path(root).resolve()
        def keep(value):
            try:
                return not Path(value).resolve().is_relative_to(bundle)
            except (OSError,ValueError):
                return True
        env['PATH']=os.pathsep.join(value for value in env['PATH'].split(os.pathsep) if keep(value))
    return env


@contextmanager
def external_dll_search():
    if sys.platform!='win32' or not getattr(sys,'frozen',False):
        yield; return
    with _DLL_LOCK:
        kernel=ctypes.windll.kernel32
        get=kernel.GetDllDirectoryW; get.argtypes=[ctypes.c_uint,ctypes.c_wchar_p]; get.restype=ctypes.c_uint
        set_directory=kernel.SetDllDirectoryW; set_directory.argtypes=[ctypes.c_wchar_p]; set_directory.restype=ctypes.c_int
        buffer=ctypes.create_unicode_buffer(32768)
        size=get(len(buffer),buffer)
        previous=buffer.value if size else None
        if not set_directory(None):
            raise OSError('Could not reset the DLL search path for the external application.')
        try:
            yield
        finally:
            set_directory(previous)


def run_external(args,**kwargs):
    kwargs['env']=clean_environment(kwargs.get('env'))
    with external_dll_search():
        return subprocess.run(args,**kwargs)


def spawn_external(args,**kwargs):
    kwargs['env']=clean_environment(kwargs.get('env'))
    if sys.platform=='win32':
        kwargs.setdefault('creationflags',subprocess.CREATE_NO_WINDOW)
    with external_dll_search():
        return subprocess.Popen(args,**kwargs)
