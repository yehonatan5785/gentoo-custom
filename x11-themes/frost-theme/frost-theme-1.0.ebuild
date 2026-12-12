# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DESCRIPTION="Frost Aurorae, Kvantum, and KDE colour themes"
HOMEPAGE=""
SRC_URI=""
S="${WORKDIR}"

LICENSE="GPL-2+"
SLOT="0"
KEYWORDS="~amd64 ~arm64"

RDEPEND="
	kde-plasma/aurorae
	x11-themes/kvantum
"
DEPEND=""

src_install() {
	insinto /usr/share/aurorae/themes
	doins -r "${FILESDIR}/frost-theme-1.0/aurorae/"*

	insinto /usr/share/Kvantum
	doins -r "${FILESDIR}/frost-theme-1.0/Kvantum/"*

	insinto /usr/share/color-schemes
	doins "${FILESDIR}/frost-theme-1.0/color-schemes/"*.colors
}
