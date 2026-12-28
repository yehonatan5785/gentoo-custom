# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DESCRIPTION="Frost Aurorae, Kvantum, and KDE colour themes"
HOMEPAGE="https://github.com/yehonatan5785/gentoo-custom"
SRC_URI=""
S="${WORKDIR}"

LICENSE="GPL-2+"
SLOT="0"
KEYWORDS="~amd64 ~arm64"
IUSE="kvantum"

RDEPEND="
	kde-plasma/aurorae
	kvantum? ( x11-themes/kvantum[blur-owner,frost-theme,kde] )
"
DEPEND=""

src_install() {
	insinto /usr/share/aurorae/themes
	doins -r "${FILESDIR}/frost-theme-1.0/aurorae/"*

	if use kvantum; then
		insinto /usr/share/Kvantum
		doins -r "${FILESDIR}/frost-theme-1.0/Kvantum/"*

		# Frost is the paired theme name. Enhanced Kvantum resolves it from the
		# active KDE colour scheme; explicit FrostLight and FrostDark remain
		# available for manual selection.
		insinto /usr/share/Kvantum/Frost
		newins "${FILESDIR}/frost-theme-1.0/Kvantum/FrostLight/FrostLight.kvconfig" Frost.kvconfig
		newins "${FILESDIR}/frost-theme-1.0/Kvantum/FrostLight/FrostLight.svg" Frost.svg
		doins "${FILESDIR}/frost-theme-1.0/Kvantum/FrostDark/FrostDark.kvconfig"
		doins "${FILESDIR}/frost-theme-1.0/Kvantum/FrostDark/FrostDark.svg"
		newins "${FILESDIR}/frost-theme-1.0/color-schemes/FrostLight.colors" Frost.colors
		doins "${FILESDIR}/frost-theme-1.0/color-schemes/FrostDark.colors"
	fi

	insinto /usr/share/color-schemes
	doins "${FILESDIR}/frost-theme-1.0/color-schemes/"*.colors
}
