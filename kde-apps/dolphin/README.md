# Dolphin 26.12.0 validation notes

The titlebar-tabs implementation is split into two patches:

- `files/dolphin-tabs-in-titlebar-26.12.patch` contains the titlebar, tab,
  surface, corner, and theme integration.
- `files/dolphin-info-dock-no-baloo-26.12.patch` contains the independent
  Information dock lifecycle correction and its regression test. This patch
  is kept separate for possible upstream submission.

The Information dock is now constructed only when Dolphin is built with
Baloo support. Without Baloo, creating the dock left an unregistered visible
child over the top-left caption controls. The separate patch preserves the
Baloo-enabled F11 action, visibility toggling, and saved dock-state handling.

## Optional Kvantum integration

Dolphin checks for Kvantum's optional
`Kvantum.ManageBlurRegionSupported` runtime capability before asking the style
to leave rounded blur-region ownership to Dolphin. It reads the active theme's
translucency and blur preferences. Unsupported or unmodified Kvantum builds
continue through Kvantum's own blur path. In that case Dolphin avoids placing a
rounded cutout over Kvantum's full-window blur region, so blur remains
style-managed but this patch cannot guarantee rounded custom corners for a
translucent, blur-enabled Kvantum theme. Rounded corner alpha remains available
for opaque Kvantum themes. Breeze, Oxygen, other Qt styles, and installations
without Kvantum use native style and palette behaviour.

The Dolphin ebuild declares both `frost` and `kvantum` without `+` prefixes,
so they are default-off. `kvantum` requires `x11-themes/kvantum` with
`blur-owner` and `kde` enabled. This provides application-managed rounded blur
for supported translucent Kvantum themes; it does not install Frost assets or
select Frost. With `kvantum` off and `frost` off, Dolphin has no Kvantum or
Frost dependency. Opaque themes keep an opaque interior and do not receive
forced blur or translucency. The custom titlebar can be disabled to retain
Dolphin's standard interface.

The separate `frost` USE flag is also default-off. It selects Frost locally
during startup and depends on `frost-theme[kvantum]`; Frost in turn requires
Kvantum with `blur-owner`, `frost-theme`, and `kde` enabled. Thus `frost` alone
pulls in Frost assets and enhanced Kvantum even though Dolphin's separate
`kvantum` flag remains off. Enabling both flags combines local Frost selection
with the generic Kvantum integration. To opt out for one launch or request an
exact variant:

```bash
FROST_KVANTUM_THEME=system dolphin
```

Close existing Dolphin windows before running the command so the request is
handled by a newly started process.

Use `FROST_KVANTUM_THEME=FrostLight` or `FrostDark` for an exact variant. The
startup code selects the style before `QApplication` style initialization and
restores the prior environment before child processes start. A manual
Kvantum `[Applications]` assignment keeps priority over the automatic Frost
default. Dolphin reads the active theme during startup; restart Dolphin after
changing the KDE scheme, Qt style, window decoration, or Kvantum selection.
With `frost` off, no Frost dependency is added, although the separate
`kvantum` flag may still request enhanced Kvantum support.

User-local Kvantum theme files take precedence over installed files. For
example, `~/.config/Kvantum/Frost/` (or `$XDG_CONFIG_HOME/Kvantum/Frost/`)
overrides `/usr/share/Kvantum/Frost/`; check for an older local copy when a
package theme update does not appear. After rebuilding Kvantum, log out of
Plasma and back in, then restart Kvantum Manager and affected Qt applications.

Preview ordinary-style installation with:

```bash
emerge -pv kde-apps/dolphin::gentoo-custom
```

Preview enhanced Kvantum integration with:

```bash
emerge -pv 'kde-apps/dolphin::gentoo-custom[kvantum]'
```

To install the enhanced path, enable `kvantum` for
`kde-apps/dolphin::gentoo-custom` in `/etc/portage/package.use` and emerge the
atom above. The ebuild keeps the capability check at runtime, so other styles
still use native behaviour.

