# Konsole 26.12.0

This package provides Konsole 26.12.0 with an optional experimental tabs-in-titlebar interface. The feature preserves Konsole's session-backed tabs and can be disabled to restore the traditional titlebar and toolbar.

## Experimental titlebar tabs

Enable the interface in **Configure Konsole → General → Window → Use experimental tabs in titlebar**, then restart Konsole.

The titlebar uses the same geometry as the customised Dolphin package: 40 px overall height, 7 px spacing above the tabs and 33 px visible tab height. The active tab has a rounded, borderless shape and connects to the terminal surface below. Inactive tabs remain transparent. Surface shading and tab foreground contrast come from the active terminal profile, not from a hard-coded Frost palette.

The titlebar follows terminal profile foreground/background colours, opacity, and background images. The menu bar uses the same profile surface when shown in experimental mode. Opaque profiles stay opaque. Profile changes refresh the titlebar foreground, surface and menu presentation.

Tab reordering, overflow and closing use Konsole's existing session-backed tab model. Dragging a tab onto the desktop creates another Konsole window, and dragging between windows in the same Konsole process transfers the existing tab and its live terminal sessions. Split views and their running commands, working directories and scrollback move with the tab. The insertion marker clears after a completed or cancelled drag.

Cross-process tab transfer is not supported. Terminal sessions and their PTY-backed views are owned by the source Konsole process; transferring them to another process would require a separate session-broker architecture. A desktop detachment creates a new window in the same process, so it does not have this limitation.

Caption buttons follow the selected KWin decoration where supported: Aurorae assets are used for Frost decorations, while Breeze and Oxygen use their decoration-specific rendering and metrics. Button placement and traditional titlebar mode remain available through Konsole's existing settings.
For Aurorae decorations, the selected theme's absolute configuration file is
watched directly and button metrics refresh on edits and atomic replacement.
The separate `auroraerc` button-size setting continues to refresh through
KConfigWatcher.

## USE flags and dependencies

Both package-specific flags are default-off in `konsole-26.12.0.ebuild`:

| USE flag | Default | Effect and dependency |
| --- | --- | --- |
| `frost` | off | Enables process-local Frost style selection and depends on `x11-themes/frost-theme[kvantum]`. That dependency installs the Frost Kvantum assets and enhanced Kvantum. |
| `kvantum` | off | Depends on `>=x11-themes/kvantum-1.1.9-r1[blur-owner,kde]` for application-managed rounded blur regions when Kvantum is active. |

With both flags disabled, Konsole has no Frost or Kvantum dependency. Breeze, Oxygen and other Qt styles remain supported without either package. Enhanced Kvantum is optional: Konsole detects its advertised blur-ownership capability at runtime and keeps the selected style as the blur owner when that capability is unavailable.

The `frost` integration is process-local and does not write KDE, Kvantum or XDG configuration. Its default paired `Frost` theme follows the effective KDE light/dark colour scheme when Konsole starts, while explicit Kvantum application assignments and explicitly selected themes remain available. Restart Konsole after changing the colour scheme. To temporarily use the normal system style in a build with `frost` enabled, launch:

```bash
FROST_KVANTUM_THEME=system konsole
```

The opt-out affects only that Konsole process. To select a particular Frost variant for one launch, use `FROST_KVANTUM_THEME=FrostLight` or `FROST_KVANTUM_THEME=FrostDark`. The selected Aurorae decoration remains a separate KWin setting.

## Install

Check the available package and planned USE flags:

```bash
emerge -pv '=kde-apps/konsole-26.12.0::gentoo-custom'
```

For the Frost integration and enhanced Kvantum blur ownership, add this package-specific entry to `/etc/portage/package.use/gentoo-custom-frost`:

```text
kde-apps/konsole::gentoo-custom frost kvantum
```

Then install the selected overlay build:

```bash
sudo emerge --ask --verbose --oneshot '=kde-apps/konsole-26.12.0::gentoo-custom'
```

For Breeze or Oxygen without Frost or Kvantum, leave both flags disabled and install the package normally. To request only enhanced Kvantum blur support, enable only `kvantum`; to activate Frost locally, enable `frost` (which pulls in its required enhanced Kvantum dependency).

Restart Konsole after changing the KDE colour scheme, application style, window decoration or Kvantum theme. Switching terminal profiles updates the titlebar surface and foreground without restarting Konsole.
