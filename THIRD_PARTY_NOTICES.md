# Third-party runtime notices

Kremiere code is MIT. Source Sans 3 remains under SIL OFL 1.1 in
`assets/fonts/LICENSE.md`. Binary bundles also contain CPython, Tcl/Tk and the
PyInstaller bootloader, with platform runtime dependencies such as libffi,
OpenSSL and zlib. Their original notices/licenses accompany release archives
under `licenses/`, and are readable from the launcher's Licenses dialog.

The build copies the Python distribution's actual LICENSE and PyInstaller's
installed COPYING notice. Tcl/Tk, OpenSSL and zlib notices are retained here
from the upstream sources below; Python's distribution notice includes libffi.
These are separate licenses and are not relicensed by Kremiere's MIT license.
PyInstaller's bootloader exception permits distribution of the frozen application
under its own license; its full COPYING notice is included.

- Python: https://github.com/python/cpython/blob/3.13/LICENSE
- Tcl: https://github.com/tcltk/tcl/blob/core-8-6-branch/license.terms
- Tk: https://github.com/tcltk/tk/blob/core-8-6-branch/license.terms
- OpenSSL: https://github.com/openssl/openssl/blob/openssl-3.0/LICENSE.txt
- OpenSSL notices: https://github.com/openssl/openssl/blob/openssl-3.0/NOTICE.md
- zlib: https://github.com/madler/zlib/blob/master/LICENSE
- PyInstaller: https://github.com/pyinstaller/pyinstaller/blob/v6.22.3/COPYING.txt

No Kdenlive or companion executable is included. Those are separately installed
applications with their own distributions and licenses.
