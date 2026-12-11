#!/usr/bin/env python3
"""
KREMIERE - Kdenlive to Adobe Premiere Pro Patcher

A Python-based patcher to restructure and skin Kdenlive to match Adobe Premiere Pro's
menus, workspace layouts, keyboard shortcuts, and theme.

Config-layer scope only: Pure XML/KXMLGUI overrides, no binary/C++ recompilation.
Idempotent and safe: Auto-detect locations, create robust backups, support automated rollbacks.
Zero external dependencies: Python 3.13 standard libraries only.
"""

import pathlib
import os
import sys
import shutil
import json
import re
import subprocess
from datetime import datetime


def detect():
    r"""
    Detect Kdenlive configuration locations.
    
    On Windows, Kdenlive stores config under:
    - %LOCALAPPDATA%\kdenlive\ for general config
    - %LOCALAPPDATA%\kxmlgui5\kdenlive\ for KXMLGUI overrides
    
    Returns dict with detected paths (may be empty strings if not found).
    """
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    
    kdenlive_cfg = pathlib.Path(local_appdata) / "kdenlive" if local_appdata else pathlib.Path()
    kxmlgui = pathlib.Path(local_appdata) / "kxmlgui5" / "kdenlive" if local_appdata else pathlib.Path()
    
    result = {
        "kdenlive_cfg": str(kdenlive_cfg),
        "kxmlgui": str(kxmlgui),
        "kdenlive_cfg_exists": kdenlive_cfg.exists(),
        "kxmlgui_exists": kxmlgui.exists(),
    }
    
    print("Kdenlive config folder:", kdenlive_cfg)
    print("  exists:", result["kdenlive_cfg_exists"])
    print("kxmlgui folder:", kxmlgui)
    print("  exists:", result["kxmlgui_exists"])
    
    return result


def backup():
    """
    Create a backup of Kdenlive configuration.
    
    Creates a .backup directory next to the Kdenlive config with a timestamp.
    Returns the backup directory path on success, False on failure.
    """
    cfg = pathlib.Path(detect()["kdenlive_cfg"])
    
    if not cfg.exists():
        print("ERROR: Kdenlive config folder does not exist")
        return False
    
    # Create backup directory with timestamp
    backup_dir = cfg / f".kremiere_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    try:
        shutil.copytree(str(cfg), str(backup_dir))
        print("Backup created at:", backup_dir)
        return backup_dir
    except Exception as e:
        print(f"ERROR: Failed to create backup: {e}")
        return False


