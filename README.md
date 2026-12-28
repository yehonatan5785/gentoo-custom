# gentoo-custom

An independent Gentoo Linux overlay featuring original desktop applications, customised KDE packages and desktop theming.

The overlay includes **Batchlark** and **Flashlark**, two applications developed in-house, alongside enhanced versions of KDE Dolphin and Konsole and the optional Frost theme collection.

## Original applications

### `app-misc/batchlark`

Batchlark is a graphical batch converter for documents, media and images, written in Python using PyQt6.

Features include:

- Batch conversion of multiple files through a single desktop interface.
- A custom frameless window with integrated window controls.
- Native KWin background blur integration on supported KDE Plasma configurations.

### `app-misc/flashlark`

Flashlark is a graphical USB image writer, written in Python using PySide6.

Features include:

- Writing disk images directly to USB storage devices.
- Byte-for-byte verification of the written image.
- Progress and status feedback during writing, flushing and verification.
- A custom frameless window with integrated window controls.

**Important:** Writing an image to a USB device overwrites its existing contents. Always verify the selected target device and back up any files you need before writing.

## Customised KDE applications

### `kde-apps/dolphin`

A customised version of KDE Dolphin with an optional **Tabs in Titlebar** interface.

Features include:

- Frameless window with tabs integrated alongside the window controls.
- Compact, adaptive tab widths that make better use of available titlebar space.
- An **All Tabs** dropdown for navigating large numbers of tabs without scroll arrows.
- Rounded window corners.
- Support for left-hand, right-hand and split window-button layouts.
- Theme-aware titlebar, tab and toolbar surfaces, translucency and blur.
- Integration with supported Aurorae decorations and native Breeze and Oxygen caption controls, with a neutral fallback for other decorations.
- A setting under **Configure Dolphin → Interface → Folders & Tabs** to return to Dolphin's traditional layout (restart required).

**Compatibility:** The custom titlebar was tested on Wayland with Frost Light and Dark, Breeze Light and Dark, Oxygen Light and Dark, and opaque Kvantum. Restart Dolphin after changing the KDE colour scheme, application style, window decoration, or Kvantum selection; style changes are applied at startup.

### `kde-apps/konsole`

A customised version of KDE Konsole with an optional **experimental tabs-in-titlebar** interface, designed to complement the customised Dolphin package.

Features include:

- A compact 32 px frameless titlebar integrating terminal tabs and window controls.
- Native Qt/Kvantum tab styling, including active-tab outlines and theme-aware hover effects.
- Compact tab widths with a dropdown for navigating large numbers of terminal tabs.
- Native tab dragging and reordering integrated with Konsole's existing tab-management mechanisms.
- Detachment of tabs into independent windows and transfer between windows within the same Konsole process, including drops into empty titlebar space.
- Preservation of existing terminal sessions during supported tab transfers.
- Support for Konsole's existing menu actions and keyboard shortcuts.
- A menu bar that appears below the custom titlebar when enabled.
- Integration with the active terminal's background rendering.
- Support for left-hand, right-hand and split window-button layouts.
- Preservation of the user's normal titlebar and toolbar preferences when switching modes.

The feature can be enabled under **Configure Konsole → General → Window** using **Use experimental tabs in titlebar**.

**Compatibility:** The experimental feature is disabled by default. Standard Konsole behaviour is retained unless the option is enabled. The implementation was developed for Konsole 26.12.0 and KDE Plasma 6.

Native tab dragging and dropping, including transfers into empty titlebar space, have been tested under KDE Plasma Wayland. The interface remains experimental and may require further testing with different themes, terminal profiles and window-management configurations.

## KDE theming

### `x11-themes/frost-theme`

Frost is an optional theme collection for KDE Plasma, available in coordinated dark and light variants.

The package includes:

- Aurorae window decorations: `FrostDark`, `FrostDarkLeft`, `FrostLight` and `FrostLightLeft`, including left-hand window-control variants.
- Kvantum styles: paired `Frost` plus explicit `FrostDark` and `FrostLight` choices when the package's `kvantum` USE flag is enabled.
- KDE colour schemes: `FrostDark.colors` and `FrostLight.colors`.

The themes are installed system-wide. Installation does not activate the themes or change existing KDE settings.

When the enhanced overlay Kvantum package is selected, choosing paired `Frost` resolves to the light or dark theme from the effective KDE colour scheme when an application starts. Explicit `FrostLight`, `FrostDark`, and other selected theme names remain unchanged. Restart Dolphin after changing the colour scheme or Kvantum theme.

Frost Light and Frost Dark retain translucent surfaces, blur, and the subtle 8% Places sidebar tint. The Qogir package retains the original blue variants and adds `Qogir-Teal`, `Qogir-Teal-Light`, and `Qogir-Teal-Dark` with LOSP teal accents and a matching Dolphin application icon.

