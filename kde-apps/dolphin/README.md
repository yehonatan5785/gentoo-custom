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

The `kvantum` USE flag is off by default. When enabled, it requires
`x11-themes/kvantum` with both `blur-owner` and `kde` enabled. The first selects
the application-managed blur contract; the second builds the KDE/KWindowEffects
integration used by the validated Wayland setup. Portage therefore cannot
satisfy the dependency with unmodified upstream Kvantum or a no-KDE build. With
the flag off, there is no Kvantum dependency. Frost is never a package
dependency. Opaque themes may use an alpha-capable top-level surface for the
four corner cutouts, while keeping the interior opaque and requesting no blur.
No translucent theme surface or blur is forced onto those themes. The custom
titlebar can be disabled to retain Dolphin's standard interface.

Preview ordinary-style installation with:

```bash
emerge -pv '=kde-apps/dolphin-26.12.0::gentoo-custom'
```

Preview enhanced Kvantum integration with:

```bash
emerge -pv '=kde-apps/dolphin-26.12.0::gentoo-custom[kvantum]'
```

To install the enhanced path, enable the flag for this Dolphin version in
`/etc/portage/package.use` and emerge the atom above. The ebuild keeps the
capability check at runtime, so other styles still use native behaviour.

## Regression coverage

The Dolphin main-window test target includes checks for:

- Left-aligned single- and multi-tab layouts, overflow, tab synchronization,
  reordering, closing, and corner geometry.
- Standard Dolphin toolbar and native tab behaviour when titlebar tabs are
  disabled.
- Titlebar surface palette refresh after application palette and style-change
  events.
- Conditional Information dock construction, plus the Baloo F11 and saved
  dock-state lifecycle.

The current unified candidate, including decoration-aware caption rendering,
has passed live Wayland regression checks with FrostDark, FrostLight, Breeze
Light, Breeze Dark, Oxygen Light, Oxygen Dark, and opaque Kvantum. The
upstream-Kvantum fallback result was previously verified against configuration
3; this candidate's capability-aware fallback remains separately documented
above for live confirmation. Native-titlebar and multi-tab checks are
represented in the automated main-window test target.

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

If enhanced Kvantum support was enabled, remove the `kvantum` entry from its
`package.use` file and rebuild Dolphin without that flag:

```bash
sudo emerge -av --changed-use '=kde-apps/dolphin-26.12.0::gentoo-custom'
```

Then check `sudo emerge -pv --depclean x11-themes/kvantum`. Only proceed with
depclean if Portage shows that no other installed package needs Kvantum.
