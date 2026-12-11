# gentoo-custom

A personal Gentoo Linux overlay for customised packages and KDE enhancements.

## Packages

### `kde-apps/dolphin`

A customised version of KDE Dolphin with an optional **Tabs in Titlebar** interface.

Features include:

- Frameless window with tabs alongside the window controls.
- Adaptive tab widths that make better use of available titlebar space.
- An **All Tabs** dropdown for navigating large numbers of tabs.
- Rounded window corners.
- A setting under **Configure Dolphin → Interface → Folders & Tabs** to switch back to Dolphin's traditional layout (restart required).

**Compatibility:** The current titlebar implementation was developed and tested with left-hand window buttons and an Aurorae-based decoration. Right-hand button layouts and other decoration themes have not yet been fully supported or verified. Support for right-hand window buttons is planned as a separate change, after the current working release. The custom interface is optional.

## Add the overlay

You will need a working Gentoo installation, Git, and Portage.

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

## Install customised Dolphin

Check the currently available versions:

```bash
emerge -pv kde-apps/dolphin::gentoo-custom
```

Some releases may carry the `~amd64` testing keyword. On a stable amd64 installation, accept that keyword **only for the chosen release** if Portage requests it. For Dolphin 26.12.0, for example:

```bash
sudo mkdir -p /etc/portage/package.accept_keywords
printf '=kde-apps/dolphin-26.12.0::gentoo-custom ~amd64\n' | sudo tee /etc/portage/package.accept_keywords/dolphin-custom
```

Install from this repository:

```bash
sudo emerge -av kde-apps/dolphin::gentoo-custom
```

If you have previously installed a local Dolphin patch in `/etc/portage/patches/`, back it up **outside that directory** before emerging this ebuild; applying the same customisation twice will cause the build to fail.

After installation, exit any existing Dolphin daemon normally and relaunch Dolphin to load the new binary. Enable **Tabs in Titlebar** from **Configure Dolphin → Interface → Folders & Tabs**, then restart Dolphin.

## Update the overlay

```bash
sudo emaint sync -r gentoo-custom
sudo emerge -avuDN @world
```

Dolphin customisations are version-specific. If upstream Dolphin is newer than the version provided by this overlay, check compatibility before switching to the official newer package.

## Verify the installed package

```bash
equery list -i -F '$category/$name-$version::$repo' kde-apps/dolphin
```

The repository shown should be `gentoo-custom` (`equery` is provided by `app-portage/gentoolkit`).

## Source and issues

Repository: https://github.com/yehonatan5785/gentoo-custom

Please use GitHub Issues for bug reports and compatibility feedback. This is an independent community overlay, not an official Gentoo or KDE repository.
