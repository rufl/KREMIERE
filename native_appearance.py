"""Premiere-dark KDE color scheme, selected through the native framework setting.

Palette values are greys/blues measured from Premiere Pro 26's darkest UI by
the FilmCraft project (public theme tokens, credited in NOTICE.md); grouped
here as an original KDE scheme. No Adobe assets, icons, fonts or artwork.
"""
import configparser
from pathlib import Path

SCHEME_NAME = "Kremiere Dark"
SCHEME_FILE = "KremiereDark.colors"
# Pre-release v1.15 dev schemes; legacy snapshots may reference them.
LEGACY_SCHEME_NAME = "Kremiere Neutral"
LEGACY_SCHEME_FILE = "KremiereNeutral.colors"
PREVIOUS_SCHEME_NAME = "Kremiere Premiere Dark"
PREVIOUS_SCHEME_FILE = "KremierePremiereDark.colors"
# Kdenlive/KColorSchemeManager rewrites the display name to the scheme ID
# (filename stem) when it saves settings, so both forms count as managed.
MANAGED_SCHEME_NAMES = (SCHEME_NAME, "KremiereDark",
                        PREVIOUS_SCHEME_NAME, "KremierePremiereDark",
                        LEGACY_SCHEME_NAME, "KremiereNeutral")

# Premiere 26 "Darkest" measured tokens (FilmCraft theme.rs), as RGB.
PANEL = (29, 29, 29)        # panel / timeline / monitor background
FIELD = (14, 14, 14)        # recessed fields
HOVER = (44, 44, 44)        # hover surface
BUTTON = (42, 42, 42)       # button surface (button_hover grey 42)
HEADER = (32, 32, 32)       # tab/header/timeline-field grey (measured)
PRESSED = (58, 58, 58)      # pressed / active pill
SEPARATOR = (48, 48, 48)    # borders / separators
TEXT = (209, 209, 209)      # primary text
TEXT_DIM = (176, 176, 176)  # secondary text / inactive tabs
TEXT_FAINT = (110, 110, 110)
ACCENT = (47, 107, 223)     # selection / primary button
ACCENT_HOVER = (63, 124, 232)
FOCUS = (87, 148, 236)      # focus ring / playhead blue
TIMECODE = (64, 150, 243)   # links / hot text
DANGER = (220, 81, 61)
WARNING = (217, 161, 59)
POSITIVE = (45, 157, 120)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


def hex_color(rgb):
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def legacy_scheme_path(profile):
    return Path(profile["data"]).resolve().parent / "color-schemes" / LEGACY_SCHEME_FILE

def previous_scheme_path(profile):
    return Path(profile["data"]).resolve().parent / "color-schemes" / PREVIOUS_SCHEME_FILE


def scheme_path(profile):
    # Native profile.data is GenericDataLocation/kdenlive on Windows and Linux.
    return Path(profile["data"]).resolve().parent / "color-schemes" / SCHEME_FILE


