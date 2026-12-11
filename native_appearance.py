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