## Regression coverage

The Dolphin main-window test target includes checks for:

- Left-aligned single- and multi-tab layouts, overflow, tab synchronization,
  reordering, closing, and corner geometry.
- Standard Dolphin toolbar and native tab behaviour when titlebar tabs are
  disabled.
- Theme-appropriate titlebar palette and icon selection at application startup.
- Conditional Information dock construction, plus the Baloo F11 and saved
  dock-state lifecycle.

The unified candidate, including decoration-aware caption rendering, passed
Wayland regression checks with Frost Dark, Frost Light, Breeze Light, Breeze
Dark, Oxygen Light, Oxygen Dark, and opaque Kvantum. Dolphin reads these
selections at startup, so restart it after each theme change. Native titlebar
and multi-tab checks are represented in the automated main-window test target.
When a supported Aurorae decoration is active, its theme configuration is
watched directly, so button metrics refresh after edits or atomic replacement
without restarting Dolphin. Aurorae's relative `auroraerc` button-size
settings continue to use KConfigWatcher.

## Installed-package regression checklist

After installing or rebuilding the targeted packages, restart Plasma after a
Kvantum rebuild, then restart Dolphin. Verify the following on Wayland:

1. With the paired `Frost` Kvantum theme selected, switch between Frost Light
   and Frost Dark and restart Dolphin. Check that the matching variant loads,
   the Places sidebar has its 8% translucent tint, and blur and rounded corners
   remain intact. Confirm the original Frost Aurorae buttons and Qogir Teal
   icons are present.
2. Open and close tabs, reorder tabs, overflow the titlebar, detach a tab,
   open a new window, then maximize, restore, resize, and move the window.
   Check the titlebar geometry, controls, blur, and corners throughout.
3. Select Breeze Light, Breeze Dark, Oxygen Light, Oxygen Dark, and an opaque
   Kvantum theme in turn, restarting Dolphin after each selection. Check native
   colours and caption behavior, opaque interiors where appropriate, and no
   Frost-specific tint or blur forced onto opaque styles.
4. Disable titlebar tabs and verify Dolphin returns to its standard native
   toolbar and tab layout.
5. With Dolphin's `frost` USE flag enabled, launch with
   `FROST_KVANTUM_THEME=system` and verify the current standard KDE style, such
   as Breeze, is used without changing global configuration. Also test an
   explicit `FrostLight` or `FrostDark` process-local selection, restarting
   Dolphin between theme choices.
6. Select the original Qogir blue icon theme and then `Qogir-Teal`; verify
   both remain independently selectable.

To confirm which Kvantum plugin is loaded during a diagnostic launch, set
`QT_DEBUG_PLUGINS=1` for that launch and check that the plugin path is the
installed overlay plugin. Run the appearance tests without plugin tracing.

## Remaining verification

The current isolated build environment does not provide the Baloo development
packages, so `HAVE_BALOO=1` compilation has not yet been verified. The
Baloo-enabled branch retains the existing Information panel setup and has a
regression test for F11 toggling and `QMainWindow::saveState()`/
`restoreState()`. Complete a Baloo-enabled Dolphin build and run
`dolphinmainwindowtest` in an environment with Baloo before treating that
configuration as build-verified. The Gentoo ebuild continues to skip this test
target in its full test run because it is already listed as hanging upstream.

## Rollback

Before upgrading, record the installed Dolphin version and review the exact
Portage plan. To return to the recorded version, emerge that exact version
again, for example:

```bash
sudo emerge -av '=kde-apps/dolphin-<previous-version>::gentoo-custom'
```

If enhanced Kvantum support was enabled, edit or move aside
`/etc/portage/package.use/gentoo-custom-frost`, then rebuild Dolphin without
the `kvantum` flag:

```bash
sudo emerge -av --changed-use kde-apps/dolphin::gentoo-custom
```

Then check `sudo emerge -pv --depclean x11-themes/kvantum`. Only proceed with
depclean if Portage shows that no other installed package needs Kvantum.
