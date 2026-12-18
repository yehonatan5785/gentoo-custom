"""Reusable PyQt6 frameless titlebar pattern for Batchlark, adapted from Flashlark 0.1.

This implementation carries Flashlark 0.1 compositor and lifecycle fixes.
"""

import ctypes
import os
from pathlib import Path

from PyQt6.QtCore import Qt, QEvent, QStandardPaths, QSize, QSettings, QTimer, QPointF, QRectF
from PyQt6.QtGui import QIcon, QPainter, QPainterPath, QPalette
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (QAbstractButton, QApplication, QHBoxLayout,
                               QVBoxLayout, QLabel, QSizePolicy, QStyleFactory,
                               QWidget)


BAR_HEIGHT = 32
BUTTON_WIDTH = 46
CORNER_RADIUS = 8
RESIZE_MARGIN = 6
# Keep these effects independent so rendering can be isolated if a platform
# compositor behaves differently from the Qt offscreen test backend.
ENABLE_TRANSLUCENT_SURFACES = True
ENABLE_ROUNDED_CORNERS = True


def _enum(owner, name, scoped=None):
    """Return Qt enum values across PySide6 and PyQt6."""
    if hasattr(owner, name):
        return getattr(owner, name)
    return getattr(getattr(owner, scoped), name)


def _kwin_button_orders():
    settings = QSettings(str(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.ConfigLocation)) + '/kwinrc', QSettings.Format.IniFormat)
    settings.beginGroup('org.kde.kdecoration2')
    has_left = settings.contains('ButtonsOnLeft')
    has_right = settings.contains('ButtonsOnRight')
    left = settings.value('ButtonsOnLeft', '')
    right = settings.value('ButtonsOnRight', '')
    if isinstance(left, list):
        left = ''.join(left)
    if isinstance(right, list):
        right = ''.join(right)
    if not has_left and not has_right:
        right = 'IAX'
    return str(left), str(right)


def _decoration_theme():
    settings = QSettings(str(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.ConfigLocation)) + '/kwinrc', QSettings.Format.IniFormat)
    settings.beginGroup('org.kde.kdecoration2')
    library = str(settings.value('library', ''))
    theme = str(settings.value('theme', ''))
    is_aurorae = 'aurorae' in library.lower() or theme.startswith('__aurorae__svg__')
    name = theme.removeprefix('__aurorae__svg__')
    if is_aurorae and name in {'FrostDark', 'FrostDarkLeft', 'FrostLight', 'FrostLightLeft'}:
        return name
    return None


def _kvantum_theme():
    """Read Kvantum's active theme name (the INI [General] group is root)."""
    config = Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.ConfigLocation)) / 'Kvantum' / 'kvantum.kvconfig'
    settings = QSettings(str(config), QSettings.Format.IniFormat)
    return str(settings.value('theme', '')).strip()


def _kvantum_window_opacity():
    """Return the selected Kvantum theme's configured window opacity."""
    theme = _kvantum_theme()
    if not theme:
        return 1.0
    relative = f'Kvantum/{theme}/{theme}.kvconfig'
    config_path = Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.ConfigLocation)) / relative
    path = str(config_path) if config_path.is_file() else QStandardPaths.locate(
        QStandardPaths.StandardLocation.GenericDataLocation, relative)
    if not path:
        return 1.0
    settings = QSettings(path, QSettings.Format.IniFormat)
    settings.beginGroup('General')
    if not settings.value('translucent_windows', False, type=bool):
        return 1.0
    try:
        reduction = min(100, max(0, int(settings.value('reduce_window_opacity', 0))))
    except (TypeError, ValueError):
        reduction = 0
    return (100 - reduction) / 100


def _active_frost_theme():
    decoration = _decoration_theme()
    if decoration:
        return decoration
    app = QApplication.instance()
    if app is not None and app.style().objectName().casefold().startswith('kvantum'):
        theme = _kvantum_theme()
        if theme in {'FrostDark', 'FrostLight'}:
            return theme
    return None