def scheme_text():
    # KDE groups: Window chrome, View lists/fields, Button, Selection,
    # Tooltip, Complementary side panels, Header column/tab headers.
    # View uses FIELD for inputs-adjacent surfaces via BackgroundAlternate
    # contrast in Breeze; keep View at PANEL so bins match panel bodies.
    colors = {
        "Window": (PANEL, TEXT),
        "View": (PANEL, TEXT),
        "Button": (BUTTON, TEXT),
        "Selection": (ACCENT, WHITE),
        "Tooltip": (HOVER, TEXT),
        "Complementary": (PANEL, TEXT_DIM),
        "Header": (HEADER, TEXT_DIM),
    }
    alternates = {
        "Window": HEADER, "View": HEADER, "Button": PRESSED,
        "Selection": ACCENT_HOVER, "Tooltip": PRESSED,
        "Complementary": HEADER, "Header": HOVER,
    }
    lines = ["[General]", f"Name={SCHEME_NAME}", "ColorScheme=KremiereDark",
             "shadeSortColumn=true", "", "[KDE]", "contrast=4", ""]
    for group, (background, foreground) in colors.items():
        values = {"BackgroundNormal": background, "BackgroundAlternate": alternates[group],
                  "ForegroundNormal": foreground, "ForegroundInactive": TEXT_FAINT,
                  "ForegroundActive": TIMECODE, "ForegroundLink": TIMECODE,
                  "ForegroundVisited": (149, 127, 196), "ForegroundNegative": DANGER,
                  "ForegroundNeutral": WARNING, "ForegroundPositive": POSITIVE,
                  "DecorationFocus": FOCUS, "DecorationHover": TEXT_DIM}
        lines.append(f"[Colors:{group}]")
        lines.extend(key + '=' + ','.join(map(str, value)) for key, value in values.items())
        lines.append("")
    faint = ','.join(map(str, TEXT_FAINT))
    header_fg = {"ForegroundNormal": TEXT_DIM, "ForegroundInactive": TEXT_FAINT,
                 "ForegroundActive": TIMECODE, "ForegroundLink": TIMECODE,
                 "ForegroundVisited": (149, 127, 196), "ForegroundNegative": DANGER,
                 "ForegroundNeutral": WARNING, "ForegroundPositive": POSITIVE,
                 "DecorationFocus": FOCUS, "DecorationHover": TEXT_DIM}
    lines.append("[Colors:Header][Inactive]")
    lines.append("BackgroundNormal=" + ','.join(map(str, HOVER)))
    lines.append("BackgroundAlternate=" + ','.join(map(str, HEADER)))
    lines.extend(key + '=' + ','.join(map(str, value)) for key, value in header_fg.items())
    lines.append("")
    lines.extend(["[ColorEffects:Disabled]", "Enable=true", "Color=29,29,29",
                  "ColorAmount=0.1", "ColorEffect=0", "ContrastAmount=0.55",
                  "ContrastEffect=1", "IntensityAmount=0", "IntensityEffect=0", ""])
    lines.extend(["[ColorEffects:Inactive]", "ChangeSelectionColor=true",
                  "Color=" + faint, "ColorAmount=0.025", "ColorEffect=2",
                  "ContrastAmount=0.1", "ContrastEffect=2", "Enable=false",
                  "IntensityAmount=0", "IntensityEffect=0", ""])
    lines.extend(["[WM]",
                  "activeBackground=" + ','.join(map(str, BUTTON)),
                  "activeBlend=" + ','.join(map(str, TEXT)),
                  "activeForeground=" + ','.join(map(str, TEXT)),
                  "inactiveBackground=" + ','.join(map(str, PANEL)),
                  "inactiveBlend=" + faint,
                  "inactiveForeground=" + faint, ""])
    return "\n".join(lines)


def apply_palette(rc, profile, enabled=True, original_value=None):
    import io
    from patcher import write_text_atomic
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    parser.read(rc, encoding="utf-8")
    current = parser.get("UiSettings", "ColorScheme", fallback=None)
    if enabled:
        write_text_atomic(scheme_path(profile), scheme_text())
        # Remove superseded dev scheme files so KDE shows one entry.
        for stale in (previous_scheme_path(profile), legacy_scheme_path(profile)):
            stale.unlink(missing_ok=True)
        if not parser.has_section("UiSettings"):
            parser.add_section("UiSettings")
        parser.set("UiSettings", "ColorScheme", SCHEME_NAME)
    elif current in MANAGED_SCHEME_NAMES:
        if original_value is None or original_value in MANAGED_SCHEME_NAMES:
            parser.remove_option("UiSettings", "ColorScheme")
        else:
            parser.set("UiSettings", "ColorScheme", original_value)
    else:
        return
    stream = io.StringIO()
    parser.write(stream)
    write_text_atomic(Path(rc), stream.getvalue())

# ---- Native binary-level skin: icon theme, widget style plugin, UI font ----
# These surfaces are not reachable from kdenliverc. Kdenlive applies them via
# KIconTheme::initTheme() (main.cpp) and KStyleManager::initStyle(), both of
# which read the shared KDE config file ``kdeglobals`` sitting next to
# kdenliverc. Managed exactly like the color scheme: pre-patch user values
# (from the launcher baseline snapshot) are never overwritten, deselect
# restores them, unpatch removes installed files.

ICON_THEME_NAME = "kremiere"
STYLE_PLUGIN_NAME = "kremiere"
STYLE_Dll = "kremiere.dll"
QT_REQUIRED_VERSION = "6.12.0"
FONT_FILE = "SourceSans3-Regular.ttf"
FONT_FAMILY = "Source Sans 3"
_BREEZE_THEME_NAMES = (None, "breeze", "breeze-dark", ICON_THEME_NAME)


def kdeglobals_path(profile):
    return Path(profile["rc"]).resolve().parent / "kdeglobals"


def icon_theme_dir(profile):
    return Path(profile["data"]).resolve().parent / "icons" / ICON_THEME_NAME


def _assets_dir():
    import sys
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "assets"


def _kdeglobals_parser(path):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    path = Path(path)
    if path.is_file():
        parser.read(path, encoding="utf-8")
    return parser


def _write_kdeglobals(profile, section, key, value):
    import io
    from patcher import write_text_atomic
    path = kdeglobals_path(profile)
    parser = _kdeglobals_parser(path)
    if value is None:
        if parser.has_option(section, key):
            parser.remove_option(section, key)
        else:
            return False
    else:
        if parser.get(section, key, fallback=None) == value:
            return False
        if not parser.has_section(section):
            parser.add_section(section)
        parser.set(section, key, value)
    stream = io.StringIO()
    parser.write(stream)
    write_text_atomic(path, stream.getvalue())
    return True


