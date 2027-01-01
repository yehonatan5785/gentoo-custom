# Flashlark 0.1 — USB Image Writer

A Qt 6 (PySide6) GUI for writing raw ISO/IMG images to USB storage on Linux.

## Titlebar and themes

Flashlark uses a custom 40 px titlebar with the decoration selected in KWin,
independently of the Qt application style. Caption sizing, spacing, placement,
SVG state artwork, hover/pressed states and maximize/restore assets follow the
decoration's metadata. Frost/Aurorae, Breeze and Oxygen use dedicated rendering
paths; unsupported decorations use a neutral fallback. The renderer uses
PySide6 and Shiboken6, plus KSvg for native Aurorae nine-slice artwork.

Rounded corners and blur respect the active theme's translucency policy. The
optional enhanced Kvantum integration provides per-window blur ownership so
the application can request rounded blur regions without competing with
Kvantum's BlurHelper. Standard Breeze, Oxygen and opaque styles remain usable
without Frost or Kvantum.

The default-off `frost` USE flag installs the Frost theme assets and activates
paired Frost locally in Flashlark. The default-off `kvantum` flag selects the
enhanced Kvantum package but does not install or activate Frost. The flags
separately request Frost activation and enhanced Kvantum. The current
`x11-themes/frost-theme[kvantum]` dependency also pulls enhanced Kvantum to
provide Frost's paired style assets. With neither flag, Flashlark follows the
normal system style and theme without a Frost/Kvantum dependency. Neither flag
changes global KDE settings.

Example `/etc/portage/package.use` entry:

```text
app-misc/flashlark frost kvantum
```

Launch from the desktop menu or as your normal user. To use the normal system
style for one run while `frost` is enabled:

```sh
FROST_KVANTUM_THEME=system flashlark
```

For an explicit Frost variant, use `FROST_KVANTUM_THEME=FrostLight` or
`FROST_KVANTUM_THEME=FrostDark`. These selections are local to the process and
do not modify `kdeglobals`, `kwinrc`, the user's Kvantum configuration or
`XDG_CONFIG_HOME`. Restart Flashlark after changing the KDE colour scheme,
application style or window decoration.

## Gentoo requirements

The package requires `dev-python/pyside:6`, `sys-apps/util-linux`,
`sys-auth/polkit`, Qt 6 DBus/widgets, and KDE Frameworks `ksvg` and
`kwindowsystem` with Wayland support. The KWindowEffects bridge uses
`kwindowsystem` to request blur-behind from KWin. A graphical PolicyKit
authentication agent must be running (KDE Plasma normally provides one).

Launch `flashlark` from the desktop menu or terminal as your **normal user**,
not root. PolicyKit requests administrator authorisation only when writing.

After selecting an image and USB disk, Flashlark asks for confirmation and
launches a privileged worker via `pkexec`. The worker rechecks the selected
disk's kernel sequence number, storage dependencies, mountpoints and capacity.
The current implementation targets Linux amd64 with kernel disk-sequence
support. If disk identity or swap information cannot be determined, it refuses
to write.

Automatic unmounting is restricted to removable-media mountpoints beneath
`/run/media/` and `/media/`. Other mountpoints, active block-device holders,
and certain storage signatures (including Btrfs, ZFS, RAID, LVM and LUKS) are
intentionally rejected even when the device might be safe to erase. The worker
also rejects a source image located on the destination.

The worker opens the destination exclusively and checks its identity and
capacity before writing. It limits writes to the original image size and
checks source metadata for changes. Data is written in 4 MiB blocks and
`fsync` is performed before completion. Optional verification compares the
written bytes against the source using the same open device descriptor.

During an operation the GUI displays read and write throughput, outstanding
I/O, and elapsed time based on the selected disk's Linux kernel counters. The
recent activity graph is auto-scaled. Flushing is shown separately with an
indeterminate progress indicator. These counters describe device I/O reported
by the kernel, not a guarantee that a drive's internal cache has reached
non-volatile storage. Wait for the completion dialogue.

**Caution:** Software checks cannot guarantee that every unusual storage
configuration is safe. Test first using an expendable USB stick with no
valuable data, disconnect unneeded drives, and never unplug the destination
during writing, flushing or verification. If an overwrite fails, the USB may
require rewriting.

This application does not create persistence or format the remainder of the
USB drive. It writes the image exactly as provided.
