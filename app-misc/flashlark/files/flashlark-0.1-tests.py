import builtins
import copy
import importlib.util
import io
import os
import sys
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, mock_open
os.environ['QT_QPA_PLATFORM'] = 'offscreen'

spec = importlib.util.spec_from_file_location('flashlark', Path(__file__).with_name('flashlark-0.1.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
frameless_spec = importlib.util.spec_from_file_location(
    'flashlark_frameless', Path(__file__).with_name('flashlark_frameless.py'))
frameless = importlib.util.module_from_spec(frameless_spec)
sys.modules['flashlark_frameless'] = frameless
frameless_spec.loader.exec_module(frameless)

class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.disk = {'path':'/dev/test-flashlark', 'maj:min':'8:16', 'type':'disk',
                     'diskseq':99,'size':100000,'mountpoints':[], 'fstype': None}
        self.image = tempfile.TemporaryFile()
        self.image.write(b'abc')
        self.image.flush()

    def tearDown(self):
        self.image.close()

    def validate(self, disk=None):
        disk = self.disk if disk is None else disk
        with patch.object(m,'available_devices',return_value=[disk]), \
             patch.object(Path,'iterdir',return_value=iter([])), \
             patch.object(m.subprocess,'run',return_value=SimpleNamespace(stdout='overlay\n')), \
             patch.object(m,'open',mock_open(read_data='Filename Type Size Used Priority\n'),create=True):
            return m.validate_target(self.disk['path'],99,'/tmp/image',self.image)

    def test_valid_unmounted(self):
        self.assertEqual(self.validate()['diskseq'],99)

    def test_reassigned_device(self):
        d=copy.deepcopy(self.disk); d['diskseq']=100
        with self.assertRaisesRegex(RuntimeError,'identity changed'):
            self.validate(d)

    def test_system_mounts(self):
        for mount in ['/', '/boot', '/run/live/medium', '/home', '/mnt/data', '[SWAP]']:
            with self.subTest(mount=mount):
                d=copy.deepcopy(self.disk); d['mountpoints']=[mount]
                with self.assertRaisesRegex(RuntimeError,'outside removable'):
                    self.validate(d)

    def test_complex_signatures(self):
        for signature in ['btrfs','zfs_member','linux_raid_member','LVM2_member','crypto_LUKS']:
            with self.subTest(signature=signature):
                d=copy.deepcopy(self.disk); d['fstype']=signature
                with self.assertRaisesRegex(RuntimeError,'protected storage'):
                    self.validate(d)

    def test_missing_swap_information(self):
        with patch.object(m,'available_devices',return_value=[self.disk]), \
             patch.object(Path,'iterdir',return_value=iter([])), \
             patch.object(m,'open',side_effect=OSError('no swap info'),create=True):
            with self.assertRaises(OSError):
                m.validate_target(self.disk['path'],99,'/tmp/image',self.image)

    def test_partial_read_and_eof(self):
        stream=io.BytesIO(b'abcdef')
        self.assertEqual(m.read_exact(lambda n:stream.read(min(2,n)),6),b'abcdef')
        with self.assertRaisesRegex(RuntimeError,'Unexpected end'):
            m.read_exact(stream.read,1)

    def test_reassigned_mount(self):
        d=copy.deepcopy(self.disk); d['mountpoints']=['/run/media/test/USB']
        with patch.object(m,'disk_sequence',return_value=99), \
             patch.object(m.subprocess,'run',return_value=SimpleNamespace(stdout='8:32\n')) as run:
            with self.assertRaisesRegex(RuntimeError,'Mount no longer belongs'):
                m.unmount_target(d)
            self.assertEqual(run.call_count,1)

    def test_activity_parses_kernel_sectors(self):
        self.assertEqual(m.parse_disk_activity('0 0 10 0 0 0 20 0 3 0 0'),
                         (5120, 10240, 3))
        with self.assertRaises(ValueError):
            m.parse_disk_activity('0 0 0')

    def test_activity_rates(self):
        previous = (512, 1024, 0)
        current = (1536, 5120, 2)
        self.assertEqual(m.disk_activity_rates(previous, current, 2), (512, 2048))
        self.assertEqual(m.disk_activity_rates(current, current, 1), (0, 0))
        with self.assertRaises(ValueError):
            m.disk_activity_rates(current, previous, 2)
        with self.assertRaises(ValueError):
            m.disk_activity_rates(previous, current, 0)

    def test_activity_refuses_reassigned_device(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)
            (path / 'diskseq').write_text('99')
            (path / 'stat').write_text('0 0 1 0 0 0 2 0 0 0 0')
            self.assertEqual(m.read_disk_activity(path, 99), (512, 1024, 0))
            (path / 'diskseq').write_text('100')
            with self.assertRaisesRegex(RuntimeError, 'identity changed'):
                m.read_disk_activity(path, 99)
            with patch.object(Path, 'read_text', side_effect=['99', '0 0 1 0 0 0 2 0 0 0 0', '100']):
                with self.assertRaisesRegex(RuntimeError, 'during sampling'):
                    m.read_disk_activity(path, 99)

    def test_worker_descriptor_checks_and_roundtrip(self):
        # All output opens are redirected to an ordinary temporary file.
        # No real /dev path is opened. The block identity and ioctl are mocked.
        with tempfile.TemporaryDirectory() as tmp:
            image=Path(tmp)/'in'; output=Path(tmp)/'out'
            image.write_bytes(b'flashlark test' * 1000); output.write_bytes(b'\0'*20000)
            real_open=os.open; real_fstat=os.fstat
            outfd=None
            def fake_open(path, flags, *args):
                nonlocal outfd
                if str(path)==self.disk['path']:
                    outfd=real_open(output,os.O_RDWR)
                    return outfd
                return real_open(path,flags,*args)
            def fake_fstat(fd):
                if fd==outfd:
                    return SimpleNamespace(st_mode=stat.S_IFBLK,st_rdev=os.makedev(8,16))
                return real_fstat(fd)
            for sequence in [100,99]:
                with patch.object(m.os,'geteuid',return_value=0), \
                     patch.object(m,'validate_target',return_value=self.disk), \
                     patch.object(m,'unmount_target'), \
                     patch.object(m.os,'open',side_effect=fake_open), \
                     patch.object(m.os,'fstat',side_effect=fake_fstat), \
                     patch.object(m,'ioctl_u64',side_effect=lambda fd,op: sequence if op==m.BLKGETDISKSEQ else 20000), \
                     patch.object(m,'emit') as emit:
                    if sequence==100:
                        with self.assertRaisesRegex(RuntimeError,'disk has changed'):
                            m.worker(str(image),self.disk['path'],99,True)
                        self.assertEqual(output.read_bytes(),b'\0'*20000)
                    else:
                        m.worker(str(image),self.disk['path'],99,True)
                        self.assertEqual(output.read_bytes()[:image.stat().st_size],image.read_bytes())
                        phases = [call.kwargs['phase'] for call in emit.call_args_list
                                  if call.args[0] == 'phase']
                        self.assertEqual(phases, ['flush', 'verify'])
                        self.assertEqual(emit.call_args_list[-1].args[0], 'complete')


class WindowLifecycleTests(unittest.TestCase):
    def test_actual_flashlark_window_survives_show_and_destroys_cleanly(self):
        from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication, QAbstractButton, QLabel, QWidget

        # gui() defines Window locally; intercept the event loop after its
        # constructor and show call, returning the actual application window.
        captured = {}
        def capture_exit(_code=0):
            return None

        try:
            with patch.object(sys, 'exit', side_effect=capture_exit), \
                 patch.object(QApplication, 'exec', return_value=0), \
                 patch.object(m, 'available_devices', return_value=[]), \
                 patch.object(frameless, '_kwin_button_orders', return_value=('X', 'IA')):
                m.gui()
        finally:
            pass

        for widget in QApplication.instance().topLevelWidgets():
            if widget.windowTitle() == 'Flashlark — USB Image Writer':
                captured['window'] = widget
                break
        self.assertIn('window', captured, 'Flashlark window was not created')
        window = captured['window']
        app = QApplication.instance()
        for _ in range(5):
            app.processEvents()
        self.assertTrue(window.isVisible(), 'Flashlark hid after its initial show()')
        self.assertGreater(window.width(), 100)
        self.assertGreater(window.height(), 100)
        self.assertEqual(window.windowOpacity(), 1.0)
        self.assertGreater(window.maximumSize().width(), window.width())
        self.assertGreater(window.maximumSize().height(), window.height())

        titlebar = window.findChild(QWidget, 'flashlarkTitleBar')
        title = window.findChild(QLabel, 'framelessWindowTitle')
        self.assertIsNotNone(titlebar)
        self.assertEqual(titlebar.height(), 32)
        self.assertEqual(title.text(), 'Flashlark — USB Image Writer')
        for name in ('captionClose', 'captionMinimize', 'captionMaximizeRestore'):
            button = window.findChild(QAbstractButton, name)
            self.assertIsNotNone(button)
            self.assertTrue(button.isVisible(), f'{name} is missing from KWin button layout')
            self.assertEqual(button.size().width(), 46)
            self.assertEqual(button.size().height(), 32)
        close_button = window.findChild(QAbstractButton, 'captionClose')
        minimize_button = window.findChild(QAbstractButton, 'captionMinimize')
        maximize_button = window.findChild(QAbstractButton, 'captionMaximizeRestore')
        self.assertLess(close_button.x(), minimize_button.x())
        self.assertLess(minimize_button.x(), maximize_button.x())
        self.assertTrue(window.testAttribute(__import__('PySide6').QtCore.Qt.WidgetAttribute.WA_TranslucentBackground))
        self.assertEqual(window.centralWidget().objectName(), 'flashlarkTitleBarHost')
        self.assertFalse(window.centralWidget().autoFillBackground())
        self.assertTrue(window._frameless_corner_mask.rounded)
        content = window.centralWidget().layout().itemAt(1).widget()
        self.assertIsNotNone(content)
        self.assertIs(window.image_input.window(), window)
        self.assertIs(window.start_button.window(), window)
        self.assertTrue(content.isAncestorOf(window.image_input))
        self.assertTrue(content.isAncestorOf(window.start_button))
        self.assertIsNotNone(window._frameless_controller)
        self.assertIsNotNone(window._frameless_corner_mask)

        # Native resize hit-testing must include every edge and corner and use
        # global mouse coordinates, including when the event lands on a child.
        controller = window._frameless_controller
        width, height = window.width(), window.height()
        middle_x, middle_y = width // 2, height // 2
        edges = Qt.Edge
        resize_points = (
            (QPoint(0, middle_y), edges.LeftEdge),
            (QPoint(width - 1, middle_y), edges.RightEdge),
            (QPoint(middle_x, 0), edges.TopEdge),
            (QPoint(middle_x, height - 1), edges.BottomEdge),
            (QPoint(0, 0), edges.LeftEdge | edges.TopEdge),
            (QPoint(width - 1, 0), edges.RightEdge | edges.TopEdge),
            (QPoint(0, height - 1), edges.LeftEdge | edges.BottomEdge),
            (QPoint(width - 1, height - 1), edges.RightEdge | edges.BottomEdge),
        )
        for point, expected_edges in resize_points:
            with self.subTest(resize_point=(point.x(), point.y())):
                # Deliver to the child actually under the perimeter point so
                # QApplication's event filter sees realistic child delivery.
                watched = window.childAt(point) or titlebar
                local = watched.mapFrom(window, point)
                global_point = window.mapToGlobal(point)
                move_event = QMouseEvent(
                    QEvent.Type.MouseMove, QPointF(local), QPointF(global_point),
                    Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                    Qt.KeyboardModifier.NoModifier)
                QCoreApplication.sendEvent(watched, move_event)
                self.assertEqual(watched.cursor().shape(), controller._cursor_for_edges(expected_edges))
                event = QMouseEvent(
                    QEvent.Type.MouseButtonPress, QPointF(local), QPointF(global_point),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier)
                with patch.object(controller, '_request_system_resize', return_value=True) as request:
                    QCoreApplication.sendEvent(watched, event)
                    self.assertTrue(request.called, 'Mouse press did not reach the application event filter')
                    self.assertEqual(request.call_args.args[0].value, expected_edges.value)

        # The controller is also a QWidget watched by the application filter;
        # its parent-window reference must not shadow QWidget.window().
        local = controller.mapFrom(window, QPoint(0, middle_y))
        global_point = window.mapToGlobal(QPoint(0, middle_y))
        event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(local), QPointF(global_point),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
        with patch.object(controller, '_request_system_resize', return_value=True) as request:
            QCoreApplication.sendEvent(controller, event)
            self.assertTrue(request.called)

        window.resize(width + 24, height + 18)
        app.processEvents()
        self.assertEqual(controller.geometry(), window.rect())
        self.assertEqual(window._frameless_corner_mask.geometry(), window.rect())

        rendered = window.grab().toImage()
        input_center = window.image_input.mapTo(window, window.image_input.rect().center())
        control_pixel = rendered.pixelColor(input_center)
        self.assertGreater(control_pixel.alpha(), 0,
                           'The image input should remain an opaque readable control')
        self.assertGreater(control_pixel.red() + control_pixel.green() + control_pixel.blue(), 0)

        window.close()
        window.deleteLater()
        for _ in range(5):
            QCoreApplication.sendPostedEvents(None, 0)
            QCoreApplication.processEvents()
        self.assertFalse(window.isVisible())

if __name__=='__main__':
    unittest.main(verbosity=2)
