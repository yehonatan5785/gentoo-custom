EAPI=8

PYTHON_COMPAT=( python3_{12,13,14} )

inherit python-single-r1 desktop

DESCRIPTION="Batch document, media and image converter"
HOMEPAGE="https://github.com/yehonatan5785/gentoo-custom"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

REQUIRED_USE="${PYTHON_REQUIRED_USE}"

RDEPEND="
    ${PYTHON_DEPS}
    $(python_gen_cond_dep '
        dev-python/pyqt6[gui,widgets,${PYTHON_USEDEP}]
    ')
"

S="${WORKDIR}"

src_install() {
    python_newscript "${FILESDIR}/${P}.py" "${PN}"
    domenu "${FILESDIR}/${PN}.desktop"
    newdoc "${FILESDIR}/${P}.LICENSE" LICENSE
}