User-local Kvantum files take precedence over installed files. For example, `~/.config/Kvantum/Frost/` (or `$XDG_CONFIG_HOME/Kvantum/Frost/`) overrides `/usr/share/Kvantum/Frost/`. Review any older local copy if an installed theme update does not appear.

## Add the overlay

You will need a working Gentoo installation, Git and Portage.

### Option A: `eselect repository`

Install the repository manager if necessary:

```bash
sudo emerge -av app-eselect/eselect-repository
```

Add and synchronise the overlay:

```bash
sudo eselect repository add gentoo-custom git https://github.com/yehonatan5785/gentoo-custom.git
sudo emaint sync -r gentoo-custom
```

### Option B: Manual Portage configuration

Alternatively, create `/etc/portage/repos.conf/gentoo-custom.conf`:

```ini
[gentoo-custom]
location = /var/db/repos/gentoo-custom
masters = gentoo
priority = 100
sync-type = git
sync-uri = https://github.com/yehonatan5785/gentoo-custom.git
auto-sync = yes
```

Then synchronise:

```bash
sudo emaint sync -r gentoo-custom
```

**Use either Option A or Option B, not both.**

## Install the original applications

Check the available package versions:

```bash
emerge -pv app-misc/batchlark::gentoo-custom
emerge -pv app-misc/flashlark::gentoo-custom
```

If Portage requests acceptance of an unstable keyword, review the proposed package-specific keyword changes before proceeding. Batchlark and Flashlark can be installed individually or together.

Install Batchlark:

```bash
sudo emerge -av app-misc/batchlark::gentoo-custom
```

Install Flashlark:

```bash
sudo emerge -av app-misc/flashlark::gentoo-custom
```

## Install customised Dolphin

Check the currently available versions:

```bash
emerge -pv kde-apps/dolphin::gentoo-custom
```

Some releases may carry the `~amd64` testing keyword. On a stable amd64 installation, accept that keyword **only for the chosen release** if Portage requests it.

For Dolphin 26.12.0, for example:

```bash
sudo mkdir -p /etc/portage/package.accept_keywords
printf '=kde-apps/dolphin-26.12.0::gentoo-custom ~amd64\n' | sudo tee /etc/portage/package.accept_keywords/dolphin-custom
```

Install from this repository:

```bash
sudo emerge -av kde-apps/dolphin::gentoo-custom
```

If you have previously installed a local Dolphin patch in `/etc/portage/patches/`, back it up **outside that directory** before emerging this ebuild; applying the same customisation twice will cause the build to fail.

After installation, exit any existing Dolphin daemon normally and relaunch Dolphin to load the new binary.

Enable **Tabs in Titlebar** from **Configure Dolphin → Interface → Folders & Tabs**, then restart Dolphin.

With Dolphin's `frost` USE flag enabled, close existing Dolphin windows before launching with `FROST_KVANTUM_THEME=system dolphin` to test a standard KDE style such as Breeze or Oxygen. This opts out of the process-local Frost request for that launch and does not change global settings. Use `FROST_KVANTUM_THEME=FrostLight` or `FrostDark` to request an explicit Frost variant. Restart Dolphin after changing the colour scheme, style, decoration or Kvantum theme.

## Install customised Konsole

Check the available version:

```bash
emerge -pv '=kde-apps/konsole-26.12.0::gentoo-custom'
```

If Portage requires the `~amd64` testing keyword on a stable amd64 installation:

```bash
sudo mkdir -p /etc/portage/package.accept_keywords
printf '=kde-apps/konsole-26.12.0::gentoo-custom ~amd64\n' | sudo tee /etc/portage/package.accept_keywords/konsole-custom
```

Install the customised package:

```bash
sudo emerge -av '=kde-apps/konsole-26.12.0::gentoo-custom'
```

If you have previously applied equivalent Konsole patches through `/etc/portage/patches/`, remove or relocate those patches before installing to avoid applying the same modifications twice.

After installation, close and reopen Konsole to load the installed binary.

Navigate to:

**Configure Konsole → General → Window**

Enable **Use experimental tabs in titlebar**.

The experimental interface is disabled by default. Disabling it restores Konsole's traditional window layout.

## Install the Frost theme

Check the available version:

```bash
emerge -pv x11-themes/frost-theme::gentoo-custom
```

Install the theme collection:

```bash
sudo emerge -av x11-themes/frost-theme::gentoo-custom
```

Select the preferred Frost window decoration and colour scheme in KDE System Settings. If using Kvantum, select the corresponding Frost style in Kvantum Manager.

The components can be selected independently; installing Frost does not replace or automatically activate your current theme.