def apply_user_qt_style(app):
    """Honor KDE's widgetStyle, or the selected Kvantum theme if none is set."""
    if os.environ.get('QT_STYLE_OVERRIDE'):
        return

    config = Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.ConfigLocation)) / 'kdeglobals'
    settings = QSettings(str(config), QSettings.Format.IniFormat)
    settings.beginGroup('KDE')
    requested = str(settings.value('widgetStyle', '')).strip()

    if not requested:
        # The active theme in kvantum.kvconfig is an explicit user selection.
        # KDE's platform plugin can supply Breeze as its fallback even when no
        # KDE/widgetStyle preference exists, so prefer Kvantum in that case.
        # An explicit foreign platform theme remains the user's style choice.
        platform_theme = os.environ.get('QT_QPA_PLATFORMTHEME', '').casefold()
        if _kvantum_theme() and platform_theme in {'', 'kde', 'kdeplasma'}:
            requested = 'kvantum'
    if not requested:
        return

    styles = QStyleFactory.keys()
    match = next((style for style in styles if style.casefold() == requested.casefold()), None)
    if match and app.style().objectName().casefold() != match.casefold():
        style = QStyleFactory.create(match)
        if style is not None:
            app.setStyle(style)


class _CaptionButton(QAbstractButton):
    def __init__(self, kind, parent):
        super().__init__(parent)
        self.kind = kind
        self.side = 'right'
        self.maximized = False
        self.active = True
        self.corner = None
        self.renderer = None
        self.fallback = QIcon()
        self.setFocusPolicy(_enum(Qt, 'NoFocus', 'FocusPolicy'))
        self.setCursor(_enum(Qt, 'ArrowCursor', 'CursorShape'))
        if ENABLE_TRANSLUCENT_SURFACES:
            self.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
            self.setAttribute(_enum(Qt, 'WA_NoSystemBackground', 'WidgetAttribute'))
        self.setFixedSize(BUTTON_WIDTH, BAR_HEIGHT)
        self.setObjectName({'close': 'captionClose', 'minimize': 'captionMinimize',
                            'maximize': 'captionMaximizeRestore'}[kind])
        self.reload()

    def sizeHint(self):
        return QSize(BUTTON_WIDTH, BAR_HEIGHT)

    def reload(self):
        theme = _active_frost_theme()
        dark = QApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128
        if theme:
            base = theme.removesuffix('Left')
            directory = base + ('Left' if self.side == 'left' else '')
        else:
            directory = ('FrostDark' if dark else 'FrostLight') + ('Left' if self.side == 'left' else '')
        if theme:
            filename = {'close': 'close', 'minimize': 'minimize',
                        'maximize': 'restore' if self.maximized else 'maximize'}[self.kind]
            path = QStandardPaths.locate(QStandardPaths.StandardLocation.GenericDataLocation,
                                         f'aurorae/themes/{directory}/{filename}.svg')
            if path:
                renderer = QSvgRenderer(path)
                if renderer.isValid():
                    self.renderer = renderer
                    self.update()
                    return
        self.renderer = None
        icon_name = {'close': 'window-close', 'minimize': 'window-minimize',
                     'maximize': 'window-restore' if self.maximized else 'window-maximize'}[self.kind]
        self.fallback = QIcon.fromTheme(icon_name)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rendered = False
        if self.renderer:
            state = 'pressed' if self.isDown() else 'hover' if self.underMouse() else 'active'
            if not self.active:
                state = 'inactive-center' if state == 'active' else state + '-inactive-center'
            else:
                state += '-center'
            if self.renderer.elementExists(state):
                self.renderer.render(painter, state, QRectF(self.rect()))
                rendered = True
        if not rendered:
            if self.underMouse() or self.isDown():
                color = self.palette().color(QPalette.ColorRole.WindowText)
                color.setAlpha(55 if self.isDown() else 28)
                painter.setPen(_enum(Qt, 'NoPen', 'PenStyle'))
                painter.setBrush(color)
                painter.drawRoundedRect(9, 2, 28, 28, 8, 8)
            icon_rect = self.rect().adjusted(11, 7, -11, -7)
            if not self.fallback.isNull():
                self.fallback.paint(painter, icon_rect, _enum(Qt, 'AlignCenter', 'AlignmentFlag'))
            else:
                # Some KDE/Kvantum icon themes omit the freedesktop window
                # action names. Keep controls visible with simple glyphs.
                foreground = self.palette().color(QPalette.ColorRole.WindowText)
                pen = painter.pen()
                pen.setColor(foreground)
                pen.setWidthF(1.7)
                painter.setPen(pen)
                glyph = QPainterPath()
                r = icon_rect.adjusted(5, 3, -5, -3)
                if self.kind == 'close':
                    glyph.moveTo(QPointF(r.topLeft())); glyph.lineTo(QPointF(r.bottomRight()))
                    glyph.moveTo(QPointF(r.topRight())); glyph.lineTo(QPointF(r.bottomLeft()))
                elif self.kind == 'minimize':
                    glyph.moveTo(r.left(), r.bottom()); glyph.lineTo(r.right(), r.bottom())
                elif self.maximized:
                    glyph.addRect(QRectF(r.adjusted(2, 0, 0, -2)))
                    glyph.addRect(QRectF(r.adjusted(0, 2, -2, 0)))
                else:
                    glyph.addRect(QRectF(r))
                painter.drawPath(glyph)
        if self.corner:
            cut = QPainterPath()
            x = 0 if self.corner == 'left' else self.width() - CORNER_RADIUS
            cx = 0 if self.corner == 'left' else self.width() - 2 * CORNER_RADIUS
            box = QPainterPath(); box.addRect(x, 0, CORNER_RADIUS, CORNER_RADIUS)
            circle = QPainterPath(); circle.addEllipse(cx, 0, 2 * CORNER_RADIUS, 2 * CORNER_RADIUS)
            cut = box.subtracted(circle)
            painter.fillPath(cut, _enum(Qt, 'transparent', 'GlobalColor'))