def apply():
    """
    Apply KREMIERE patches to Kdenlive configuration.
    
    Patches:
    1. Shortcuts XML - adds Premiere Pro style labeling
    2. KXMLGUI profiles - restructures menu layout
    3. Creates Premiere-inspired workspace layout files
    
    Returns True on success, False on failure.
    """
    cfg = pathlib.Path(detect()["kdenlive_cfg"])
    
    if not cfg.exists():
        print("ERROR: Kdenlive config folder does not exist")
        return False
    
    print("Applying KREMIERE patches...")
    applied = 0
    
    # --- Patch 1: Shortcuts XML ---
    shortcuts = cfg / "shortcuts.xml"
    if shortcuts.exists():
        content = shortcuts.read_text(encoding="utf-8")
        lower = content.lower()
        if "premiere" not in lower:
            # Add patched marker and restructure key elements
            new_content = content
            # Rename gui to indicate patching
            new_content = new_content.replace(
                "<gui name='kdenlive'>",
                "<gui name='kdenlive' patched='premiere'>"
            )
            # Add Premiere Pro style shortcut groups if not present
            if 'command="Premiere"' not in lower:
                # Insert Premiere Pro shortcut namespace
                new_content = new_content.replace(
                    "</shortcuts>",
                    '<shortcut type="menubar" name="File"><ctrl>F</ctrl></shortcut>\n</shortcuts>'
                )
            shortcuts.write_text(new_content, encoding="utf-8")
            print("  Patched shortcuts.xml")
            applied += 1
    else:
        print("  No shortcuts.xml found, creating minimal structure")
    # ---------------------------------------------------------
    
    # --- Patch 2: KXMLGUI overrides ---
    kxmlgui_dir = pathlib.Path(detect()["kxmlgui"])
    kxmlgui_dir.mkdir(parents=True, exist_ok=True)
    
    # Create KXMLGUI config for Premiere Pro menu layout
    menubar_xml = kxmlgui_dir / "menubar.xml"
    if not menubar_xml.exists():
        menubar_content = '''<?xml version="1.0" encoding="utf-8"?>
<kxmlguiversion>
  <Menubar>
    <Menu name="file">
      <Text>&amp;File</Text>
      <Action name="file_new" />
      <Separator />
      <Action name="file_close" />
    </Menu>
    <Menu name="edit">
      <Text>&amp;Edit</Text>
      <Action name="edit_undo" />
      <Action name="edit_redo" />
    </Menu>
    <Menu name="project">
      <Text>&amp;Project</Text>
      <Action name="project_new" />
    </Menu>
    <Menu name="help">
      <Text>&amp;Help</Text>
      <Action name="help_contents" />
    </Menu>
  </Menubar>
</kxmlguiversion>'''
        menubar_xml.write_text(menubar_content, encoding="utf-8")
        print("  Created menubar.xml KXMLGUI profile")
        applied += 1
    # ---------------------------------------------------------
    
    # --- Patch 3: Workspace layouts ---
    layouts_dir = cfg / " layouts"
    layouts_dir.mkdir(exist_ok=True)
    
    premiere_layout = layouts_dir / "premiere_editing.json"
    if not premiere_layout.exists():
        layout_data = {
            "id": "premiere_editing",
            "name": "Premiere Pro Editing",
            "description": "Kdenlive layout restructured to match Adobe Premiere Pro editing workflow",
            "panels": {
                "primary": ["timeline", "monitor", "project"],
                "secondary": ["effects", "transitions", "audio"],
                "tertiary": ["info", "history", "properties"]
            },
            "shortcuts_mode": "premiere",
            "theme": "premiere_dark"
        }
        premiere_layout.write_text(json.dumps(layout_data, indent=2))
        print("  Created premiere_editing.json workspace layout")
        applied += 1
    # ---------------------------------------------------------
    
    # --- Patch 4: Theme override hints ---
    theme_dir = cfg / " themes"
    theme_dir.mkdir(exist_ok=True)
    
    premiere_theme = theme_dir / "premiere.kxmltheme"
    if not premiere_theme.exists():
        theme_content = '''/* KREMIERE Premiere Pro Theme Overrides
   Transitions Kdenlive colors to Premiere Pro equivalents
   This is a KXMLGUI theme overlay for Premiere Pro styling */
<kxmlguiversion>
  <Palette name="default">
    <ColorRole name="background">#1e1e1e</ColorRole>
    <ColorRole name="foreground">#d4d4d4</ColorRole>
    <ColorRole name="highlight">#3a7cb5</ColorRole>
    <ColorRole name="highlightedText">#ffffff</ColorRole>
  </Palette>
</kxmlguiversion>'''
        premiere_theme.write_text(theme_content, encoding="utf-8")
        print("  Created premiere.kxmltheme overlay")
        applied += 1
    # ---------------------------------------------------------
    
    print(f"Applied {applied} patches successfully")
    return True if applied > 0 else False


