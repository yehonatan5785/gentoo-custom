import importlib.util
import os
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

from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication, QAbstractButton, QLabel, QWidget


class WindowLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')

    def setUp(self):
        self.settings = m.QSettings('BatchlarkTests', 'WindowLifecycle')
        self.settings.clear()
        self.settings.setValue('firstRunComplete', True)
        with patch.object(frameless, '_kwin_button_orders', return_value=('XI', 'A')):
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
        self.assertEqual(bar.height(), 32)
        self.assertEqual(title.text(), 'Batchlark')
        self.assertEqual(self.window.centralWidget().objectName(), 'batchlarkTitleBarHost')
        self.assertIs(self.window.pages.parent(), self.window.centralWidget())
        self.assertIs(self.window.home.window(), self.window)
        self.assertTrue(self.window._frameless_corner_mask.rounded)
        self.assertTrue(self.window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
        close = self.window.findChild(QAbstractButton, 'captionClose')
        minimize = self.window.findChild(QAbstractButton, 'captionMinimize')
        maximize = self.window.findChild(QAbstractButton, 'captionMaximizeRestore')
        self.assertLess(close.x(), minimize.x())
        self.assertLess(minimize.x(), maximize.x())
        self.assertTrue(all(button.isVisible() for button in (close, minimize, maximize)))
        controller = self.window._frameless_controller
        self.assertIsNotNone(controller)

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
        with patch.object(frameless.Path, 'exists', return_value=True), \
             patch.object(frameless.ctypes, 'CDLL', return_value=library):
            window = m.MainWindow()
        self.assertTrue(calls)
        self.assertEqual(order[0], 'backend_init')
        self.assertEqual(backend_init, [True], 'effects backend should initialize while the window is hidden')
        self.assertFalse(window.isVisible(), 'blur must be registered before show()')
        self.assertEqual(calls[0][2], frameless.CORNER_RADIUS)
        self.assertIsNotNone(window.windowHandle(), 'native surface should exist before show()')
        window.deleteLater()
        self.app.processEvents()


if __name__ == '__main__':
    unittest.main(verbosity=2)