class _TitleBarHost(QWidget):
    """Paint only the window surface; child text and controls stay opaque."""

    def paintEvent(self, event):
        app = QApplication.instance()
        style = app.style() if app is not None else self.style()
        color = self.palette().color(QPalette.ColorRole.Window)
        if style.objectName().casefold().startswith('kvantum') and _kvantum_theme():
            # Match the active theme's own reduce_window_opacity setting on
            # the background surface only. Text and controls are child widgets
            # and keep their normal fully opaque palette colors.
            color.setAlphaF(color.alphaF() * _kvantum_window_opacity())
        else:
            # Styles without a configured Kvantum surface need a palette-backed
            # opaque fallback so the window cannot disappear into the desktop.
            color.setAlpha(255)
        painter = QPainter(self)
        painter.fillRect(self.rect(), color)


class FramelessTitleBar(QWidget):
    """32 px titlebar with KWin ordered controls and native compositor gestures."""

    def __init__(self, window, title, parent=None):
        super().__init__(parent or window)
        self._window = window
        self.setObjectName('batchlarkTitleBar')
        self.setFixedHeight(BAR_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        if ENABLE_TRANSLUCENT_SURFACES:
            self.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
            self.setAttribute(_enum(Qt, 'WA_StyledBackground', 'WidgetAttribute'))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.buttons = {key: _CaptionButton(key, self)
                        for key in ('close', 'minimize', 'maximize')}
        self.buttons['close'].clicked.connect(window.close)
        self.buttons['minimize'].clicked.connect(window.showMinimized)
        self.buttons['maximize'].clicked.connect(self.toggle_maximize)
        left_order, right_order = _kwin_button_orders()
        self.left = self._ordered_buttons(left_order, 'left')
        self.right = self._ordered_buttons(right_order, 'right')
        placed = set(self.left + self.right)
        for key, button in self.buttons.items():
            button.setVisible(button in placed)
        if self.left:
            self.left[0].corner = 'left'; self.left[0].update()
        if self.right:
            self.right[-1].corner = 'right'; self.right[-1].update()
        for button in self.left:
            layout.addWidget(button)
        if self.left:
            layout.addSpacing(8)
        self.label = QLabel(title, self)
        self.label.setObjectName('framelessWindowTitle')
        self.label.setAlignment(_enum(Qt, 'AlignCenter', 'AlignmentFlag'))
        self.label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.label, 1)
        if self.right:
            layout.addSpacing(8)
        for button in self.right:
            layout.addWidget(button)
        window.installEventFilter(self)
        self.update_state()

    def _ordered_buttons(self, order, side):
        # KWin symbols: X=close, I=minimize, A=maximize; ignore menu/spacer.
        mapping = {'X': 'close', 'I': 'minimize', 'A': 'maximize'}
        found = []
        for char in order:
            key = mapping.get(char.upper())
            if key and key not in found:
                found.append(key)
        result = [self.buttons[key] for key in found]
        for button in result:
            button.side = side
            button.reload()
        return result

    def update_state(self):
        maximized = self._window.isMaximized()
        for button in self.buttons.values():
            button.active = self._window.isActiveWindow()
            if button.kind == 'maximize' and button.maximized != maximized:
                button.maximized = maximized
                button.reload()
            else:
                button.update()

    def toggle_maximize(self):
        self._window.showNormal() if self._window.isMaximized() else self._window.showMaximized()

    def eventFilter(self, obj, event):
        if obj is self._window and event.type() in (
                _enum(QEvent, 'WindowStateChange', 'Type'),
                _enum(QEvent, 'ActivationChange', 'Type')):
            self.update_state()
        return False

    def _edges(self, point):
        margin = RESIZE_MARGIN
        edges = _enum(Qt, 'Edge', 'Edge')(0)
        if point.x() <= margin: edges |= _enum(Qt, 'LeftEdge', 'Edge')
        elif point.x() >= self._window.width() - margin: edges |= _enum(Qt, 'RightEdge', 'Edge')
        if point.y() <= margin: edges |= _enum(Qt, 'TopEdge', 'Edge')
        if point.y() >= self._window.height() - margin: edges |= _enum(Qt, 'BottomEdge', 'Edge')
        return edges

    def mousePressEvent(self, event):
        if event.button() == _enum(Qt, 'LeftButton', 'MouseButton') and not self._window.isMaximized():
            handle = self._window.windowHandle()
            global_pos = event.globalPosition().toPoint()
            point = self._window.mapFromGlobal(global_pos)
            edges = self._edges(point)
            if edges and handle:
                handle.startSystemResize(edges)
            elif handle:
                handle.startSystemMove()

    def mouseMoveEvent(self, event):
        if self._window.isMaximized() or self._window.isFullScreen():
            self.unsetCursor()
            return
        point = self._window.mapFromGlobal(event.globalPosition().toPoint())
        edges = self._edges(point)
        if edges:
            controller = getattr(self._window, '_frameless_controller', None)
            if controller is not None:
                self.setCursor(controller._cursor_for_edges(edges))
        else:
            self.unsetCursor()

    def mouseDoubleClickEvent(self, event):
        if event.button() == _enum(Qt, 'LeftButton', 'MouseButton'):
            self.toggle_maximize()


