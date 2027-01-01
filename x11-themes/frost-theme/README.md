# Frost Theme Collection

Sean is the project maintainer.

The Frost Aurorae decorations, Kvantum themes, and KDE colour schemes in this
package were generated using Claude AI at Sean's direction.

## Licensing

The complete Frost theme collection is licensed under the GNU General Public
License, version 2 or (at your option) any later version (GPL-2.0-or-later).
This applies to the Aurorae decorations, Kvantum theme files, and KDE colour
schemes. The Aurorae `metadata.desktop` files retain their existing
`GPL-2.0+` declarations, which express the same version range. The ebuild uses
Gentoo's corresponding `GPL-2+` license identifier.

The generation tool attribution does not assert that AI generation guarantees
originality or establishes exclusive copyright ownership. The files carry no
separate third-party attribution or provenance information beyond the Aurorae
license metadata and the Kvantum author fields.

## Aurorae button-side variants

The Frost window decorations include separate left- and right-button variants.
In System Settings → Window Management → Window Decorations, choose **Frost
Light (Left Buttons)** or **Frost Dark (Left Buttons)** when the titlebar
buttons belong on the left. Choose **Frost Light** or **Frost Dark** for the
right-button variants. Moving the button order to the left does not
automatically switch the Aurorae SVG theme; select the matching decoration
variant as well. Dolphin, Konsole, and other custom titlebars follow the
resolved KWin decoration and use its corresponding assets.

The light and dark decoration variants also contain different glyph and state
colours. Pair Frost Light (Left Buttons) with a light application titlebar and
Frost Dark (Left Buttons) with a dark application titlebar. A deliberately
mixed light-decoration/dark-titlebar (or dark-decoration/light-titlebar)
combination can make idle caption glyphs hard to see because decoration assets
retain their own colours. Applications do not recolour Aurorae artwork to
compensate for a mismatched decoration and surface palette.

## Optional Kvantum styles

The `kvantum` USE flag controls installation of the Kvantum theme files and the
`x11-themes/kvantum` runtime dependency. The flag is off by default. Aurorae
decorations and KDE colour schemes remain available without Kvantum.

When Kvantum is the selected Qt style, choose `Frost` in Kvantum Manager to
use the paired theme name. The enhanced overlay Kvantum build resolves that
name to Frost or FrostDark from the effective KDE colour scheme. When KDE
does not expose a scheme name, Kvantum reads the effective window background
from `kdeglobals`. Upstream
Kvantum retains its usual `kvantum` / `kvantum-dark` style-instance behavior.
Explicit `FrostLight`, `FrostDark`, and other selected theme names are not
changed by paired-theme resolution.

The paired choice is resolved when an application starts. Restart Dolphin
after changing the KDE colour scheme or Kvantum theme. After rebuilding
Kvantum, log out of Plasma and back in, then restart Kvantum Manager and
affected Qt applications.

User-local Kvantum theme files take precedence over the installed theme. For
example, `~/.config/Kvantum/Frost/` (or `$XDG_CONFIG_HOME/Kvantum/Frost/`)
overrides `/usr/share/Kvantum/Frost/`. Review any local copy before changing
it if the installed assets do not appear.

An application built with its optional `frost` USE flag selects Frost locally
before Qt initializes its application style. To opt out for one launch, or
select a specific variant, use:

```sh
env FROST_KVANTUM_THEME=system dolphin
```

Set `FROST_KVANTUM_THEME=Frost`, `FrostLight`, `FrostDark`, or another theme
name to select it for that process. The startup integration
sets the style and theme before `QApplication`, then restores the prior
environment so child applications do not inherit the request. It does not
write `kdeglobals`, `kwinrc`, `kvantum.kvconfig`, or change `XDG_CONFIG_HOME`.
Dolphin's optional `frost` USE flag pulls in this package with its `kvantum`
flag and enhanced Kvantum automatically. If Dolphin's `frost` flag is off, it
has no Frost dependency, but its separate `kvantum` flag can still request
enhanced Kvantum for other translucent themes. Enabling both Dolphin flags
combines Frost's local theme selection with the generic Kvantum integration.
With both flags off, neither dependency is added by Dolphin.

FrostDark and FrostLight use a translucent black dock overlay with 8% opacity
to give Dolphin's Places sidebar a subtle tonal separation while retaining the
existing translucent window surface and blur. The Frost Kvantum profiles opt in
to painting that configured Dock interior behind Dolphin's Places panel. The
paint hook is limited to Dolphin when this Frost theme setting is enabled; it
does not change other Kvantum themes, Breeze, Oxygen, or applications using
other Qt styles.


LOSP accent palette
-------------------

The application accent uses LOSP's truecolour `LOSP_TEAL` value, RGB
`16,200,200` (`#10C8C8`), from the LOSP build setup. Frost Light uses a darker
teal for link text so it remains readable against light surfaces; selection
foregrounds are dark on the bright teal selection. Frost Dark retains light
text over its translucent teal selection. Neutral surfaces, transparency, blur,
and the 8% sidebar tint are unchanged. The Frost Aurorae decoration assets
remain unchanged by the application accent update.

When the enhanced overlay Kvantum package is enabled and selected as the Qt
style, Frost inherits the effective KDE colour scheme's selection, focus and
link colours, plus the independently selected KDE accent. When KDE derives the
accent from wallpaper, Kvantum uses the effective palette instead of a stale
stored accent value. The Colours KCM's scheme thumbnails are rendered from each
preview's own palette, so their accents remain distinct from the currently
active desktop scheme. Frost Light and Frost Dark retain LOSP teal as their
default accent, and explicit `FrostLight` or `FrostDark` theme selections remain
authoritative. Other Kvantum themes and the Frost Aurorae decorations are not
recoloured by this integration. Restart affected Qt applications after
changing the KDE colour scheme or accent to refresh their application palette.
