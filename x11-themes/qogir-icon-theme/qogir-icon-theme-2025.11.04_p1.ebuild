# Copyright 2025 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

# To update icon cache
inherit xdg

DESCRIPTION="A flat colorful design icon theme for linux desktops"
HOMEPAGE="https://github.com/vinceliuice/Qogir-icon-theme"
SRC_URI="https://github.com/vinceliuice/Qogir-icon-theme/archive/c633057ba0d27a504b3255144071c9691ed0264a.tar.gz -> ${P}.tar.gz"

# Extract to a non-default name
S="${WORKDIR}/Qogir-icon-theme-c633057ba0d27a504b3255144071c9691ed0264a"

LICENSE="GPL-3"
SLOT="0"
KEYWORDS="~amd64"

# No binaries are installed so we don't need these portage features
RESTRICT="binchecks strip"

# Unsure about dependencies
DEPEND="${RDEPEND}"

src_prepare() {
	eapply_user

	# Don't install the ubuntu/manjaro variants
	sed -i 's:THEME_VARIANTS=.*:THEME_VARIANTS="":' \
		install.sh || die "Sed failed to remove theme variants!"

	# Install cursors to Gentoo's cursor location
	sed -i -e "/cp.*cursors/i mkdir -p \${CURSOR_DIR}/Qogir\${color}" \
		-e "s:\(cp.*cursors\"\).*:\1 \${CURSOR_DIR}/Qogir\${color}:" \
		install.sh || die "Sed failed changing cursor location!"

	# Use xdg eclass instead
	sed -i -e "/gtk-update-icon-cache/d" \
		install.sh || die "Sed failed removing gtk-update-icon-cache call!"
}

src_install() {
	mkdir -p "${D}/usr/share/icons" || die "failed to create icons dir"
	CURSOR_DIR="${D}/usr/share/cursors/xorg-x11" "${S}"/install.sh -d "${D}/usr/share/icons" || die "install.sh failed"

	# Remove broken symlink to avoid QA warning
	rm "${D}/usr/share/icons/Qogir/scalable/apps/org.aegisub.Aegisub.svg" || die "failed to remove broken symlink"

    local theme rel

    while IFS= read -r rel; do
        [[ -n ${rel} ]] || continue
        rm -f "${ED}/usr/share/icons/${rel}" || die
    done < "${FILESDIR}/custom/remove-paths.txt"

    for theme in Qogir Qogir-Dark Qogir-Light; do
        if [[ -d ${FILESDIR}/custom/${theme} ]]; then
            cp -a --remove-destination \
                "${FILESDIR}/custom/${theme}/." \
                "${ED}/usr/share/icons/${theme}/" || die
        fi
    done

    rm -r "${ED}/usr/share/cursors" || die
    rm -f "${ED}/usr/share/icons/Qogir-Light/cursors" || die

    find "${ED}/usr/share/icons/Qogir" \
         "${ED}/usr/share/icons/Qogir-Dark" \
         "${ED}/usr/share/icons/Qogir-Light" \
         -type f -perm /022 -exec chmod go-w {} + || die

}

