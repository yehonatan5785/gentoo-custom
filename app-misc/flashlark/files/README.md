# Flashlark 0.1 — USB Image Writer

A Qt6 (PySide6) GUI for writing raw ISO/IMG images to USB storage on Linux.

## Gentoo requirements

The Gentoo package requires `dev-python/pyside:6`, `sys-apps/util-linux`,
`sys-auth/polkit`, and KDE Frameworks `kwindowsystem` with Wayland support. The
KWindowEffects bridge uses that framework to request native blur-behind from
KWin. The GUI follows KDE's configured Qt widget style, including the active
Kvantum theme when no explicit widget style is configured. A graphical
PolicyKit authentication agent must be running (KDE Plasma normally provides
one).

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
and certain storage signatures (including Btrfs, ZFS, RAID, LVM and LUKS)
are intentionally rejected even when the device might be safe to erase.
The worker also rejects a source image located on the destination.

The worker opens the destination exclusively and checks its identity and
capacity before writing. It limits writes to the original image size and
checks source metadata for changes. Data is written in 4 MiB blocks and
`fsync` is performed before completion. Optional verification compares the
written bytes against the source using the same open device descriptor.

During an operation the GUI displays read and write throughput, outstanding
I/O, and elapsed time based on the selected disk's Linux kernel counters.
The recent activity graph is auto-scaled. Flushing is shown separately
with an indeterminate progress indicator. These counters describe device
I/O reported by the kernel, not a guarantee that a drive's internal cache
has reached non-volatile storage. Wait for the completion dialogue.

**Caution:** This is an initial version, not yet hardware-tested. Software
checks cannot guarantee that every unusual storage configuration is safe.
Test first using an expendable USB stick with no valuable data, disconnect
unneeded drives, and never unplug the destination during writing, flushing
or verification. If an overwrite fails, the USB may require rewriting.

This application does not create persistence or format the remainder of the
USB drive. It writes the image exactly as provided.