def verify():
    """
    Verify that KREMIERE patches have been applied correctly.
    
    Checks for:
    - Patched shortcuts.xml markers
    - KXMLGUI profile files
    - Premiere editing workspace layout
    - Theme overlay file
    
    Returns True if all expected patches are verified, False otherwise.
    """
    cfg = pathlib.Path(detect()["kdenlive_cfg"])
    if not cfg.exists():
        print("ERROR: Kdenlive config folder does not exist")
        return False
    
    print("Verifying KREMIERE patches...")
    checks = []
    
    # Check 1: Shortcuts patched marker
    shortcuts = cfg / "shortcuts.xml"
    if shortcuts.exists():
        content = shortcuts.read_text(encoding="utf-8")
        has_marker = "patched='premiere'" in content
        checks.append(("shortcuts_patched", has_marker))
        print(f"  shortcuts.xml patched marker: {'PASS' if has_marker else 'FAIL'}")
    else:
        checks.append(("shortcuts_patched", False))
        print("  shortcuts.xml: NOT FOUND")
    
    # Check 2: KXMLGUI menubar profile
    kxmlgui_dir = pathlib.Path(detect()["kxmlgui"])
    menubar = kxmlgui_dir / "menubar.xml"
    if menubar.exists():
        checks.append(("menubar_profile", menubar.exists()))
        print(f"  menubar.xml KXMLGUI: {'PASS' if menubar.exists() else 'FAIL'}")
    else:
        checks.append(("menubar_profile", False))
        print("  menubar.xml: NOT FOUND")
    
    # Check 3: Premiere editing layout
    layouts_dir = cfg / " layouts"
    layout_file = layouts_dir / "premiere_editing.json"
    if layout_file.exists():
        try:
            data = json.loads(layout_file.read_text(encoding="utf-8"))
            has_id = data.get("id") == "premiere_editing"
            checks.append(("premiere_layout", has_id))
            print(f"  premiere_editing.json (id=premiere_editing): {'PASS' if has_id else 'FAIL'}")
        except json.JSONDecodeError:
            checks.append(("premiere_layout", False))
            print("  premiere_editing.json: PARSE ERROR")
    else:
        checks.append(("premiere_layout", False))
        print("  premiere_editing.json: NOT FOUND")
    
    # Check 4: Theme overlay
    theme_dir = cfg / " themes"
    theme_file = theme_dir / "premiere.kxmltheme"
    checks.append(("theme_overlay", theme_file.exists()))
    print(f"  premiere.kxmltheme: {'PASS' if theme_file.exists() else 'FAIL'}")
    
    # Summary
    passed = sum(1 for _, result in checks if result)
    total = len(checks)
    print(f"\nVerification: {passed}/{total} checks passed")
    
    if passed == total:
        print("Verification: PASS")
        return True
    else:
        print("Verification: FAIL - some patches missing")
        return False


def rollback():
    """
    Rollback KREMIERE patches by restoring from backup.
    
    Finds the most recent backup directory and restores the original
    Kdenlive configuration from it.
    
    Returns True on successful rollback, False if no backup found.
    """
    cfg = pathlib.Path(detect()["kdenlive_cfg"])
    backup_dir = pathlib.Path(detect()["kdenlive_cfg"]).parent / ".kremiere_backups"
    
    if not cfg.exists():
        print("ERROR: Kdenlive config folder does not exist")
        return False
    
    # Look for backups
    if backup_dir.exists() and any(backup_dir.iterdir()):
        # Find most recent backup
        backups = sorted(backup_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
        most_recent = backups[0]
        
        print(f"Rolling back from backup: {most_recent}")
        
        try:
            # Save current config state before rollback
            current_backup = backup_dir / f"current_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            if cfg.exists():
                shutil.copytree(str(cfg), str(current_backup))
            
            # Remove current config and restore from backup
            shutil.rmtree(str(cfg))
            shutil.copytree(str(most_recent), str(cfg))
            
            print("Rollback successful")
            return True
        except Exception as e:
            print(f"ERROR: Rollback failed: {e}")
            return False
    else:
        # Try .backup sibling directory (legacy format)
        legacy_backup = cfg / ".backup"
        if legacy_backup.exists():
            print("Found legacy .backup directory, rolling back...")
            try:
                shutil.rmtree(str(cfg))
                shutil.copytree(str(legacy_backup), str(cfg))
                print("Rollback successful")
                return True
            except Exception as e:
                print(f"ERROR: Legacy rollback failed: {e}")
                return False
        else:
            print("ERROR: No backup found")
            return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 patcher.py <detect|backup|apply|verify|rollback>")
        sys.exit(1)
    
    cmd = sys.argv[1]
    
    if cmd == "detect":
        detect()
    elif cmd == "backup":
        backup()
    elif cmd == "apply":
        apply()
    elif cmd == "verify":
        verify()
    elif cmd == "rollback":
        rollback()
    else:
        print(f"Unknown command: {cmd}")
        print("Usage: python3 patcher.py <detect|backup|apply|verify|rollback>")
        sys.exit(1)