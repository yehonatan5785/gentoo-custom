EAPI=8

PYTHON_COMPAT=( python3_{12,13,14} )

inherit python-single-r1 desktop toolchain-funcs

DESCRIPTION="Graphical USB image writer with byte-for-byte verification"
HOMEPAGE="https://github.com/yehonatan5785/gentoo-custom"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

REQUIRED_USE="${PYTHON_REQUIRED_USE}"
IUSE="frost kvantum"

DEPEND="
    dev-qt/qtbase:6=[dbus,gui,widgets]
    >=kde-frameworks/ksvg-6.0.0:6
    >=kde-frameworks/kwindowsystem-6.0.0:6=[wayland]
"

RDEPEND="
    ${DEPEND}
    frost? ( x11-themes/frost-theme[kvantum] )
    kvantum? ( >=x11-themes/kvantum-1.1.9-r1[blur-owner,kde] )
    ${PYTHON_DEPS}
    $(python_gen_cond_dep '
        dev-python/pyside:6[core,dbus,gui,svg,widgets,${PYTHON_USEDEP}]
    ')
    sys-apps/util-linux
    sys-auth/polkit
"

BDEPEND="
    ${PYTHON_DEPS}
    virtual/pkgconfig
"

S="${WORKDIR}"

src_compile() {
    "$(tc-getCXX)" ${CXXFLAGS} -std=c++17 -fPIC -shared \
        "${FILESDIR}/flashlark_kwin_blur.cpp" \
        $(pkg-config --cflags --libs Qt6Widgets KF6WindowSystem) \
        -I/usr/include/KF6/KSvg -lKF6Svg \
        ${LDFLAGS} \
        -o "${T}/libflashlark_kwin_blur.so" || die
}

src_test() {
    QT_QPA_PLATFORM=offscreen "${EPYTHON}" -B "${FILESDIR}/${P}-tests.py" || die
}

src_install() {
    python_newscript "${FILESDIR}/${P}.py" "${PN}"
    insinto "$(python_get_sitedir)"
    doins "${FILESDIR}/flashlark_frameless.py"
    if use frost; then
        doins "${FILESDIR}/flashlark_frost_activation.py"
    fi
    python_optimize
    doins "${T}/libflashlark_kwin_blur.so"
    domenu "${FILESDIR}/${PN}.desktop"
    dodoc "${FILESDIR}/README.md"
    newdoc "${FILESDIR}/${P}.LICENSE" LICENSE
}
