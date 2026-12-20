> Historical reference for the previous release. Examples and commands may no longer apply. Follow the [current guide](../README.md) for installation.

# Editor Theming Guide

A comprehensive guide to theming Cursor and Antigravity within the cosmikase ecosystem, covering both automated theme switching and manual configuration.

## Table of Contents

- [Cosmikase Theme System Overview](#cosmikase-theme-system-overview)
- [Cursor Theming](#cursor-theming)
- [Antigravity Theming](#antigravity-theming)
- [Adding a New Theme](#adding-a-new-theme)
- [Manual Cursor Configuration](#manual-cursor-configuration)
- [Troubleshooting](#troubleshooting)
- [References](#references)

---

## Cosmikase Theme System Overview

The cosmikase system provides unified theming across multiple applications with a single command. When you run `cosmikase-theme`, it updates configurations for COSMIC desktop, terminals (cosmic-term and Ghostty), Cursor, Antigravity, and other tools simultaneously.

### How Theme Switching Works

```bash
cosmikase-theme <theme-name>
```

This command:
1. Updates `~/.config/chezmoi/chezmoi.toml` with the new theme name (via `cosmikase-chezmoi`)
2. Runs `chezmoi apply --force`, which regenerates templated config files and re-points the
   `~/.local/share/cosmikase/current` symlink at the active theme
3. The `run_onchange_after_10-setup-theme` hook fires (because the theme changed) and applies
   the live theme: COSMIC desktop, terminals, and editor settings (via `cosmikase-theme-cursor`)

### Theme Directory Structure

Each theme lives in `themes/<name>/` with application-specific files:

```
themes/catppuccin/
├── antigravity.conf    # Antigravity color palette
├── cursor.json         # Cursor/VS Code color metadata (source of truth for editors)
├── ghostty.conf        # Ghostty terminal colors
├── cosmic-term.ron     # cosmic-term colors
├── cosmic.ron          # COSMIC desktop theme
├── btop.theme          # btop system monitor
└── ...
```

The theme scripts copy these curated per-app files into place directly; there is no
intermediate palette layer to keep in sync.

### How Editor Theming Is Applied

There is no chezmoi template for editor `settings.json`. `bin/cosmikase-theme-cursor` is the
**sole writer** of editor theme settings (item 4.1): it reads the active theme's `cursor.json`
and merges `workbench.colorTheme`, the preferred dark/light themes, `colorCustomizations`, and
`tokenColorCustomizations` into each editor's existing `User/settings.json`, preserving every
other key (including edits made in the GUI). It runs automatically from the
`run_onchange_after_10-setup-theme` hook on a theme switch, and is seeded on bootstrap by
`run_onchange_after_30-editor-extensions`.

The one surviving chezmoi template here is Antigravity's `config.toml`, which is
theme-independent — it points at the active theme through the `~/.local/share/cosmikase/current`
symlink (re-pointed on every switch) rather than baking a per-theme path:

| Template | Destination | Purpose |
|----------|-------------|---------|
| `antigravity/config.toml.tmpl` | `~/.config/antigravity/config.toml` | Points `[theme] file` at `current/antigravity.conf` |

---

## Cursor Theming

Cursor is a VS Code fork, so it uses VS Code's theming system with `workbench.colorTheme` in settings.

### Hybrid Theming Approach

Cosmikase uses a hybrid approach for Cursor theming:

1.  **Extension-Based (12 themes)**: Uses established VS Code theme extensions for high-fidelity syntax highlighting.
2.  **Custom Dotfile (5 themes)**: Uses pure dotfile definitions for themes without good extension matches (e.g., COSMIC themes).
3.  **UI Consistency Layer**: Applies `workbench.colorCustomizations` to all themes to ensure the sidebar, activity bar, and terminal background match the cosmikase palette exactly.

### How Cosmikase Themes Cursor

`bin/cosmikase-theme-cursor` reads configuration from each theme's `cursor.json` and merges it into the editor's `User/settings.json`.

```json
{
  "colorTheme": "Tokyo Night",
  "extension": "enkia.tokyo-night",
  "colors": {
    "background": "#1a1b26",
    "sidebar": "#16161e",
    "terminal": "#1a1b26"
  }
}
```

For custom themes, `tokenColors` are embedded directly in `cursor.json` to provide full syntax highlighting without an extension.

### Theme-to-Extension Mapping

| Cosmikase Theme | VS Code Theme Extension |
|---------------|------------------------|
| `catppuccin` | Catppuccin Mocha |
| `catppuccin-latte` | Catppuccin Latte |
| `nord` | Nord |
| `tokyo-night` | Tokyo Night |
| `gruvbox` | Gruvbox Dark Hard |
| `everforest` | Everforest Dark |
| `kanagawa` | Kanagawa |
| `rose-pine` | Rosé Pine Dawn |
| `flexoki-light` | Flexoki Light |
| `hackerman` | SynthWave '84 |
| `matte-black` | Abyss |
| `ethereal` | One Dark Pro |
| `ristretto` | Monokai Pro |
| `pop-default` | Pop Dark |

### Installing Required Extensions

Theme extensions must be installed for themes to display correctly:

```bash
# Install all extensions from the managed list
cosmikase-cursor-extensions install

# Or install a specific theme extension
cursor --install-extension catppuccin.catppuccin-vsc
```

The extension list is managed in `~/.config/Cursor/extensions.txt`.

### After Theme Switch

When you run `cosmikase-theme`, Cursor needs a window reload:

1. Press `Ctrl+Shift+P` (or `Cmd+Shift+P` on macOS)
2. Type "reload"
3. Select **"Developer: Reload Window"**

---

## Antigravity Theming

Antigravity is an AI-powered terminal tool. It reads its theme configuration from a TOML file that points to a color palette.

### Configuration Location

```
~/.config/antigravity/config.toml
```

### Template Structure

The chezmoi template (`chezmoi/dot_config/antigravity/config.toml.tmpl`) is theme-independent:
it points at the active theme through the `current` symlink, so it never re-renders per theme.

```toml
# Antigravity configuration
[theme]
file = "~/.local/share/cosmikase/current/antigravity.conf"
```

### Theme File Format

Each theme provides `antigravity.conf` with key-value color definitions:

```conf
# Catppuccin palette
background=#1e1e2e
foreground=#cdd6f4
accent=#89b4fa
warning=#f9e2af
error=#f38ba8
```

Available color keys:
- `background` — main background color
- `foreground` — primary text color
- `accent` — highlight/accent color
- `warning` — warning indicator color
- `error` — error indicator color

### Verifying Theme Application

Check that the config points to your theme:

```bash
cat ~/.config/antigravity/config.toml
```

Should show the path to your active theme's `antigravity.conf`.

---

## Adding a New Theme

To add a new theme to the cosmikase system:

### 1. Create Theme Directory

```bash
mkdir -p themes/my-new-theme
```

### 2. Create Required Files

**`themes/my-new-theme/cursor.json`**:

```json
{
  "colorTheme": "Default Dark Modern",
  "extension": null,
  "colors": {
    "background": "#1a1b26",
    "foreground": "#c0caf5",
    "accent": "#7aa2f7",
    "sidebar": "#16161e",
    "terminal": "#1a1b26"
  },
  "tokenColors": [
    {
      "scope": "comment",
      "settings": { "foreground": "#565f89", "fontStyle": "italic" }
    }
  ]
}
```

> **Tip**: Use `themes/_base/tokenColors.json` as a reference for a complete set of syntax highlighting rules.

**`themes/my-new-theme/antigravity.conf`**:

```conf
# My New Theme palette
background=#1a1b26
foreground=#c0caf5
accent=#7aa2f7
warning=#e0af68
error=#f7768e
```

### 3. Apply Theme

```bash
cosmikase-theme my-new-theme
```

The `run_onchange_after_10-setup-theme` hook reads your `cursor.json` (via `cosmikase-theme-cursor`) and applies the theme.

---

## Manual Cursor Configuration

For one-off theme changes or customization without modifying cosmikase templates.

### Quick Theme Change (Command Palette)

1. Open Cursor
2. Open Command Palette: `Ctrl+Shift+P` (Linux/Windows) or `Cmd+Shift+P` (macOS)
3. Type `theme`
4. Select **"Preferences: Color Theme"**
5. Use ↑/↓ to preview, press **Enter** to confirm

### Installing Themes from Extensions

1. Open Extensions: `Ctrl+Shift+X` or `View → Extensions`
2. Search for a theme (e.g., "Catppuccin")
3. Click **Install**
4. Open Command Palette → **"Preferences: Color Theme"** → select installed theme

### CLI Installation

```bash
cursor --install-extension diogomoretti.hexxa-theme
```

### Setting Theme in settings.json

For a persistent default (useful for syncing via dotfiles):

1. Open Command Palette
2. Run **"Preferences: Open User Settings (JSON)"**
3. Add or edit:

```jsonc
{
  "workbench.colorTheme": "Your Theme Name"
}
```

> **Note**: `settings.json` is owned by `cosmikase-theme-cursor`, not chezmoi — chezmoi no longer manages it. Your GUI/manual edits persist across `chezmoi apply`; only the theme keys (`workbench.colorTheme`, the preferred dark/light themes, `colorCustomizations`, and `tokenColorCustomizations`) are re-merged when you switch themes.

### Custom Color Overrides

Layer custom colors on top of any theme using `workbench.colorCustomizations`:

```jsonc
{
  "workbench.colorTheme": "Catppuccin Mocha",

  "workbench.colorCustomizations": {
    "editor.background": "#050608",
    "editor.foreground": "#E0E6F0",
    "terminal.background": "#050608",
    "terminal.foreground": "#C0CAD8",
    "activityBar.background": "#050608",
    "sideBar.background": "#050608"
  }
}
```

### Token (Syntax) Color Overrides

Override syntax highlighting colors:

```jsonc
{
  "editor.tokenColorCustomizations": {
    "comments": "#6B7280",
    "keywords": "#F97373"
  }
}
```

---

## Troubleshooting

### Cursor Theme Not Applying

**Symptom**: Theme name is set but colors don't change.

**Solutions**:
1. Reload the window: `Ctrl+Shift+P` → "Developer: Reload Window"
2. Verify the theme extension is installed: `View → Extensions` → search for theme name
3. Check the exact theme name matches in settings.json (case-sensitive)

### Cursor Shows Wrong Theme After cosmikase-theme

**Symptom**: You ran `cosmikase-theme` but Cursor still shows old theme.

**Solutions**:
1. Reload window in Cursor
2. Check chezmoi applied correctly: `chezmoi diff`
3. Verify settings.json was updated: `cat ~/.config/Cursor/User/settings.json`

### Theme Extension Not Found

**Symptom**: Settings reference a theme that doesn't exist.

**Solution**: Install the extension first:

```bash
# Check what's in the managed extension list
cat ~/.config/Cursor/extensions.txt

# Install all managed extensions
cosmikase-cursor-extensions install
```

### Antigravity Not Picking Up Theme

**Symptom**: Antigravity shows default/wrong colors.

**Solutions**:
1. Verify config exists: `cat ~/.config/antigravity/config.toml`
2. Check the theme file path is correct and file exists
3. Restart Antigravity to reload configuration

### Checking Current Theme Configuration

```bash
# View chezmoi data (active theme)
chezmoi data | grep theme

# View generated Cursor settings
cat ~/.config/Cursor/User/settings.json | grep colorTheme

# View Antigravity config
cat ~/.config/antigravity/config.toml
```

---

## References

1. [Cursor Themes Documentation](https://cursor.com/docs/configuration/themes) — Official Cursor theming docs
2. [Cursor Community Forum: Theme Colors](https://forum.cursor.com/t/can-i-change-the-theme-color-in-cursor/105) — Community discussion on theming
3. [Cursor Terminal Colors](https://forum.cursor.com/t/are-terminal-colors-themes-supported/71872) — Terminal color customization
4. [JetBrains Migration Guide](https://cursor.com/docs/configuration/migrations/jetbrains) — JetBrains-style themes in Cursor
5. [VS Code Color Theme Reference](https://code.visualstudio.com/docs/getstarted/themes) — Underlying theme system
6. [chezmoi Documentation](https://www.chezmoi.io/) — Dotfile manager used for templating





