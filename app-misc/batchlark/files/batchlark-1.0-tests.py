import importlib.util
import os
import re
import tempfile
import time
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
base = Path(__file__).parent
spec = importlib.util.spec_from_file_location('batchlark_frameless', base / 'batchlark_frameless.py')
frameless = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = frameless
spec.loader.exec_module(frameless)
spec = importlib.util.spec_from_file_location('batchlark', base / 'batchlark-1.0.py')
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)
frost_spec = importlib.util.spec_from_file_location(
    'batchlark_frost_activation', base / 'batchlark_frost_activation.py')
frost_activation = importlib.util.module_from_spec(frost_spec)
frost_spec.loader.exec_module(frost_activation)

from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QSize, Qt
from PyQt6.QtGui import QAction, QColor, QImage, QKeySequence, QMouseEvent, QPalette
from PyQt6.QtWidgets import QApplication, QAbstractButton, QGridLayout, QLabel, QWidget


def process_events_for(seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)


class FrostActivationTests(unittest.TestCase):
    def test_default_activates_paired_frost_and_restores_environment(self):
        with patch.dict(os.environ, {}, clear=True):
            state = frost_activation.prepare_process_local_frost()
            self.assertEqual(os.environ.get('QT_STYLE_OVERRIDE'), 'kvantum')
            self.assertEqual(os.environ.get('KVANTUM_THEME_DEFAULT'), 'Frost')
            self.assertEqual(frost_activation.process_local_kvantum_theme(), 'Frost')
            frost_activation.finish_process_local_frost(state)
            self.assertNotIn('KVANTUM_THEME_DEFAULT', os.environ)
            self.assertNotIn('QT_STYLE_OVERRIDE', os.environ)

    def test_explicit_theme_is_consumed_and_prior_style_restored(self):
        with patch.dict(os.environ, {
            'FROST_KVANTUM_THEME': 'FrostDark',
            'QT_STYLE_OVERRIDE': 'breeze',
        }, clear=False):
            state = frost_activation.prepare_process_local_frost()
            self.assertEqual(os.environ.get('QT_STYLE_OVERRIDE'), 'kvantum')
            self.assertEqual(os.environ.get('KVANTUM_THEME_OVERRIDE'), 'FrostDark')
            self.assertEqual(frost_activation.process_local_kvantum_theme(), 'FrostDark')
            frost_activation.finish_process_local_frost(state)
            self.assertNotIn('FROST_KVANTUM_THEME', os.environ)
            self.assertNotIn('KVANTUM_THEME_OVERRIDE', os.environ)
            self.assertEqual(os.environ.get('QT_STYLE_OVERRIDE'), 'breeze')

    def test_system_opt_out_leaves_system_style_alone(self):
        with patch.dict(os.environ, {
            'FROST_KVANTUM_THEME': 'system',
            'QT_STYLE_OVERRIDE': 'breeze',
        }, clear=False):
            state = frost_activation.prepare_process_local_frost()
            self.assertIsNone(state)
            self.assertIsNone(frost_activation.process_local_kvantum_theme())
            self.assertNotIn('FROST_KVANTUM_THEME', os.environ)
            self.assertEqual(os.environ.get('QT_STYLE_OVERRIDE'), 'breeze')


class WindowLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')

    def setUp(self):
        self.settings = m.QSettings('BatchlarkTests', 'WindowLifecycle')
        self.settings.clear()
        self.settings.setValue('firstRunComplete', True)
        with patch.object(frameless, '_kwin_button_orders', return_value=('XI', 'A')), \
             patch.object(frameless, '_decoration_info', return_value={
                 'library': 'org.kde.breeze', 'theme': '', 'aurorae': None, 'kind': 'breeze'}):
            self.window = m.MainWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        for _ in range(4):
            QCoreApplication.sendPostedEvents(None, 0)
            self.app.processEvents()
        self.settings.clear()

    def test_titlebar_window_and_content_lifecycle(self):
        self.assertTrue(self.window.isVisible())
        self.assertEqual(self.window.windowTitle(), 'Batchlark')
        self.assertEqual(self.window.minimumSize().width(), 880)
        bar = self.window.findChild(QWidget, 'batchlarkTitleBar')
        title = self.window.findChild(QLabel, 'framelessWindowTitle')
        self.assertIsNotNone(bar)
        self.assertEqual(bar.height(), 40)
        self.assertEqual(title.text(), 'Batchlark')
        self.assertEqual(self.window.centralWidget().objectName(), 'batchlarkTitleBarHost')
        self.assertIs(self.window.pages.parent(), self.window.centralWidget())
        self.assertIs(self.window.home.window(), self.window)
        self.assertTrue(self.window._frameless_corner_mask.rounded)
        self.assertTrue(self.window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
        close = self.window.findChild(QAbstractButton, 'captionClose')
        minimize = self.window.findChild(QAbstractButton, 'captionMinimize')
        maximize = self.window.findChild(QAbstractButton, 'captionMaximizeRestore')
        self.assertLess(close.mapTo(self.window, QPoint(0, 0)).x(),
                        minimize.mapTo(self.window, QPoint(0, 0)).x())
        self.assertLess(minimize.mapTo(self.window, QPoint(0, 0)).x(),
                        maximize.mapTo(self.window, QPoint(0, 0)).x())
        self.assertTrue(all(button.isVisible() for button in (close, minimize, maximize)))
        self.assertTrue(all(button.height() == 32 for button in (close, minimize, maximize)))
        controller = self.window._frameless_controller
        self.assertIsNotNone(controller)

    def test_requirements_page_uses_the_same_approved_main_titlebar(self):
        self.window.show_requirements()
        self.app.processEvents()
        self.assertIs(self.window.pages.currentWidget(), self.window.requirements)
        self.assertEqual(self.window.findChild(QLabel, 'framelessWindowTitle').text(), 'Batchlark')
        self.assertEqual(self.window.findChild(QWidget, 'batchlarkTitleBar').height(), 40)
        self.assertTrue(self.window._frameless_corner_mask.rounded)
        self.assertTrue(self.window.requirements.isVisible())

    def test_caption_metrics_follow_selected_decoration(self):
        with patch.object(frameless, '_decoration_info', return_value={
                'library': 'org.kde.breeze', 'theme': '', 'aurorae': None, 'kind': 'breeze'}):
            breeze = frameless._CaptionButton('close', self.window._frameless_titlebar)
        self.assertEqual(breeze.size().width(), 24)
        self.assertEqual(breeze.size().height(), 32)

        with patch.object(frameless, '_decoration_info', return_value={
                'library': 'org.kde.oxygen', 'theme': '', 'aurorae': None, 'kind': 'oxygen'}):
            oxygen = frameless._CaptionButton('close', self.window._frameless_titlebar)
        self.assertGreaterEqual(oxygen.size().width(), 24)
        self.assertEqual(oxygen.size().height(), 32)

        with patch.object(frameless, '_decoration_info', return_value={
                'library': 'aurorae', 'theme': '__aurorae__svg__FrostDarkLeft',
                'aurorae': 'FrostDarkLeft', 'kind': 'aurorae'}):
            frost = frameless._CaptionButton('close', self.window._frameless_titlebar)
        self.assertEqual(frost.size().width(), 46)
        self.assertEqual(frost.size().height(), 32)

    def test_aurorae_metrics_use_individual_widths_margins_spacing_and_scaling(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            theme = root / 'TestAurorae' / 'TestAuroraerc'
            theme.parent.mkdir()
            theme.write_text(
                '[Layout]\nButtonWidth=20\nButtonWidthClose=31\n'
                'ButtonWidthMinimize=24\nButtonWidthMaximizeRestore=28\n'
                'ButtonHeight=26\nTitleEdgeTop=4\nButtonMarginTop=2\n'
                'TitleEdgeLeft=7\nTitleEdgeRight=9\nButtonSpacing=3\n'
                '[General]\nButtonGroupHover=true\n', encoding='utf-8')
            auroraerc = root / 'auroraerc'
            auroraerc.write_text('[TestAurorae]\nButtonSize=2\n', encoding='utf-8')
            close = frameless._read_aurorae_metrics(
                'TestAurorae', 'close', config_path=str(theme),
                auroraerc_path=str(auroraerc), dpi_scale=1.5)
            minimize = frameless._read_aurorae_metrics(
                'TestAurorae', 'minimize', config_path=str(theme),
                auroraerc_path=str(auroraerc), dpi_scale=1.5)
            maximize = frameless._read_aurorae_metrics(
                'TestAurorae', 'maximize', config_path=str(theme),
                auroraerc_path=str(auroraerc), dpi_scale=1.5)
            self.assertEqual(close['width'], 56)
            self.assertEqual(minimize['width'], 43)
            self.assertEqual(maximize['width'], 50)
            self.assertEqual(close['height'], 47)
            self.assertEqual(close['margin_top'], 9)
            self.assertEqual(close['leading_inset'], 11)
            self.assertEqual(close['trailing_inset'], 14)
            self.assertEqual(close['spacing'], 5)
            self.assertTrue(close['button_group_hover'])

    def test_aurorae_state_uses_ksvg_nine_slice_bridge(self):
        path = '/usr/share/aurorae/themes/FrostDarkLeft/close.svg'
        if not Path(path).is_file():
            self.skipTest('installed Frost Aurorae asset unavailable')
        image = frameless._aurorae_frame_image(path, 'active', QSize(46, 32), 1.0)
        if image is None and self.app.platformName().casefold() in {'offscreen', 'minimal'}:
            renderer = frameless.QSvgRenderer(path)
            self.assertTrue(renderer.isValid())
            self.assertTrue(renderer.elementExists('active-center'))
            image = QImage(46, 32, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            painter = frameless.QPainter(image)
            renderer.render(painter, 'active-center', frameless.QRectF(0, 0, 46, 32))
            painter.end()
            self.assertTrue(any(image.pixelColor(x, y).alpha() > 0
                                for x in range(image.width()) for y in range(image.height())))
            self.skipTest('headless SVG state verified; native KSvg rendering needs a desktop session')
        self.assertIsNotNone(image, 'the KSvg bridge should render the original Aurorae frame')
        self.assertEqual(image.size(), QSize(46, 32))
        self.assertTrue(any(image.pixelColor(x, y).alpha() > 0
                            for x in range(image.width()) for y in range(image.height())))

    def test_decoration_watcher_handles_theme_changes_and_atomic_replacement(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config_root = root / 'config'
            data_root = root / 'data' / 'aurorae' / 'themes'
            config_root.mkdir()
            data_root.mkdir(parents=True)
            kwinrc = config_root / 'kwinrc'
            auroraerc = config_root / 'auroraerc'
            oxygenrc = config_root / 'oxygenrc'
            auroraerc.write_text('[ThemeA]\nButtonSize=1\n[ThemeB]\nButtonSize=1\n', encoding='utf-8')
            oxygenrc.write_text('[Windeco]\nButtonSize=1\n', encoding='utf-8')

            def write_theme(name, close_width):
                directory = data_root / name
                directory.mkdir(exist_ok=True)
                (directory / f'{name}rc').write_text(
                    '[Layout]\nButtonWidthClose=' + str(close_width) + '\n'
                    'ButtonWidthMinimize=22\nButtonWidthMaximizeRestore=24\n'
                    'ButtonHeight=20\nButtonSpacing=2\n', encoding='utf-8')
                for asset in ('close', 'minimize', 'maximize'):
                    (directory / f'{asset}.svg').write_text(
                        '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" '
                        'viewBox="0 0 20 20"><g id="active-center">'
                        '<rect width="20" height="20" fill="none"/>'
                        '<path d="M3 3L17 17M17 3L3 17" stroke="#202020"/>'
                        '</g><g id="hover-center"><rect width="20" height="20" fill="#ff0000"/>'
                        '</g><g id="pressed-center"><rect width="20" height="20" fill="#880000"/>'
                        '</g><g id="inactive-center"><rect width="20" height="20" fill="#808080"/>'
                        '</g></svg>', encoding='utf-8')
                return directory / f'{name}rc'

            theme_a = write_theme('ThemeA', 30)
            theme_b = write_theme('ThemeB', 54)

            def write_kwin(theme):
                kwinrc.write_text('[org.kde.kdecoration2]\nlibrary=aurorae\ntheme=' + theme + '\n',
                                  encoding='utf-8')

            write_kwin('__aurorae__svg__ThemeA')

            def selected_decoration():
                current = re.search(r'^theme=(.*)$', kwinrc.read_text(encoding='utf-8'), re.MULTILINE)
                theme = current.group(1).removeprefix('__aurorae__svg__') if current else 'ThemeA'
                return {'library': 'org.kde.kwin.aurorae.v2',
                        'theme': '__aurorae__svg__' + theme,
                        'aurorae': theme, 'kind': 'aurorae'}

            config_paths = {'kwinrc': str(kwinrc), 'auroraerc': str(auroraerc), 'oxygenrc': str(oxygenrc)}
            with patch.object(frameless, '_decoration_info', side_effect=selected_decoration), \
                 patch.object(frameless, '_config_path', side_effect=lambda name: config_paths[name]), \
                 patch.object(frameless, '_aurorae_config_path',
                              side_effect=lambda name: str(data_root / name / f'{name}rc')
                              if (data_root / name / f'{name}rc').exists() else ''), \
                 patch.object(frameless, '_kwin_button_orders', return_value=('XI', 'A')):
                window = m.MainWindow()
                titlebar = window._frameless_titlebar
                close = titlebar.buttons['close']
                self.assertEqual(close.width(), 30)
                watcher = titlebar._decoration_watcher
                initial_files = set(watcher.files())
                initial_directories = set(watcher.directories())
                titlebar._sync_decoration_watches()
                titlebar._sync_decoration_watches()
                self.assertEqual(set(watcher.files()), initial_files)
                self.assertEqual(set(watcher.directories()), initial_directories)

                replacement = theme_a.with_suffix('.rc.new')
                replacement.write_text(theme_a.read_text(encoding='utf-8').replace(
                    'ButtonWidthClose=30', 'ButtonWidthClose=42'), encoding='utf-8')
                os.replace(replacement, theme_a)
                process_events_for(0.25)
                self.assertEqual(close.width(), 42)
                self.assertIn(str(theme_a), watcher.files(),
                              'the replaced theme file must be watched again')

                write_kwin('__aurorae__svg__ThemeB')
                process_events_for(0.25)
                self.assertEqual(close.width(), 54)
                self.assertIn(str(theme_b), watcher.files(),
                              'decoration switches must move the config watch')
                self.assertNotIn(str(theme_a), watcher.files())

                window.close()
                window.deleteLater()
                QCoreApplication.sendPostedEvents(None, 0)
                self.app.processEvents()

    def test_caption_paint_uses_resolved_kwin_decoration(self):
        class FakeReply:
            def arguments(self):
                return ['Plugin: org.kde.kwin.aurorae.v2\nTheme: __aurorae__svg__FrostDarkLeft']

        class FakeKWin:
            def __init__(self, *args):
                pass

            def isValid(self):
                return True

            def call(self, method):
                self.asserted_method = method
                return FakeReply()

        frameless._DECORATION_INFO_CACHE = None
        with patch.object(frameless, 'QDBusConnection', type('Bus', (), {'sessionBus': staticmethod(lambda: object())})), \
             patch.object(frameless, 'QDBusInterface', FakeKWin):
            resolved = frameless._decoration_info()
        self.assertEqual(resolved['kind'], 'aurorae')
        self.assertEqual(resolved['aurorae'], 'FrostDarkLeft')
        frameless._DECORATION_INFO_CACHE = None

    def test_decoration_hover_and_pressed_states_render_independently(self):
        class RenderButton(frameless._CaptionButton):
            forced_hover = False

            def underMouse(self):
                return self.forced_hover

        def render(button, *, hover=False, pressed=False, active=True):
            button.forced_hover = hover
            button.setDown(pressed)
            button.active = active
            image = QImage(button.size(), QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            button.render(image)
            return image

        def differs(first, second):
            return first.constBits().asstring(first.sizeInBytes()) != second.constBits().asstring(second.sizeInBytes())

        variants = (
            {'library': 'aurorae', 'theme': '__aurorae__svg__FrostDarkLeft',
             'aurorae': 'FrostDarkLeft', 'kind': 'aurorae'},
            {'library': 'org.kde.breeze', 'theme': '', 'aurorae': None, 'kind': 'breeze'},
            {'library': 'org.kde.oxygen', 'theme': '', 'aurorae': None, 'kind': 'oxygen'},
        )
        for decoration in variants:
            with patch.object(frameless, '_decoration_info', return_value=decoration):
                for kind in ('close', 'minimize', 'maximize'):
                    with self.subTest(decoration=decoration['kind'], button=kind):
                        button = RenderButton(kind, self.window._frameless_titlebar)
                        button.show()
                        self.app.processEvents()
                        normal = render(button)
                        hover = render(button, hover=True)
                        pressed = render(button, hover=True, pressed=True)
                        self.assertTrue(differs(normal, hover), 'hover must paint a distinct native state')
                        self.assertTrue(differs(hover, pressed), 'pressed must paint a distinct native state')
                        self.assertFalse(button.testAttribute(Qt.WidgetAttribute.WA_StyledBackground))
                        self.assertFalse(button.autoFillBackground())
                        if decoration['kind'] == 'aurorae':
                            inactive = render(button, active=False)
                            self.assertTrue(differs(normal, inactive), 'Aurorae inactive SVG must be selected')
                            self.assertIsNotNone(button.renderer)
                        elif decoration['kind'] == 'breeze':
                            # The untouched corner must remain transparent: the Qt
                            # widget style must not paint a teal/rectangular underlay.
                            self.assertEqual(normal.pixelColor(0, 0).alpha(), 0)
                            self.assertEqual(hover.pixelColor(0, 0).alpha(), 0)
                            if kind == 'close':
                                self.assertEqual(normal.pixelColor(12, 8).alpha(), 0)
                                self.assertGreater(hover.pixelColor(12, 8).alpha(), 0)
                        button.close()

    def test_breeze_close_uses_kde_negative_colour_not_accent(self):
        class Config:
            class Format:
                IniFormat = object()

            def __init__(self, *args):
                pass

            def beginGroup(self, group):
                self.group = group

            def value(self, key, default=''):
                return {'ForegroundNegative': '218,68,83'}.get(key, default)

        palette = QPalette(self.window.palette())
        palette.setColor(QPalette.ColorRole.Highlight, QColor('#10c8c8'))
        with patch.object(frameless, 'QSettings', Config):
            self.assertEqual(frameless._kde_negative_color(palette), QColor(218, 68, 83))
            with patch.object(frameless, '_decoration_info', return_value={
                    'library': 'org.kde.breeze', 'theme': '', 'aurorae': None, 'kind': 'breeze'}):
                class RenderButton(frameless._CaptionButton):
                    def underMouse(self):
                        return True

                button = RenderButton('close', self.window._frameless_titlebar)
                button.setPalette(palette)
                button.show()
                self.app.processEvents()
                image = QImage(button.size(), QImage.Format.Format_ARGB32_Premultiplied)
                image.fill(Qt.GlobalColor.transparent)
                button.render(image)
                circle = image.pixelColor(button.width() // 2, 10)
                self.assertEqual(circle, QColor(218, 68, 83))
                self.assertNotEqual(circle, palette.color(QPalette.ColorRole.Highlight))
                button.close()

    def test_breeze_close_without_negative_role_does_not_use_accent(self):
        class Config:
            class Format:
                IniFormat = object()

            def __init__(self, *args):
                pass

            def beginGroup(self, group):
                self.group = group

            def value(self, key, default=''):
                return default

        palette = QPalette(self.window.palette())
        palette.setColor(QPalette.ColorRole.Highlight, QColor('#10c8c8'))
        with patch.object(frameless, 'QSettings', Config):
            close_color = frameless._kde_negative_color(palette)
        self.assertEqual(close_color, QColor('#da4453'))
        self.assertNotEqual(close_color, palette.color(QPalette.ColorRole.Highlight))

    def test_dolphin_titlebar_shading_transform_is_relative_and_palette_derived(self):
        base = self.window.palette().color(QPalette.ColorRole.Window)
        shaded = frameless._titlebar_surface_color(base)
        expected = base.darker(115)
        self.assertEqual(shaded, expected)
        self.assertEqual(shaded.alpha(), base.alpha())

    def test_titlebar_palette_foreground_contrasts_in_light_and_dark_schemes(self):
        def luminance(color):
            channels = [color.redF(), color.greenF(), color.blueF()]
            channels = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
                        for value in channels]
            return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

        for background, foreground in ((QColor('#eeeeee'), QColor('#202020')),
                                       (QColor('#292d34'), QColor('#f2f2f2'))):
            surface = frameless._titlebar_surface_color(background)
            high, low = sorted((luminance(surface), luminance(foreground)), reverse=True)
            self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5)

    def test_live_application_palette_change_reaches_title_and_controls(self):
        original = self.app.palette()
        palette = QPalette(original)
        palette.setColor(QPalette.ColorGroup.Active, QPalette.ColorRole.Window, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorGroup.Active, QPalette.ColorRole.WindowText, Qt.GlobalColor.black)
        self.app.setPalette(palette)
        self.app.processEvents()
        title = self.window.findChild(QLabel, 'framelessWindowTitle')
        close = self.window.findChild(QAbstractButton, 'captionClose')
        self.assertEqual(title.palette().color(QPalette.ColorRole.WindowText), QColor(Qt.GlobalColor.black))
        self.assertEqual(close.palette().color(QPalette.ColorRole.Window), QColor(Qt.GlobalColor.white))
        self.app.setPalette(original)
        self.app.processEvents()

    def test_standard_qt_style_does_not_request_blur(self):
        with patch.object(frameless, '_kvantum_policy', return_value={
                'active': False, 'supported': False, 'translucent': False, 'blur': False}), \
             patch.object(frameless._FramelessController, '_load_blur_bridge') as load_bridge, \
             patch.object(frameless, '_decoration_info', return_value={
                 'library': 'org.kde.breeze', 'theme': '', 'aurorae': None, 'kind': 'breeze'}):
            window = m.MainWindow()
        self.assertFalse(load_bridge.called)
        self.assertFalse(window.property('Kvantum.ManageBlurRegion'))
        window.close()
        window.deleteLater()
        self.app.processEvents()

    def test_breeze_and_oxygen_widget_styles_load_without_kvantum(self):
        available = {style.casefold() for style in frameless.QStyleFactory.keys()}
        self.assertIn('breeze', available)
        self.assertIn('oxygen', available)

    def test_all_edges_and_corners_dispatch_native_resize(self):
        controller = self.window._frameless_controller
        window = self.window
        w, h = window.width(), window.height()
        mx, my = w // 2, h // 2
        E = Qt.Edge
        cases = (
            (QPoint(0, my), E.LeftEdge), (QPoint(w-1, my), E.RightEdge),
            (QPoint(mx, 0), E.TopEdge), (QPoint(mx, h-1), E.BottomEdge),
            (QPoint(0, 0), E.LeftEdge | E.TopEdge),
            (QPoint(w-1, 0), E.RightEdge | E.TopEdge),
            (QPoint(0, h-1), E.LeftEdge | E.BottomEdge),
            (QPoint(w-1, h-1), E.RightEdge | E.BottomEdge),
        )
        for point, expected in cases:
            watched = window.childAt(point) or window._frameless_titlebar
            local = watched.mapFrom(window, point)
            global_point = window.mapToGlobal(point)
            move = QMouseEvent(QEvent.Type.MouseMove, QPointF(local), QPointF(global_point),
                               Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                               Qt.KeyboardModifier.NoModifier)
            QCoreApplication.sendEvent(watched, move)
            self.assertEqual(watched.cursor().shape(), controller._cursor_for_edges(expected))
            press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(local), QPointF(global_point),
                                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                                Qt.KeyboardModifier.NoModifier)
            with patch.object(controller, '_request_system_resize', return_value=True) as request:
                QCoreApplication.sendEvent(watched, press)
                self.assertTrue(request.called)
                self.assertEqual(request.call_args.args[0].value, expected.value)

    def test_maximize_restore_and_close_controls(self):
        bar = self.window._frameless_titlebar
        with patch.object(self.window, 'showMaximized') as maximize:
            bar.toggle_maximize()
            maximize.assert_called_once_with()
        with patch.object(self.window, 'isMaximized', return_value=True), \
             patch.object(self.window, 'showNormal') as restore:
            bar.toggle_maximize()
            restore.assert_called_once_with()
        self.window.close()
        self.assertFalse(self.window.isVisible())

    def test_blur_is_requested_before_first_show(self):
        calls = []
        backend_init = []
        order = []
        class FakeBlur:
            def __call__(self, pointer, enabled, radius):
                order.append('blur_request')
                calls.append((pointer, enabled, radius))
                return True
        class FakeInit:
            def __call__(self):
                order.append('backend_init')
                backend_init.append(any(
                    widget.windowTitle() == 'Batchlark' and not widget.isVisible()
                    for widget in QApplication.topLevelWidgets()
                ))
                return False
        library = type('FakeLibrary', (), {
            'batchlark_set_blur': FakeBlur(),
            'batchlark_initialize_effects': FakeInit(),
        })()
        with patch.object(frameless, '_kvantum_policy', return_value={
                    'active': True, 'supported': True, 'translucent': True, 'blur': True}), \
             patch.object(frameless, '_decoration_info', return_value={
                 'library': 'org.kde.breeze', 'theme': '', 'aurorae': None, 'kind': 'breeze'}), \
             patch.object(frameless.Path, 'exists', return_value=True), \
             patch.object(frameless.ctypes, 'CDLL', return_value=library):
            window = m.MainWindow()
        self.assertTrue(calls)
        self.assertEqual(order[0], 'backend_init')
        self.assertEqual(backend_init, [True], 'effects backend should initialize while the window is hidden')
        self.assertFalse(window.isVisible(), 'blur must be registered before show()')
        self.assertEqual(calls[0][2], frameless.CORNER_RADIUS)
        self.assertIsNotNone(window.windowHandle(), 'native surface should exist before show()')
        self.assertTrue(window.property('Kvantum.ManageBlurRegion'))
        window.deleteLater()
        self.app.processEvents()


class AudioConversionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_common_audio_extensions_and_video_extensions_are_accepted(self):
        for extension in ('.wma', '.mp3', '.wav', '.flac', '.aac', '.m4a', '.ogg', '.opus'):
            self.assertIn(extension, m.MEDIA_INPUT_TYPES)
        for extension in ('.mp4', '.mkv', '.webm', '.mov'):
            self.assertIn(extension, m.MEDIA_INPUT_TYPES)
        self.assertTrue(m.MEDIA_INPUT_TYPES.issuperset(m.AUDIO_TYPES))
        self.assertTrue(m.MEDIA_INPUT_TYPES.issuperset(m.VIDEO_TYPES))

    def test_audio_and_video_inputs_use_audio_stream_and_keep_supported_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / 'converted.mp3'
            for name in ('recording.wma', 'clip.mkv'):
                source = root / name
                command = m.audio_conversion_command(source, output, 'MP3',
                                                     'Balanced — 192 kbps')
                self.assertIn(str(source), command)
                self.assertEqual(command[command.index('-map') + 1], '0:a:0')
                self.assertIn('-vn', command)
                self.assertEqual(command[command.index('-map_metadata') + 1], '0')
                self.assertEqual(command[command.index('-map_metadata:s:a:0') + 1], '0:s:a:0')
                self.assertEqual(command[command.index('-map_chapters') + 1], '0')
                self.assertEqual(command[command.index('-b:a') + 1], '192k')
                self.assertEqual(command[-1], str(output))

    def test_lossless_formats_keep_existing_quality_control_semantics(self):
        source = Path('/tmp/input.wav')
        output = Path('/tmp/output.flac')
        command = m.audio_conversion_command(source, output, 'FLAC (lossless)',
                                             'High — 320 kbps')
        self.assertIn('flac', command)
        self.assertNotIn('-b:a', command)

    def test_mixed_audio_and_video_batch_runs_and_corrupt_input_does_not_stop_queue(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fake_ffmpeg = root / 'fake-ffmpeg'
            fake_ffmpeg.write_text(
                '#!/usr/bin/env python3\n'
                'import pathlib, sys\n'
                'args = sys.argv[1:]\n'
                'source = pathlib.Path(args[args.index("-i") + 1])\n'
                'output = pathlib.Path(args[-1])\n'
                'print("out_time_us=500000")\n'
                'if "corrupt" in source.name:\n'
                '    print("invalid media data")\n'
                '    raise SystemExit(1)\n'
                'output.write_bytes(b"converted")\n', encoding='utf-8')
            fake_ffmpeg.chmod(0o755)
            inputs = [root / 'song.wma', root / 'corrupt.mp4', root / 'clip.webm']
            for source in inputs:
                source.write_bytes(b'fixture')
            jobs = [m.Job(source, root / (source.stem + '.mp3'),
                          m.audio_conversion_command(source, root / (source.stem + '.mp3'),
                                                     'MP3', 'Balanced — 192 kbps',
                                                     str(fake_ffmpeg)), 1.0)
                    for source in inputs]
            worker = m.BatchWorker(jobs)
            successes, failures, progress = [], [], []
            worker.job_succeeded.connect(lambda index, output: successes.append((index, output)))
            worker.job_failed.connect(lambda index, detail: failures.append((index, detail)))
            worker.job_progress.connect(lambda index, value: progress.append((index, value)))
            worker.run()
            self.assertEqual([index for index, _ in successes], [0, 2])
            self.assertEqual([index for index, _ in failures], [1])
            self.assertIn('invalid media data', failures[0][1])
            self.assertTrue((root / 'song.mp3').is_file())
            self.assertTrue((root / 'clip.mp3').is_file())
            self.assertGreaterEqual(len(progress), 2)

    def test_outputs_cannot_resolve_to_any_queued_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / 'input.mp3'
            source.write_bytes(b'original')
            alias = source.parent / '.' / 'input.mp3'
            self.assertTrue(m.output_overwrites_input([source], [alias]))
            self.assertFalse(m.output_overwrites_input([source], [source.with_suffix('.flac')]))

    def test_audio_page_and_home_card_use_approved_copy_and_extensions(self):
        settings = m.QSettings('BatchlarkTests', 'AudioConversion')
        settings.clear()
        page = m.MediaPage(settings)
        heading = next(label for label in page.findChildren(QLabel)
                       if label.text() == 'Audio Converter')
        detail = next(label for label in page.findChildren(QLabel)
                      if label.text() == 'Convert audio files and extract audio from videos.')
        self.assertEqual(heading.text(), 'Audio Converter')
        self.assertIsNotNone(detail)
        self.assertTrue({'.wma', '.mp3', '.wav', '.flac', '.aac', '.m4a', '.ogg', '.opus'}
                        .issubset(page.extensions))
        home = m.HomePage()
        self.assertTrue(home.media_card.property('baseText').startswith(
            'Audio Converter\nConvert audio files and extract audio from videos.'))
        page.deleteLater()
        home.deleteLater()
        settings.clear()


class MainPageQuitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        settings_path = str(Path(self.temporary.name) / 'batchlark.ini')
        settings = m.QSettings(settings_path, m.QSettings.Format.IniFormat)
        settings.setValue('firstRunComplete', True)
        settings.sync()
        with patch.object(frameless, '_kwin_button_orders', return_value=('XI', 'A')), \
             patch.object(frameless, '_decoration_info', return_value={
                 'library': 'org.kde.breeze', 'theme': '', 'aurorae': None, 'kind': 'breeze'}):
            self.window = m.MainWindow(settings_path)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.media.worker = None
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.temporary.cleanup()

    def test_quit_button_and_ctrl_q_use_guarded_close_path(self):
        class FakeWorker:
            def __init__(self):
                self.cancel_calls = 0
                self.wait_results = [False, True]
                self.wait_timeouts = []

            def cancel(self):
                self.cancel_calls += 1

            def wait(self, timeout):
                self.wait_timeouts.append(timeout)
                return self.wait_results.pop(0)

        worker = FakeWorker()
        self.window.media.worker = worker
        quit_button = self.window.home.findChild(QAbstractButton, 'homeQuitButton')
        self.assertIsNotNone(quit_button)
        action = self.window.findChild(QAction, 'batchlarkQuitAction')
        self.assertIsNotNone(action)
        self.assertEqual(action.shortcut(), QKeySequence(QKeySequence.StandardKey.Quit))

        with patch.object(m.QMessageBox, 'question', return_value=m.QMessageBox.StandardButton.No) as ask:
            quit_button.click()
            self.app.processEvents()
            ask.assert_called_once()
        self.assertTrue(self.window.isVisible(), 'declining cancellation must leave the window open')
        self.assertEqual(worker.cancel_calls, 0)

        with patch.object(m.QMessageBox, 'question', return_value=m.QMessageBox.StandardButton.Yes):
            action.trigger()
            self.app.processEvents()
        self.assertTrue(self.window.isVisible(), 'a worker that has not stopped must keep the window open')
        self.assertEqual(worker.cancel_calls, 1)
        self.assertEqual(worker.wait_timeouts, [3000])

        with patch.object(m.QMessageBox, 'question', return_value=m.QMessageBox.StandardButton.Yes):
            action.trigger()
            self.app.processEvents()
        self.assertFalse(self.window.isVisible(), 'the close is accepted after the worker stops')
        self.assertEqual(worker.cancel_calls, 2)
        self.assertEqual(worker.wait_timeouts, [3000, 3000])

    def test_converter_card_columns_have_equal_stretch(self):
        grid = self.window.home.findChild(QGridLayout)
        self.assertIsNotNone(grid)
        self.assertEqual(grid.columnStretch(0), grid.columnStretch(1))
        self.assertGreater(grid.columnStretch(0), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