def _is_user_theme(value):
    return value is not None and value.lower() not in _BREEZE_THEME_NAMES


def write_icon_theme(profile):
    import shutil
    from patcher import write_text_atomic
    src = _assets_dir() / "icons"
    dst = icon_theme_dir(profile) / "actions" / "32"
    dst.mkdir(parents=True, exist_ok=True)
    for svg in sorted(src.glob("*.svg")):
        write_text_atomic(dst / svg.name, svg.read_text(encoding="utf-8"))
    write_text_atomic(icon_theme_dir(profile) / "index.theme",
                      "[Icon Theme]\n"
                      "Name=Kremiere Premiere\n"
                      "Comment=Premiere-style workflow icons (Adobe Spectrum, Apache-2.0) inheriting Breeze Dark\n"
                      "Inherits=breeze-dark\n"
                      "Directories=actions/32\n\n"
                      "[actions/32]\nSize=32\nType=Scalable\nMinSize=16\nMaxSize=64\n")
    return dst


def apply_icon_theme(profile, enabled=True, original_value=None):
    import shutil
    current = _kdeglobals_parser(kdeglobals_path(profile)).get("Icons", "Theme", fallback=None)
    if enabled:
        if _is_user_theme(current):
            return "skipped-user-theme"
        write_icon_theme(profile)
        _write_kdeglobals(profile, "Icons", "Theme", ICON_THEME_NAME)
        return "applied"
    if current is not None and current.lower() == ICON_THEME_NAME:
        restore = original_value if (original_value is not None and original_value.lower() not in _BREEZE_THEME_NAMES) else None
        _write_kdeglobals(profile, "Icons", "Theme", restore)
        shutil.rmtree(icon_theme_dir(profile), ignore_errors=True)
        return "restored"
    return "noop"


def _qt_file_version(dll):
    import sys
    if sys.platform != "win32":
        return None
    import ctypes
    version = ctypes.windll.version
    size = version.GetFileVersionInfoSizeW(str(dll), None)
    if not size:
        return None
    buf = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(str(dll), 0, size, buf):
        return None
    ver = ctypes.c_void_p()
    length = ctypes.c_uint()
    ok = version.VerQueryValueW(buf, "\\", ctypes.byref(ver), ctypes.byref(length))
    if not ok or not length.value >= 12:
        return None
    import struct
    fixed = struct.unpack_from("=13I", ctypes.string_at(ver.value, 52))
    ms, ls = fixed[2], fixed[3]
    return ".".join(map(str, (ms >> 16, ms % 65536, ls >> 16, ls % 65536)))


