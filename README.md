# KREMIERE

A Python-based patcher to restructure and skin Kdenlive to match Adobe Premiere Pro's menus, workspace layouts, keyboard shortcuts, and theme.

## Overview

KREMIERE transforms Kdenlive's user interface and workflow to resemble Adobe Premiere Pro, enabling users to leverage their existing Premiere Pro skills and muscle memory.

### Features

- **Menu Restructuring**: Aligns Kdenlive's menus with Premiere Pro's structure via KXMLGUI overrides.
- **Keyboard Shortcuts**: Modifies shortcuts.xml to include Premiere Pro naming conventions.
- **Workspace Layouts**: Creates Premiere Pro-inspired workspace layout configurations.
- **Theme Skins**: Applies KXMLGUI theme overlays resembling Premiere Pro's dark theme.
- **Idempotent Patching**: Safely applies patches with backup and rollback capabilities.

## Installation

### Prerequisites

- Python 3.13
- Kdenlive installed

### Setup

1. Clone this repository:
   ```bash
   git clone https://github.com/rufl/KREMIERE.git
   ```

2. Navigate to the project directory:
   ```bash
   cd KREMIERE
   ```

3. Run the patcher (first time):
   ```bash
   python3 patcher.py detect
   python3 patcher.py backup
   python3 patcher.py apply
   ```

## Usage

### Detect Configuration

Detects the location of Kdenlive's configuration files:
```bash
python3 patcher.py detect
```

### Backup Configuration

Creates a backup of your current Kdenlive configuration:
```bash
python3 patcher.py backup
```

### Apply Patches

Applies the KREMIERE patches to your Kdenlive configuration:
```bash
python3 patcher.py apply
```

### Verify Patches

Verifies that the patches have been applied correctly:
```bash
python3 patcher.py verify
```

### Rollback Changes

Reverts to the backed-up configuration:
```bash
python3 patcher.py rollback
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Contributing

Contributions are welcome! Please open an issue or submit a pull request for any improvements or bug fixes.

## Acknowledgments

- Kdenlive for providing a powerful open-source video editor.
- Adobe Premiere Pro for inspiration and reference.