class _CornerMask(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
        self.setAttribute(_enum(Qt, 'WA_NoSystemBackground', 'WidgetAttribute'))
        self.setAttribute(_enum(Qt, 'WA_TransparentForMouseEvents', 'WidgetAttribute'))
        self.setAttribute(_enum(Qt, 'WA_AlwaysStackOnTop', 'WidgetAttribute'))
        self.rounded = True

    def setRounded(self, rounded):
        if self.rounded != rounded:
            self.rounded = rounded
            self.update()

    def paintEvent(self, event):
        if not self.rounded:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        w, h, r = self.width(), self.height(), CORNER_RADIUS
        for x, y, cx, cy in ((0, 0, 0, 0), (w-r, 0, w-2*r, 0),
                             (0, h-r, 0, h-2*r), (w-r, h-r, w-2*r, h-2*r)):
            box = QPainterPath(); box.addRect(x, y, r, r)
            circle = QPainterPath(); circle.addEllipse(cx, cy, 2*r, 2*r)
            painter.fillPath(box.subtracted(circle), _enum(Qt, 'transparent', 'GlobalColor'))


class _FramelessController(QWidget):
    def __init__(self, window, titlebar):
        super().__init__(window)
        self._window = window
        self.titlebar = titlebar
        self._blur_api = None
        self._blur_library = None
        self._initialize_effects = None
        self._cursor_widget = None
        self._last_resize_result = None
        self._load_blur_bridge()
        self.mask = None
        if ENABLE_ROUNDED_CORNERS:
            self.mask = _CornerMask(window)
            self.mask.setGeometry(window.rect())
            self.mask.show()
            self.mask.raise_()
        self.setAttribute(_enum(Qt, 'WA_TransparentForMouseEvents', 'WidgetAttribute'))
        window.setMouseTracking(True)
        for child in window.findChildren(QWidget):
            child.setMouseTracking(True)
        window.installEventFilter(self)
        QApplication.instance().installEventFilter(self)
        # The application-wide filter must be removed before its watched
        # widgets are destroyed. QObject ownership alone does not unregister
        # an event filter installed on QApplication.
        window.destroyed.connect(self._window_destroyed)

    def _window_destroyed(self, _object=None):
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    def _cursor_for_edges(self, edges):
        left = bool(edges & _enum(Qt, 'LeftEdge', 'Edge'))
        right = bool(edges & _enum(Qt, 'RightEdge', 'Edge'))
        top = bool(edges & _enum(Qt, 'TopEdge', 'Edge'))
        bottom = bool(edges & _enum(Qt, 'BottomEdge', 'Edge'))
        if (left and top) or (right and bottom):
            return _enum(Qt, 'SizeFDiagCursor', 'CursorShape')
        if (right and top) or (left and bottom):
            return _enum(Qt, 'SizeBDiagCursor', 'CursorShape')
        if left or right:
            return _enum(Qt, 'SizeHorCursor', 'CursorShape')
        if top or bottom:
            return _enum(Qt, 'SizeVerCursor', 'CursorShape')
        return _enum(Qt, 'ArrowCursor', 'CursorShape')

    def _clear_resize_cursor(self):
        if self._cursor_widget is not None:
            self._cursor_widget.unsetCursor()
            self._cursor_widget = None

    def _request_system_resize(self, edges):
        handle = self._window.windowHandle()
        if handle is None:
            self._last_resize_result = False
        else:
            self._last_resize_result = bool(handle.startSystemResize(edges))
        return self._last_resize_result

    def _restore_translucent_surface(self):
        if not ENABLE_TRANSLUCENT_SURFACES or not self._window.isVisible():
            return
        # KDE style polishing can re-enable styled backgrounds after the
        # translucency attributes were set during construction. Clear those
        # fills after the first Show so the host's theme-derived paint is the
        # only background surface and the content remains alpha-capable.
        host = self._window.centralWidget()
        content = host.layout().itemAt(1).widget() if host and host.layout() else None
        for surface in (self._window, host, content):
            if surface is None:
                continue
            surface.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
            surface.setAttribute(_enum(Qt, 'WA_NoSystemBackground', 'WidgetAttribute'))
            surface.setAttribute(_enum(Qt, 'WA_StyledBackground', 'WidgetAttribute'), False)
            surface.setAutoFillBackground(False)
            surface.update()

    def _load_blur_bridge(self):
        if self._blur_api is not None:
            return self._blur_api is not False
        library_path = Path(__file__).with_name('libbatchlark_kwin_blur.so')
        if not library_path.exists():
            self._blur_api = False
            return False
        try:
            from PyQt6.sip import unwrapinstance
            self._blur_library = ctypes.CDLL(str(library_path))
            self._initialize_effects = self._blur_library.batchlark_initialize_effects
            self._initialize_effects.argtypes = ()
            self._initialize_effects.restype = ctypes.c_bool
            self._blur_api = self._blur_library.batchlark_set_blur
            self._blur_api.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_int)
            self._blur_api.restype = ctypes.c_bool
            self._get_cpp_pointer = unwrapinstance
            self._initialize_effects()
            return True
        except (OSError, ImportError, AttributeError):
            self._blur_api = False
            return False

    def _update_blur(self):
        if not ENABLE_TRANSLUCENT_SURFACES:
            return
        handle = self._window.windowHandle()
        if handle is None:
            # Force creation of the QWindow/native surface before the first
            # visible frame. This lets KWin receive the blur region before
            # mapping the surface, avoiding a clear-to-blurred transition.
            self._window.winId()
            handle = self._window.windowHandle()
        if handle is None:
            return
        if self._blur_api is None:
            self._load_blur_bridge()
        if self._blur_api is False:
            return
        pointer = self._get_cpp_pointer(self._window)
        rounded = not self._window.isMaximized() and not self._window.isFullScreen()
        # Submit the KWindowEffects request as soon as the native surface
        # exists, including before show(). KWin may accept it immediately or
        # become ready later; the normal event-driven retry path remains.
        self._blur_api(pointer, True, CORNER_RADIUS if rounded else 0)

    def eventFilter(self, watched, event):
        if watched is self._window and event.type() in (
                _enum(QEvent, 'Show', 'Type'), _enum(QEvent, 'ActivationChange', 'Type')):
            QTimer.singleShot(0, self._restore_translucent_surface)
        if watched is self._window and event.type() in (
                _enum(QEvent, 'Show', 'Type'), _enum(QEvent, 'Resize', 'Type'),
                _enum(QEvent, 'WindowStateChange', 'Type'),
                _enum(QEvent, 'ActivationChange', 'Type')):
            self._update_blur()
        if watched is self._window and event.type() == _enum(QEvent, 'Resize', 'Type'):
            self.setGeometry(self._window.rect())
            if self.mask is not None:
                self.mask.setGeometry(self._window.rect())
                self.mask.raise_()
        if watched is self._window and event.type() in (
                _enum(QEvent, 'WindowStateChange', 'Type'), _enum(QEvent, 'ActivationChange', 'Type')):
            self.titlebar.update_state()
            if self.mask is not None:
                self.mask.setRounded(not self._window.isMaximized() and not self._window.isFullScreen())
                self.mask.raise_()
        widget = watched if isinstance(watched, QWidget) else None
        if widget is None or widget.window() is not self._window:
            return False
        if self._window.isMaximized() or self._window.isFullScreen():
            if widget is self._cursor_widget:
                self._clear_resize_cursor()
            return False
        if event.type() == _enum(QEvent, 'MouseMove', 'Type'):
            point = self._window.mapFromGlobal(event.globalPosition().toPoint())
            edges = self.titlebar._edges(point)
            if edges:
                if self._cursor_widget is not None and self._cursor_widget is not widget:
                    self._clear_resize_cursor()
                self._cursor_widget = widget
                widget.setCursor(self._cursor_for_edges(edges))
            elif widget is self._cursor_widget:
                self._clear_resize_cursor()
        elif event.type() == _enum(QEvent, 'Leave', 'Type'):
            if widget is self._cursor_widget:
                self._clear_resize_cursor()
        elif event.type() == _enum(QEvent, 'MouseButtonPress', 'Type') \
                and event.button() == _enum(Qt, 'LeftButton', 'MouseButton'):
            point = self._window.mapFromGlobal(event.globalPosition().toPoint())
            edges = self.titlebar._edges(point)
            if edges and self._request_system_resize(edges):
                return True
        return False