def _file_sha256(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _has_itanium_exports(dll):
    try:
        return b"_ZN7QObject" in Path(dll).read_bytes()
    except OSError:
        return False


def _plugin_candidates(profile, exe):
    data = Path(profile["data"]).resolve()
    candidates = [data / "styles" / STYLE_Dll]
    if exe is not None:
        candidates.insert(0, Path(exe).resolve().parent / "styles" / STYLE_Dll)
    return candidates


def install_style_plugin(profile, exe, enabled=True, original_style=None):
    """Install the Kremiere widget-style plugin and select it in kdeglobals.

    Returns a JSON-safe status dict for the launcher record. The plugin is
    built with MinGW against Qt 6.12.0 (Kdenlive Windows Qt is a MinGW/
    Itanium-ABI build; an MSVC-built plugin cannot load there). A target
    install whose Qt6Core reports any other version, or lacks Itanium
    exports, is skipped, never half-patched.
    """
    result = {"status": "noop", "qt_version": None, "plugin_path": None, "in_install_styles": False}
    src = _assets_dir() / "native" / STYLE_Dll
    if enabled:
        qtver = _qt_file_version(Path(exe).resolve().parent / "Qt6Core.dll") if exe else None
        result["qt_version"] = qtver
        base = ".".join(qtver.split(".")[:3]) if qtver else None
        if base != QT_REQUIRED_VERSION:
            result["status"] = "skipped-qt-version"
            return result
        qt_dll = Path(exe).resolve().parent / "Qt6Core.dll"
        if qt_dll.is_file() and not _has_itanium_exports(qt_dll):
            result["status"] = "skipped-qt-abi"
            return result
        if not src.is_file():
            result["status"] = "skipped-plugin-missing"
            return result
        payload = src.read_bytes()
        placed = None
        for cand in _plugin_candidates(profile, exe):
            try:
                cand.parent.mkdir(parents=True, exist_ok=True)
                tmp = cand.with_suffix(".tmp-kremiere")
                tmp.write_bytes(payload)
                tmp.replace(cand)
                placed = cand
                break
            except OSError:
                continue
        if placed is None:
            result["status"] = "skipped-not-writable"
            return result
        result["plugin_path"] = str(placed)
        result["in_install_styles"] = exe is not None and placed == _plugin_candidates(profile, exe)[0]
        current = _kdeglobals_parser(kdeglobals_path(profile)).get("KDE", "widgetStyle", fallback=None)
        if current is not None and current.lower() not in _BREEZE_THEME_NAMES:
            result["status"] = "applied-plugin-user-style-kept"
            return result
        _write_kdeglobals(profile, "KDE", "widgetStyle", STYLE_PLUGIN_NAME)
        result["status"] = "applied"
        return result
    current = _kdeglobals_parser(kdeglobals_path(profile)).get("KDE", "widgetStyle", fallback=None)
    if current is not None and current.lower() == STYLE_PLUGIN_NAME:
        restore = original_style if (original_style is not None and original_style.lower() not in _BREEZE_THEME_NAMES) else None
        _write_kdeglobals(profile, "KDE", "widgetStyle", restore)
        result["status"] = "restored"
    src_hash = _file_sha256(src) if src.is_file() else None
    for cand in _plugin_candidates(profile, exe):
        if cand.is_file() and (src_hash is None or _file_sha256(cand) == src_hash):
            cand.unlink(missing_ok=True)
    return result


def _bundled_font_bytes():
    import base64
    encoded = _assets_dir() / "fonts" / "SourceSans3-Regular.ttf.b64"
    if not encoded.is_file():
        return None
    return base64.b64decode(encoded.read_text(encoding="ascii"), validate=True)


def _font_target_path():
    import os
    import sys
    if sys.platform == "win32":
        root = os.environ.get("LOCALAPPDATA")
        base = Path(root) if root else Path.home() / "AppData" / "Local"
        return base / "Microsoft" / "Windows" / "Fonts" / FONT_FILE
    return Path.home() / ".local" / "share" / "fonts" / FONT_FILE


def _set_user_font_registration(filename):
    import winreg
    key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Fonts", 0, winreg.KEY_SET_VALUE)
    try:
        winreg.SetValueEx(key, FONT_FAMILY + " (TrueType)", 0, winreg.REG_SZ, filename)
    finally:
        winreg.CloseKey(key)


def _remove_user_font_registration(filename):
    import winreg
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Fonts", 0, winreg.KEY_SET_VALUE)
    except FileNotFoundError:
        return
    try:
        try:
            current = winreg.QueryValueEx(key, FONT_FAMILY + " (TrueType)")[0]
        except FileNotFoundError:
            current = None
        if current == filename:
            winreg.DeleteValue(key, FONT_FAMILY + " (TrueType)")
    finally:
        winreg.CloseKey(key)


def install_font(enabled=True):
    """Install/remove the bundled Source Sans 3 as a per-user font.

    The style plugin sets this family as the Kdenlive application font;
    the font must be visible to the Kdenlive process, hence a real
    per-user install (never a system-wide one). Removal only deletes
    the file when its bytes match the bundled font exactly.
    """
    import subprocess
    import sys
    raw = _bundled_font_bytes()
    if raw is None:
        return "skipped-font-missing"
    target = _font_target_path()
    if enabled:
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file() or target.read_bytes() != raw:
            target.write_bytes(raw)
        if sys.platform == "win32":
            _set_user_font_registration(FONT_FILE)
        elif sys.platform.startswith("linux"):
            import shutil
            if shutil.which("fc-cache"):
                try:
                    subprocess.run(["fc-cache", "-f", str(target.parent)], timeout=30, capture_output=True)
                except (OSError, subprocess.SubprocessError):
                    pass
        return "installed"
    if target.is_file() and _file_sha256(target) == _file_sha256_bytes(raw):
        target.unlink(missing_ok=True)
        if sys.platform == "win32":
            _remove_user_font_registration(FONT_FILE)
        return "removed"
    return "noop"


def _file_sha256_bytes(raw):
    import hashlib
    return hashlib.sha256(raw).hexdigest()


def cleanup_native(profile, active=None):
    """Remove files install_style_plugin/install_font/apply_icon_theme placed."""
    import shutil
    shutil.rmtree(icon_theme_dir(profile), ignore_errors=True)
    active = active or {}
    style = active.get("native_style") or {}
    recorded = style.get("plugin_path")
    candidates = list(_plugin_candidates(profile, None))
    if recorded:
        candidates.append(Path(recorded))
    src = _assets_dir() / "native" / STYLE_Dll
    src_hash = _file_sha256(src) if src.is_file() else None
    for cand in dict.fromkeys(candidates):
        if cand.is_file() and (src_hash is None or _file_sha256(cand) == src_hash):
            cand.unlink(missing_ok=True)
    if str(active.get("native_font", "")).startswith("installed"):
        install_font(False)
    return "cleaned"
