# Overlay Kvantum integration

This package builds upstream Kvantum with optional Gentoo overlay integrations.
The `frost-theme` USE flag is off by default and enables the paired Frost theme,
process-local theme selection contract, Dolphin Places surface painting, and
Frost accent inheritance. The `blur-owner` USE flag is on by default and
provides the optional per-window blur ownership contract. The `kde` USE flag is
off by default and enables KDE integration, including KWindowEffects blur
support. Existing dependency constraints select these flags when Frost or an
application requests the enhanced functionality.

## Frost accent inheritance

Frost Light and Frost Dark retain LOSP teal (`#10C8C8`) as their default accent.
When one of the exact Kvantum themes `Frost`, `FrostLight`, or `FrostDark` is
active, accent-bearing palette roles and SVG fills follow KDE's effective
colour scheme and independently selected accent colour. If KDE derives the
accent from wallpaper, the effective palette is used instead of a stale
stored accent setting. The Colors KCM previews supply their own per-scheme
palettes, and the style renders each preview from that palette while multiple
previews share the same process.

The paired `Frost` theme continues to choose its light or dark variant from the
effective KDE colour scheme at application startup. Explicit `FrostLight`,
`FrostDark`, other Kvantum themes, and application-specific theme selections
remain unchanged. Dynamic palette rendering applies only to the Frost themes;
other Kvantum themes keep upstream rendering. Frost's translucent surfaces,
blur ownership, and 8% Dolphin Places sidebar tint are unaffected.

Restart affected Qt applications after changing the KDE colour scheme or
accent so their application palette is refreshed. The Colours KCM can render
its individual scheme previews from their supplied palettes without changing
the desktop-wide selection.