def install_frameless_titlebar(window, title):
    """Install a frameless titlebar and compositor-managed resize controller."""
    window.setWindowFlags(window.windowFlags() | _enum(Qt, 'FramelessWindowHint', 'WindowType'))
    if ENABLE_TRANSLUCENT_SURFACES:
        # Qt requires translucency on the native top-level window for child
        # overlays to expose the desktop at rounded corners.
        window.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
    # Replacing QMainWindow's central widget deletes the old one. Detach it
    # first so its parent is cleared before it is reparented into our host.
    central = window.takeCentralWidget()
    if central is not None and ENABLE_TRANSLUCENT_SURFACES:
        # The original central QWidget becomes a child surface beneath the
        # frameless host. Keep its empty area alpha-transparent so it does not
        # cover Kvantum's translucent window background or KWin's blur.
        central.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
        central.setAttribute(_enum(Qt, 'WA_NoSystemBackground', 'WidgetAttribute'))
        central.setAutoFillBackground(False)
    host = _TitleBarHost(window)
    host.setObjectName('batchlarkTitleBarHost')
    if ENABLE_TRANSLUCENT_SURFACES:
        host.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
        # The wrapper itself must remain an alpha surface. Asking the style to
        # paint the host background can turn Kvantum's translucent window into
        # a solid palette-colored panel; the titlebar and content paint their
        # own styled surfaces above it.
        host.setAttribute(_enum(Qt, 'WA_NoSystemBackground', 'WidgetAttribute'))
        host.setAutoFillBackground(False)
    layout = QVBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    titlebar = FramelessTitleBar(window, title, host)
    layout.addWidget(titlebar)
    if central is not None:
        layout.addWidget(central, 1)
    window.setCentralWidget(host)
    # The original central widget may already have been polished by Kvantum
    # before it was detached. Request a fresh initial paint after the alpha
    # attributes and new parent hierarchy are in place.
    surfaces = [window, host, titlebar]
    if central is not None:
        surfaces.append(central)
    for surface in surfaces:
        surface.update()
    controller = _FramelessController(window, titlebar)
    window._frameless_titlebar = titlebar
    window._frameless_controller = controller
    window._frameless_corner_mask = controller.mask
    # Materialize the native Wayland surface and register blur before the
    # application's later window.show() call. This mirrors the native-surface
    # ordering needed to avoid an initially unblurred frame.
    # Unlike a zero-delay timer (which cannot run until after main() calls
    # show() and starts the event loop), initialize the bridge and submit the
    # request synchronously while the window is still hidden. KF6 stores the
    # region while its Wayland blur-manager global is pending, then submits it
    # when that protocol extension becomes active.
    window.winId()
    controller._update_blur()
    return titlebar