The Frost package's `kvantum` USE flag is off by default. Enable it to install Frost's Kvantum assets; it then depends on enhanced Kvantum with `blur-owner`, `frost-theme`, and `kde` enabled. The paired `Frost` theme follows the effective KDE colour scheme at application startup. Explicit `FrostLight`, `FrostDark`, and other theme selections remain available.

## Install Qogir Teal

The Qogir package retains its original blue themes and installs the separate `Qogir-Teal`, `Qogir-Teal-Light`, and `Qogir-Teal-Dark` variants. The customised Dolphin icon and its file-manager aliases use LOSP teal in these variants. Install with:

```bash
sudo emerge -av x11-themes/qogir-icon-theme::gentoo-custom
```

## Optional Frost and Kvantum package settings

The Dolphin ebuild declares `frost` and `kvantum` without `+` prefixes, so both are default-off. The `frost` flag selects Frost locally and depends on `frost-theme[kvantum]`, which brings in Frost's Kvantum assets and enhanced Kvantum even while Dolphin's separate `kvantum` flag is off. The `kvantum` flag alone enables application-managed blur for supported translucent Kvantum themes without installing Frost or selecting it. With both flags enabled, both features are available; with neither, Dolphin has no Frost or Kvantum dependency.

The Frost package's `kvantum` flag is default-off. Kvantum's `blur-owner` flag is default-on, while `frost-theme` and `kde` are default-off. The dependency constraints enable the required flags when either Dolphin or Frost requests them. Qogir has no USE flags.

For a targeted install with Frost activated in Dolphin, persist these package-specific, version-independent settings in `/etc/portage/package.use/gentoo-custom-frost`:

```bash
sudo tee /etc/portage/package.use/gentoo-custom-frost >/dev/null <<'EOF'
kde-apps/dolphin::gentoo-custom frost kvantum
x11-themes/frost-theme::gentoo-custom kvantum
x11-themes/kvantum::gentoo-custom blur-owner frost-theme kde
EOF
```

Review Portage's plan, then install the four packages:

```bash
emerge -pv \
  kde-apps/dolphin::gentoo-custom \
  x11-themes/kvantum::gentoo-custom \
  x11-themes/frost-theme::gentoo-custom \
  x11-themes/qogir-icon-theme::gentoo-custom

sudo emerge -av \
  kde-apps/dolphin::gentoo-custom \
  x11-themes/kvantum::gentoo-custom \
  x11-themes/frost-theme::gentoo-custom \
  x11-themes/qogir-icon-theme::gentoo-custom
```

After rebuilding Kvantum, log out of Plasma and back in, then restart Kvantum Manager and affected Qt applications. Restart Dolphin after each theme selection.

### Roll back the targeted setup

Edit or move aside `/etc/portage/package.use/gentoo-custom-frost`, then emerge the package versions recorded before the upgrade. If disabling enhanced Kvantum, rebuild Dolphin after changing the USE settings and check `emerge -pv --depclean x11-themes/kvantum` before removing Kvantum; another installed package may require it.

## Update the overlay

Synchronise the repository and update the system:

```bash
sudo emaint sync -r gentoo-custom
sudo emerge -avuDN @world
```

Both Dolphin and Konsole customisations are version-specific. If the upstream application version becomes newer than the version provided by this overlay, check compatibility before switching to the newer official package.

An upstream upgrade may replace the customised build if a corresponding patched version is not yet available.

After rebuilding Kvantum, log out of Plasma and back in, then restart Kvantum Manager and affected Qt applications. Restart Dolphin after changing the KDE colour scheme, application style, window decoration or Kvantum theme.

## Verify installed packages

Install `gentoolkit` if necessary:

```bash
sudo emerge -av app-portage/gentoolkit
```

Verify the installed Dolphin package:

```bash
equery list -i -F '$category/$name-$version::$repo' kde-apps/dolphin
```

Verify the installed Konsole package:

```bash
equery list -i -F '$category/$name-$version::$repo' kde-apps/konsole
```

Verify the installed original applications:

```bash
equery list -i -F '$category/$name-$version::$repo' app-misc/batchlark
equery list -i -F '$category/$name-$version::$repo' app-misc/flashlark
```

Verify the installed Frost theme:

```bash
equery list -i -F '$category/$name-$version::$repo' x11-themes/frost-theme
```

Verify the installed Kvantum and Qogir packages:

```bash
equery list -i -F '$category/$name-$version::$repo' x11-themes/kvantum
equery list -i -F '$category/$name-$version::$repo' x11-themes/qogir-icon-theme
```

The repository shown for each installed overlay package should be `gentoo-custom`.

## Source and issues

Repository: https://github.com/yehonatan5785/gentoo-custom

Please use GitHub Issues for bug reports and compatibility feedback.

This is an independent community overlay, not an official Gentoo or KDE repository. Batchlark and Flashlark are original applications developed as part of this project.
