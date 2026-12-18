EAPI=8

PYTHON_COMPAT=( python3_{12,13,14} )

inherit python-single-r1 desktop toolchain-funcs

DESCRIPTION="Batch document, media and image converter"
HOMEPAGE="https://github.com/yehonatan5785/gentoo-custom"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

REQUIRED_USE="${PYTHON_REQUIRED_USE}"

DEPEND="
    dev-qt/qtbase:6=[gui,widgets]
    >=kde-frameworks/kwindowsystem-6.0.0:6=[wayland]
"

RDEPEND="
    ${DEPEND}
    ${PYTHON_DEPS}
    $(python_gen_cond_dep '
        dev-python/pyqt6[gui,svg,widgets,${PYTHON_USEDEP}]
    ')
"

BDEPEND="
    ${PYTHON_DEPS}
    virtual/pkgconfig
"

S="${WORKDIR}"

src_compile() {
    "$(tc-getCXX)" ${CXXFLAGS} -std=c++17 -fPIC -shared \
        "${FILESDIR}/batchlark_kwin_blur.cpp" \
        $(pkg-config --cflags --libs Qt6Widgets KF6WindowSystem) \
        ${LDFLAGS} \
        -o "${T}/libbatchlark_kwin_blur.so" || die
}

src_test() {
    "${EPYTHON}" -B "${FILESDIR}/${P}-tests.py" || die
}

src_install() {
    python_newscript "${FILESDIR}/${P}.py" "${PN}"
    insinto "$(python_get_sitedir)"
    doins "${FILESDIR}/batchlark_frameless.py"
    python_optimize
    doins "${T}/libbatchlark_kwin_blur.so"
    domenu "${FILESDIR}/${PN}.desktop"
    newdoc "${FILESDIR}/${P}.LICENSE" LICENSE
}
