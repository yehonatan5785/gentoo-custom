"""Reusable PySide6 frameless titlebar pattern for Flashlark, adapted from Flashlark 0.1.

This implementation carries Flashlark 0.1 compositor and lifecycle fixes.
"""

import ctypes
import math
import os
from pathlib import Path

from PySide6.QtCore import Qt, QEvent, QStandardPaths, QSize, QSettings, QTimer, QPointF, QRectF, QFileSystemWatcher
from PySide6.QtGui import (QColor, QCursor, QFontMetrics, QIcon, QImage, QPainter, QPainterPath,
                         QPalette, QPen, QLinearGradient, QRadialGradient, QPolygonF)
from PySide6.QtSvg import QSvgRenderer
try:
    from PySide6.QtDBus import QDBusConnection, QDBusInterface
except ImportError:
    QDBusConnection = QDBusInterface = None

try:
    from flashlark_frost_activation import process_local_kvantum_theme
except ModuleNotFoundError:
    def process_local_kvantum_theme():
        return None
from PySide6.QtWidgets import (QAbstractButton, QApplication, QHBoxLayout,
                               QVBoxLayout, QLabel, QSizePolicy, QStyleFactory,
                               QWidget)


BAR_HEIGHT = 40
BUTTON_WIDTH = 46
BUTTON_HEIGHT = 32
CORNER_RADIUS = 8
RESIZE_MARGIN = 6
# Keep these effects independent so rendering can be isolated if a platform
# compositor behaves differently from the Qt offscreen test backend.
ENABLE_ALPHA_SURFACE = True
ENABLE_ROUNDED_CORNERS = True


def _enum(owner, name, scoped=None):
    """Return Qt enum values across PySide6's scoped and unscoped enums."""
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


def _decoration_info():
    global _DECORATION_INFO_CACHE
    if _DECORATION_INFO_CACHE is not None:
        return dict(_DECORATION_INFO_CACHE)

    library = ''
    theme = ''
    # KWin's resolved answer accounts for defaults and Look-and-Feel changes
    # which are not necessarily written to the user's kwinrc.
    if QDBusConnection is not None and QDBusInterface is not None:
        try:
            kwin = QDBusInterface('org.kde.KWin', '/KWin', 'org.kde.KWin',
                                  QDBusConnection.sessionBus())
            if kwin.isValid():
                reply = kwin.call('supportInformation')
                arguments = reply.arguments()
                if arguments:
                    for line in str(arguments[0]).splitlines():
                        line = line.strip()
                        if line.startswith('Plugin:'):
                            library = line.split(':', 1)[1].strip()
                        elif line.startswith('Theme:'):
                            theme = line.split(':', 1)[1].strip()
        except Exception:
            # The read-only kwinrc fallback also supports test/offscreen runs
            # and older KWin releases without the supportInformation method.
            pass

    settings = QSettings(str(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.ConfigLocation)) + '/kwinrc', QSettings.Format.IniFormat)
    settings.beginGroup('org.kde.kdecoration2')
    if not library:
        library = str(settings.value('library', ''))
    if not theme:
        theme = str(settings.value('theme', ''))
    is_aurorae = 'aurorae' in library.lower() or theme.startswith('__aurorae__svg__')
    name = theme.removeprefix('__aurorae__svg__')
    if is_aurorae and not name:
        name = 'FrostDark'
    kind = 'aurorae' if is_aurorae else ('breeze' if 'breeze' in library.casefold() else
                                         'oxygen' if 'oxygen' in library.casefold() else 'generic')
    _DECORATION_INFO_CACHE = {'library': library, 'theme': theme,
                              'aurorae': name if is_aurorae else None, 'kind': kind}
    return dict(_DECORATION_INFO_CACHE)


_DECORATION_INFO_CACHE = None


def _invalidate_decoration_info():
    global _DECORATION_INFO_CACHE
    _DECORATION_INFO_CACHE = None


def _decoration_theme():
    """Return the selected Aurorae theme directory, if KWin uses Aurorae."""
    return _decoration_info()['aurorae']


def _round_metric(value):
    """Match Qt's positive qRound() behavior for decoration metrics."""
    return int(math.floor(float(value) + 0.5))


def _config_path(name):
    path = Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.ConfigLocation)) / name
    return str(path)


def _aurorae_config_path(theme):
    if not theme:
        return ''
    relative = f'aurorae/themes/{theme}/{theme}rc'
    return QStandardPaths.locate(QStandardPaths.StandardLocation.GenericDataLocation, relative) or ''


def _read_aurorae_metrics(theme, kind, maximized=False, *, config_path=None,
                          auroraerc_path=None, dpi_scale=1.0):
    """Read Aurorae's public theme metrics using Dolphin's scaling rules."""
    metrics = {
        'width': 20, 'height': 20, 'margin_top': 0, 'spacing': 5,
        'leading_inset': 0 if maximized else 5,
        'trailing_inset': 0 if maximized else 5,
        'button_group_hover': False,
    }
    top_edge = 0 if maximized else 5
    button_top_margin = 0
    config_path = config_path if config_path is not None else _aurorae_config_path(theme)
    if config_path:
        layout = QSettings(config_path, QSettings.Format.IniFormat)
        layout.sync()
        layout.beginGroup('Layout')
        width_key = {
            'close': 'ButtonWidthClose',
            'minimize': 'ButtonWidthMinimize',
            'maximize': 'ButtonWidthMaximizeRestore',
        }[kind]
        width = layout.value(width_key, None)
        if width is None or str(width).strip() == '':
            width = layout.value('ButtonWidth', 20)
        try:
            metrics['width'] = int(width)
            metrics['height'] = int(layout.value('ButtonHeight', 20))
            top_edge_key = 'TitleEdgeTopMaximized' if maximized else 'TitleEdgeTop'
            margin_key = 'ButtonMarginTopMaximized' if maximized else 'ButtonMarginTop'
            side_suffix = 'Maximized' if maximized else ''
            top_edge = int(layout.value(top_edge_key, 0 if maximized else 5))
            button_top_margin = int(layout.value(margin_key, 0))
            metrics['leading_inset'] = int(layout.value(f'TitleEdgeLeft{side_suffix}', 0 if maximized else 5))
            metrics['trailing_inset'] = int(layout.value(f'TitleEdgeRight{side_suffix}', 0 if maximized else 5))
            metrics['spacing'] = int(layout.value('ButtonSpacing', 5))
        except (TypeError, ValueError):
            # Keep the defaults for malformed third-party configuration.
            pass
        layout.endGroup()
        general = QSettings(config_path, QSettings.Format.IniFormat)
        # QSettings treats the INI [General] section as its root group.
        metrics['button_group_hover'] = general.value('ButtonGroupHover', False, type=bool)

    auroraerc_path = auroraerc_path if auroraerc_path is not None else _config_path('auroraerc')
    size = QSettings(auroraerc_path, QSettings.Format.IniFormat)
    size.sync()
    size.beginGroup(theme or '')
    try:
        button_size = int(size.value('ButtonSize', 1))
    except (TypeError, ValueError):
        button_size = 1
    button_scale = 1.0 + 0.2 * (button_size - 1)
    dpi_scale = max(0.25, float(dpi_scale))
    metrics['width'] = max(1, _round_metric(_round_metric(metrics['width'] * dpi_scale) * button_scale))
    metrics['height'] = max(1, _round_metric(_round_metric(metrics['height'] * dpi_scale) * button_scale))
    metrics['margin_top'] = (_round_metric(top_edge * dpi_scale)
                             + _round_metric(button_top_margin * dpi_scale))
    metrics['spacing'] = _round_metric(metrics['spacing'] * dpi_scale)
    metrics['leading_inset'] = _round_metric(metrics['leading_inset'] * dpi_scale)
    metrics['trailing_inset'] = _round_metric(metrics['trailing_inset'] * dpi_scale)
    return metrics


_AURORAE_RENDER_LIBRARY = None
_AURORAE_RENDER_FUNCTION = None


def _aurorae_frame_image(path, prefix, logical_size, device_pixel_ratio):
    """Render an Aurorae state through KSvg's KWin-compatible nine-slice path."""
    global _AURORAE_RENDER_LIBRARY, _AURORAE_RENDER_FUNCTION
    app = QApplication.instance()
    if app is not None and app.platformName().casefold() in {'offscreen', 'minimal'}:
        # KSvg consults desktop image-set state during loading and may wait for
        # compositor services which do not exist in headless Qt tests. The
        # QSvgRenderer paint fallback below still covers state selection there;
        # live Wayland/X11 sessions always use KSvg's nine-slice frame path.
        return None
    library_path = Path(__file__).with_name('libflashlark_kwin_blur.so')
    if _AURORAE_RENDER_FUNCTION is None:
        try:
            _AURORAE_RENDER_LIBRARY = ctypes.CDLL(str(library_path))
            function = _AURORAE_RENDER_LIBRARY.flashlark_render_aurorae_frame
            function.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_double,
                                 ctypes.POINTER(ctypes.c_ubyte))
            function.restype = ctypes.c_bool
            _AURORAE_RENDER_FUNCTION = function
        except (OSError, AttributeError):
            _AURORAE_RENDER_FUNCTION = False
    if _AURORAE_RENDER_FUNCTION is False:
        return None

    dpr = max(1.0, float(device_pixel_ratio))
    width = max(1, _round_metric(logical_size.width() * dpr))
    height = max(1, _round_metric(logical_size.height() * dpr))
    stride = width * 4
    storage = ctypes.create_string_buffer(stride * height)
    success = _AURORAE_RENDER_FUNCTION(
        os.fsencode(path), prefix.encode('utf-8'), width, height, stride, dpr,
        ctypes.cast(storage, ctypes.POINTER(ctypes.c_ubyte)))
    if not success:
        return None
    image = QImage(storage.raw, width, height, stride,
                   QImage.Format.Format_ARGB32_Premultiplied).copy()
    image.setDevicePixelRatio(dpr)
    return image


def _aurorae_state_prefix(renderer, active, hovered, pressed, enabled):
    def exists(prefix):
        return renderer.elementExists(f'{prefix}-center')

    if active:
        if pressed and exists('pressed'):
            return 'pressed'
        if hovered and exists('hover'):
            return 'hover'
        if not enabled and exists('deactivated'):
            return 'deactivated'
        return 'active' if exists('active') else 'inactive'
    if pressed:
        if exists('pressed-inactive'):
            return 'pressed-inactive'
        if exists('pressed'):
            return 'pressed'
    elif hovered:
        if exists('hover-inactive'):
            return 'hover-inactive'
        if exists('hover'):
            return 'hover'
    if not enabled:
        if exists('deactivated-inactive'):
            return 'deactivated-inactive'
        if exists('deactivated'):
            return 'deactivated'
    return 'inactive' if exists('inactive') else 'active'


def _kvantum_theme():
    """Read Kvantum's active theme name (the INI [General] group is root)."""
    app = QApplication.instance()
    if app is not None:
        local = app.property('FlashLark.ProcessLocalKvantumTheme')
        if local:
            return str(local)
    config = Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.ConfigLocation)) / 'Kvantum' / 'kvantum.kvconfig'
    settings = QSettings(str(config), QSettings.Format.IniFormat)
    return str(settings.value('theme', '')).strip()


def _kvantum_window_opacity():
    """Return the selected Kvantum theme's configured window opacity."""
    theme = _kvantum_theme()
    if not theme:
        return 1.0
    if theme == 'Frost':
        app = QApplication.instance()
        lightness = app.palette().color(QPalette.ColorRole.Window).lightness() if app else 255
        theme = 'FrostDark' if lightness < 128 else 'FrostLight'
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
        return decoration if decoration.startswith(('FrostDark', 'FrostLight')) else None
    app = QApplication.instance()
    if app is not None and app.style().objectName().casefold().startswith('kvantum'):
        theme = _kvantum_theme()
        if theme in {'FrostDark', 'FrostLight'}:
            return theme
    return None


def _style_chain(style):
    """Yield a Qt style and any proxy base styles without looping."""
    seen = set()
    while style is not None and id(style) not in seen:
        seen.add(id(style))
        yield style
        base_style = getattr(style, 'baseStyle', None)
        style = base_style() if callable(base_style) else None


def _kvantum_policy():
    """Read the active Kvantum style's advertised per-window policy.

    An unpatched Kvantum may still render its own native blur. Flashlark only
    takes blur ownership when the plugin advertises the supported contract.
    """
    app = QApplication.instance()
    if app is None:
        return {'active': False, 'supported': False, 'translucent': False, 'blur': False}
    styles = list(_style_chain(app.style()))
    active = any(style.objectName().casefold().startswith('kvantum') for style in styles)
    supported = any(bool(style.property('Kvantum.ManageBlurRegionSupported')) for style in styles)
    translucent = any(bool(style.property('Kvantum.TranslucentWindowEnabled')) for style in styles)
    blur = any(bool(style.property('Kvantum.BlurBehindEnabled')) for style in styles)
    if active and not supported:
        theme = _kvantum_theme()
        relative = f'Kvantum/{theme}/{theme}.kvconfig' if theme else ''
        config_path = Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.ConfigLocation)) / relative if relative else None
        path = str(config_path) if config_path and config_path.is_file() else (
            QStandardPaths.locate(QStandardPaths.StandardLocation.GenericDataLocation, relative) if relative else '')
        if path:
            config = QSettings(path, QSettings.Format.IniFormat)
            config.beginGroup('General')
            translucent = config.value('translucent_windows', False, type=bool)
            blur = config.value('blurring', False, type=bool)
    return {'active': active, 'supported': supported,
            'translucent': translucent, 'blur': blur}


def _titlebar_surface_color(base_color, alpha=None):
    """Dolphin's shared 15% darker titlebar transform, with optional alpha."""
    color = QColor(base_color).darker(115)
    if alpha is not None:
        color.setAlpha(alpha)
    return color


def _oxygen_metrics():
    """Read Oxygen's decoration-sized caption cells and inter-button gaps."""
    app = QApplication.instance()
    font = app.font() if app is not None else None
    if font is None:
        grid_unit = 16
    else:
        grid_unit = QFontMetrics(app.font()).boundingRect('M').height()
        if grid_unit % 2:
            grid_unit += 1
    setting = QSettings(str(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.ConfigLocation)) + '/oxygenrc', QSettings.Format.IniFormat)
    setting.beginGroup('Windeco')
    size_index = setting.value('ButtonSize', 1, type=int)
    scale = {0: 1.5, 2: 2.5, 3: 3.5}.get(size_index, 2.0)
    small_spacing = max(2, grid_unit // 4)
    return {'width': max(24, round((grid_unit + 2) * scale)),
            'spacing': small_spacing * 2, 'leading': small_spacing * 2}


def _oxygen_button_width():
    return _oxygen_metrics()['width']


def _kde_negative_color(palette):
    """Use the selected KDE scheme's negative-action colour for Close."""
    config = QSettings(str(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.ConfigLocation)) + '/kdeglobals', QSettings.Format.IniFormat)
    config.beginGroup('Colors:View')
    # KDE colour schemes call this semantic role ForegroundNegative.  A few
    # older/custom configs use NegativeText, so retain that spelling as a
    # compatibility fallback.  Highlight is deliberately not a fallback: it
    # is the user's accent colour and may be teal, blue, or anything else.
    for key in ('ForegroundNegative', 'NegativeText'):
        value = config.value(key, '')
        if isinstance(value, QColor) and value.isValid():
            return value
        if isinstance(value, str) and value:
            parts = [part.strip() for part in value.split(',')]
            try:
                if len(parts) >= 3:
                    return QColor(*(int(part) for part in parts[:3]))
            except ValueError:
                color = QColor(value)
                if color.isValid():
                    return color
    # Breeze's standard KDE negative-action colour is the neutral fallback
    # when a custom scheme omits the semantic role entirely.
    return QColor('#da4453')


def _palette_accent(palette, group=QPalette.ColorGroup.Active):
    role = getattr(QPalette.ColorRole, 'Accent', QPalette.ColorRole.Highlight)
    color = palette.color(group, role)
    return color if color.isValid() else palette.color(group, QPalette.ColorRole.Highlight)


def _mix_colors(first, second, amount):
    amount = max(0.0, min(1.0, amount))
    return QColor.fromRgbF(
        first.redF() * (1.0 - amount) + second.redF() * amount,
        first.greenF() * (1.0 - amount) + second.greenF() * amount,
        first.blueF() * (1.0 - amount) + second.blueF() * amount,
        first.alphaF() * (1.0 - amount) + second.alphaF() * amount,
    )


def _oxygen_shades(base):
    return base.lighter(128), base.darker(128)


def _paint_oxygen_button(painter, rect, kind, maximized, hovered, pressed,
                         base, foreground, hover_color, negative_color):
    """Paint Oxygen's glossy caption button and native-style state glyph."""
    side = min(rect.width(), rect.height())
    if side <= 0:
        return
    scale = side / 21.0
    light, dark = _oxygen_shades(base)
    state_visible = hovered or pressed
    glow = negative_color if kind == 'close' else hover_color
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(rect.center().x() - side / 2, rect.center().y() - side / 2)
    painter.scale(scale, scale)

    midpoint = (21.0 - 2.0) * 0.5
    shadow_offset = 0.8
    shadow_k0 = (midpoint - 4.0) / midpoint
    shadow_color = base.darker(145)
    shadow_color.setAlpha(base.alpha())
    shadow = QRadialGradient(midpoint + 1.0, midpoint + shadow_offset + 1.0, midpoint)
    for index in range(8):
        stop = (shadow_k0 * (8 - index) + index) * 0.125
        alpha = (math.cos(math.pi * index * 0.125) + 1.0) * 0.30 * 1.5
        color = QColor(shadow_color)
        color.setAlphaF(color.alphaF() * alpha)
        shadow.setColorAt(stop, color)
    transparent_shadow = QColor(shadow_color)
    transparent_shadow.setAlpha(0)
    shadow.setColorAt(1.0, transparent_shadow)
    painter.setPen(_enum(Qt, 'NoPen', 'PenStyle'))
    painter.setBrush(shadow)
    painter.drawEllipse(QRectF(0, 0, 21, 21))

    if state_visible:
        glow_width = 3.0
        glow_bias = 0.6
        bias = glow_bias * 14.0 / 21.0
        glow_radius = 10.5 + bias - 0.9
        glow_k0 = (10.5 - glow_width + bias) / glow_radius
        halo = QRadialGradient(10.5, 10.5, glow_radius)
        transparent = QColor(glow)
        transparent.setAlpha(0)
        halo.setColorAt(0.0, transparent)
        for index in range(8):
            stop = glow_k0 + index * (1.0 - glow_k0) / 8.0
            color = QColor(glow)
            color.setAlphaF(color.alphaF() * (1.0 - math.sqrt(index / 8.0)))
            halo.setColorAt(stop, color)
        halo.setColorAt(1.0, transparent)
        painter.setBrush(halo)
        painter.drawEllipse(QRectF(0, 0, 21, 21))

    window_scale = 21.0 / 18.0
    slab_size = 12.33 * window_scale
    slab = QRectF((18.0 - 12.33) * 0.5 * window_scale,
                  1.665 * window_scale, slab_size, slab_size)
    painter.save()
    painter.translate(0.0, 1.0)
    gradient = QLinearGradient(slab.topLeft(), slab.bottomLeft())
    gradient.setColorAt(0, dark if pressed else light)
    gradient.setColorAt(1, light if pressed else dark)
    painter.setBrush(gradient)
    outline_width = side * (0.7 / 18.0)
    outline = slab.adjusted(outline_width / 2.0, outline_width / 2.0,
                            -outline_width / 2.0, -outline_width / 2.0)
    outline_gradient = QLinearGradient(outline.topLeft(), outline.bottomLeft())
    outline_gradient.setColorAt(0.0, light)
    outline_gradient.setColorAt(1.0, dark)
    painter.setPen(QPen(outline_gradient, outline_width))
    painter.drawEllipse(slab)
    painter.restore()

    if state_visible and kind in {'minimize', 'maximize'}:
        glyph = QColor(255, 255, 255)
    elif state_visible:
        glyph = glow
    else:
        glyph = foreground

    def draw_glyph(y_offset, color):
        painter.save()
        painter.translate(0.0, y_offset)
        painter.setBrush(_enum(Qt, 'NoBrush', 'BrushStyle'))
        painter.setPen(QPen(color, 1.25, _enum(Qt, 'SolidLine', 'PenStyle'),
                            _enum(Qt, 'RoundCap', 'PenCapStyle'), _enum(Qt, 'RoundJoin', 'PenJoinStyle')))
        if kind == 'close':
            painter.drawLine(QPointF(7.5, 7.5), QPointF(13.5, 13.5))
            painter.drawLine(QPointF(13.5, 7.5), QPointF(7.5, 13.5))
        elif kind == 'minimize':
            painter.drawPolyline(QPolygonF([QPointF(7.5, 9.5), QPointF(10.5, 12.5), QPointF(13.5, 9.5)]))
        elif maximized:
            painter.drawPolygon(QPolygonF([QPointF(7.5, 10.5), QPointF(10.5, 7.5),
                                           QPointF(13.5, 10.5), QPointF(10.5, 13.5)]))
        else:
            painter.drawPolyline(QPolygonF([QPointF(7.5, 11.5), QPointF(10.5, 8.5), QPointF(13.5, 11.5)]))
        painter.restore()

    draw_glyph(1.5, light)
    draw_glyph(0.0, glyph)
    painter.restore()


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
        self.renderer = None
        self.svg_path = ''
        self.aurorae_metrics = {
            'width': BUTTON_WIDTH, 'height': BUTTON_HEIGHT, 'margin_top': 0,
            'spacing': 0, 'leading_inset': 0, 'trailing_inset': 0,
            'button_group_hover': False,
        }
        self._parent_hovered = False
        self._frame_cache = {}
        self.fallback = QIcon()
        self.decoration = _decoration_info()
        self.setFocusPolicy(_enum(Qt, 'NoFocus', 'FocusPolicy'))
        self.setCursor(_enum(Qt, 'ArrowCursor', 'CursorShape'))
        self.setMouseTracking(True)
        self.setAttribute(_enum(Qt, 'WA_Hover', 'WidgetAttribute'))
        self.setAttribute(_enum(Qt, 'WA_StyledBackground', 'WidgetAttribute'), False)
        self.setAutoFillBackground(False)
        if ENABLE_ALPHA_SURFACE:
            self.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
            self.setAttribute(_enum(Qt, 'WA_NoSystemBackground', 'WidgetAttribute'))
        self.setObjectName({'close': 'captionClose', 'minimize': 'captionMinimize',
                            'maximize': 'captionMaximizeRestore'}[kind])
        self.reload()

    def _button_width(self):
        kind = self.decoration['kind']
        if kind == 'breeze':
            return 24
        if kind == 'oxygen':
            return _oxygen_button_width()
        if kind == 'aurorae':
            return self.aurorae_metrics['width']
        return BUTTON_WIDTH

    def sizeHint(self):
        if self.decoration['kind'] == 'aurorae':
            return QSize(self.aurorae_metrics['width'],
                         self.aurorae_metrics['height'] + self.aurorae_metrics['margin_top'])
        return QSize(self._button_width(), BUTTON_HEIGHT)

    def _screen_dpi_scale(self):
        handle = self.window().windowHandle() if self.window() is not None else None
        screen = handle.screen() if handle is not None else QApplication.primaryScreen()
        return screen.logicalDotsPerInchX() / 96.0 if screen is not None else 1.0

    def reload(self):
        old_decoration = self.decoration
        old_metrics = dict(self.aurorae_metrics)
        old_size = self.size()
        old_path = self.svg_path
        old_dpr = self.devicePixelRatioF()
        self.decoration = _decoration_info()
        directory = self.decoration['aurorae']
        self.svg_path = ''
        self.fallback = QIcon()
        if directory:
            self.aurorae_metrics = _read_aurorae_metrics(
                directory, self.kind, self.maximized, dpi_scale=self._screen_dpi_scale())
            filename = {'close': 'close', 'minimize': 'minimize',
                        'maximize': 'restore' if self.maximized else 'maximize'}[self.kind]
            path = ''
            for extension in ('svg', 'svgz'):
                relative = f'aurorae/themes/{directory}/{filename}.{extension}'
                path = QStandardPaths.locate(QStandardPaths.StandardLocation.GenericDataLocation, relative)
                if path:
                    break
            if not path and self.kind == 'maximize' and self.maximized:
                for extension in ('svg', 'svgz'):
                    relative = f'aurorae/themes/{directory}/maximize.{extension}'
                    path = QStandardPaths.locate(QStandardPaths.StandardLocation.GenericDataLocation, relative)
                    if path:
                        break
            if path:
                renderer = QSvgRenderer(path)
                if renderer.isValid():
                    self.renderer = renderer
                    self.svg_path = path
                else:
                    self.renderer = None
            else:
                self.renderer = None
        else:
            self.aurorae_metrics = {
                'width': BUTTON_WIDTH, 'height': BUTTON_HEIGHT, 'margin_top': 0,
                'spacing': 0, 'leading_inset': 0, 'trailing_inset': 0,
                'button_group_hover': False,
            }
            if self.decoration['kind'] != 'oxygen':
                self.renderer = None

        if self.decoration['aurorae'] is None:
            self.renderer = None
            self.svg_path = ''
        if self.decoration['aurorae']:
            # Keep the shared SVG renderer for element-state lookup, while the
            # KSvg bridge performs the actual native nine-slice rendering.
            renderer = QSvgRenderer(self.svg_path) if self.svg_path else None
            self.renderer = renderer if renderer is not None and renderer.isValid() else None
        if self.decoration['aurorae'] is None:
            icon_name = {'close': 'window-close', 'minimize': 'window-minimize',
                         'maximize': 'window-restore' if self.maximized else 'window-maximize'}[self.kind]
            self.fallback = QIcon.fromTheme(icon_name)
        changed = (old_decoration != self.decoration or old_metrics != self.aurorae_metrics
                   or old_path != self.svg_path or old_size != self.sizeHint()
                   or not math.isclose(old_dpr, self.devicePixelRatioF()))
        if old_size != self.sizeHint():
            self.setFixedSize(self.sizeHint())
        if changed:
            self._frame_cache.clear()
            self.updateGeometry()
            self.update()

    def set_parent_hovered(self, hovered):
        if self._parent_hovered != hovered:
            self._parent_hovered = hovered
            self.update()

    def _aurorae_image(self, prefix):
        size = QSize(self.aurorae_metrics['width'], self.aurorae_metrics['height'])
        dpr = max(1.0, self.devicePixelRatioF())
        key = (self.svg_path, prefix, size.width(), size.height(), dpr)
        if key not in self._frame_cache:
            self._frame_cache[key] = _aurorae_frame_image(self.svg_path, prefix, size, dpr)
        return self._frame_cache[key]

    def event(self, event):
        result = super().event(event)
        if event.type() in (_enum(QEvent, 'Enter', 'Type'), _enum(QEvent, 'Leave', 'Type'),
                            _enum(QEvent, 'HoverEnter', 'Type'), _enum(QEvent, 'HoverLeave', 'Type')):
            self.update()
        return result

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (_enum(QEvent, 'ApplicationPaletteChange', 'Type'),
                            _enum(QEvent, 'PaletteChange', 'Type'),
                            _enum(QEvent, 'StyleChange', 'Type')):
            self.setAttribute(_enum(Qt, 'WA_StyledBackground', 'WidgetAttribute'), False)
            self.setAutoFillBackground(False)
            self.reload()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rendered = False
        if self.decoration['kind'] == 'oxygen' and self.renderer is None:
            group = QPalette.ColorGroup.Active if self.active else QPalette.ColorGroup.Inactive
            base = self.palette().color(group, QPalette.ColorRole.Window)
            foreground = self.palette().color(group, QPalette.ColorRole.WindowText)
            _paint_oxygen_button(painter, QRectF(self.rect()), self.kind, self.maximized,
                                 self.underMouse(), self.isDown(), base, foreground,
                                 _palette_accent(self.palette(), group),
                                 _kde_negative_color(self.palette()))
            return
        if self.renderer and self.decoration['kind'] == 'aurorae':
            prefix = _aurorae_state_prefix(self.renderer, self.active,
                                           self.underMouse() or self._parent_hovered,
                                           self.isDown(), self.isEnabled())
            image = self._aurorae_image(prefix)
            if image is not None:
                painter.drawImage(QPointF(0, self.aurorae_metrics['margin_top']), image)
                rendered = True
            else:
                state_element = f'{prefix}-center'
                if self.renderer.elementExists(state_element):
                    painter.save()
                    painter.translate(0, self.aurorae_metrics['margin_top'])
                    self.renderer.render(painter, state_element,
                                         QRectF(0, 0, self.aurorae_metrics['width'],
                                                self.aurorae_metrics['height']))
                    painter.restore()
                    rendered = True
        if not rendered:
            pointer = self.underMouse()
            state = pointer or self.isDown()
            group = QPalette.ColorGroup.Active if self.active else QPalette.ColorGroup.Inactive
            surface = self.palette().color(group, QPalette.ColorRole.Window)
            foreground = self.palette().color(group, QPalette.ColorRole.WindowText)
            icon_rect = QRectF((self.width() - 18) / 2, (BUTTON_HEIGHT - 18) / 2, 18, 18)

            if self.decoration['kind'] == 'breeze' and state:
                if self.kind == 'close':
                    fill = _kde_negative_color(self.palette())
                    if self.isDown():
                        fill = fill.darker(115)
                    glyph_color = QColor(255, 255, 255)
                elif self.isDown():
                    fill = _mix_colors(surface, foreground, 0.3)
                    glyph_color = surface
                else:
                    fill = foreground
                    glyph_color = surface
                painter.setPen(_enum(Qt, 'NoPen', 'PenStyle'))
                painter.setBrush(fill)
                painter.drawEllipse(QRectF((self.width() - 18) / 2, (BUTTON_HEIGHT - 18) / 2, 18, 18))
                foreground = glyph_color
            elif state and self.decoration['kind'] == 'generic':
                # A missing decoration report must not inherit a Qt/Kvantum
                # Accent-colored hover. Use only neutral window/button roles.
                button_text = self.palette().color(group, QPalette.ColorRole.ButtonText)
                fill = _mix_colors(surface, button_text, 0.18 if self.isDown() else 0.12)
                painter.setPen(_enum(Qt, 'NoPen', 'PenStyle'))
                painter.setBrush(fill)
                painter.drawEllipse(icon_rect)
                foreground = self.palette().color(group, QPalette.ColorRole.ButtonText)

            # Breeze close assets in some icon themes contain their own circle;
            # draw the simple vector for all native Breeze states instead.
            if self.decoration['kind'] != 'aurorae' or self.fallback.isNull():
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                width = 1.01 if self.decoration['kind'] == 'breeze' and self.kind == 'close' else 1.5
                painter.setPen(QPen(foreground, width, _enum(Qt, 'SolidLine', 'PenStyle'),
                                    _enum(Qt, 'RoundCap', 'PenCapStyle'), _enum(Qt, 'RoundJoin', 'PenJoinStyle')))
                painter.setBrush(_enum(Qt, 'NoBrush', 'BrushStyle'))
                cx, cy = self.width() / 2, BUTTON_HEIGHT / 2
                if self.kind == 'close':
                    extent = 4.0 if self.decoration['kind'] == 'breeze' else 5.0
                    painter.drawLine(QPointF(cx - extent, cy - extent), QPointF(cx + extent, cy + extent))
                    painter.drawLine(QPointF(cx + extent, cy - extent), QPointF(cx - extent, cy + extent))
                elif self.kind == 'minimize':
                    painter.drawLine(QPointF(cx - 6, cy + 4), QPointF(cx + 6, cy + 4))
                elif self.maximized:
                    painter.drawRect(QRectF(cx - 4, cy - 5, 8, 8))
                    painter.drawRect(QRectF(cx - 6, cy - 3, 8, 8))
                else:
                    painter.drawRect(QRectF(cx - 5, cy - 5, 10, 10))
            else:
                mode = _enum(QIcon, 'Active', 'Mode') if self.active else _enum(QIcon, 'Disabled', 'Mode')
                self.fallback.paint(painter, icon_rect.toRect(), _enum(Qt, 'AlignCenter', 'AlignmentFlag'), mode)


class _TitleBarHost(QWidget):
    """Paint only the window surface; child text and controls stay opaque."""

    def paintEvent(self, event):
        app = QApplication.instance()
        color = self.palette().color(QPalette.ColorRole.Window)
        policy = _kvantum_policy()
        if policy['active'] and policy['translucent'] and _kvantum_theme():
            # Match the active theme's own reduce_window_opacity setting on
            # the entire application surface. The titlebar gets the same
            # opacity with Dolphin's 15% relative darkening, written directly
            # into the backing store so the two translucent surfaces are not
            # composited over one another.
            color.setAlphaF(color.alphaF() * _kvantum_window_opacity())
            color.setAlpha(min(color.alpha(), 210))
        else:
            # Opaque Qt styles retain opaque surfaces. The alpha-capable native
            # surface is used only for the four corner cutouts.
            color.setAlpha(255)
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), color)
        titlebar = self.findChild(FramelessTitleBar, 'flashlarkTitleBar')
        if titlebar is not None:
            titlebar_surface = _titlebar_surface_color(color, color.alpha())
            painter.fillRect(titlebar.geometry(), titlebar_surface)


class FramelessTitleBar(QWidget):
    """40 px titlebar with KWin ordered controls and native compositor gestures."""

    def __init__(self, window, title, parent=None):
        super().__init__(parent or window)
        self._window = window
        self.setObjectName('flashlarkTitleBar')
        self.setFixedHeight(BAR_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        if ENABLE_ALPHA_SURFACE:
            self.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
            self.setAttribute(_enum(Qt, 'WA_NoSystemBackground', 'WidgetAttribute'))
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
        self.left_group = QWidget(self)
        self.left_layout = QHBoxLayout(self.left_group)
        self.left_layout.setContentsMargins(0, 0, 0, 0)
        for button in self.left:
            self.left_layout.addWidget(button, 0, _enum(Qt, 'AlignTop', 'AlignmentFlag'))
        layout.addWidget(self.left_group, 0, _enum(Qt, 'AlignTop', 'AlignmentFlag'))
        if self.left:
            layout.addSpacing(8)
        self.label = QLabel(title, self)
        self.label.setObjectName('framelessWindowTitle')
        self.label.setAlignment(_enum(Qt, 'AlignCenter', 'AlignmentFlag'))
        self.label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.label, 1)
        if self.right:
            layout.addSpacing(8)
        self.right_group = QWidget(self)
        self.right_layout = QHBoxLayout(self.right_group)
        self.right_layout.setContentsMargins(0, 0, 0, 0)
        for button in self.right:
            self.right_layout.addWidget(button, 0, _enum(Qt, 'AlignTop', 'AlignmentFlag'))
        for button in self.buttons.values():
            button.installEventFilter(self)
        layout.addWidget(self.right_group, 0, _enum(Qt, 'AlignTop', 'AlignmentFlag'))
        self._update_caption_group_metrics()
        window.installEventFilter(self)
        self._decoration_watcher = QFileSystemWatcher(self)
        self._decoration_watcher.fileChanged.connect(self._schedule_decoration_reload)
        self._decoration_watcher.directoryChanged.connect(self._schedule_decoration_reload)
        self._decoration_reload_timer = QTimer(self)
        self._decoration_reload_timer.setSingleShot(True)
        self._decoration_reload_timer.setInterval(100)
        self._decoration_reload_timer.timeout.connect(self._reload_decoration)
        self._sync_decoration_watches()
        self.update_state()

    def _decoration_watch_targets(self):
        files = {
            _config_path('kwinrc'),
            _config_path('auroraerc'),
            _config_path('oxygenrc'),
        }
        directories = set()
        for path in files:
            directories.add(str(Path(path).parent))

        theme = _decoration_theme()
        if theme:
            relative = Path('aurorae') / 'themes' / theme / f'{theme}rc'
            resolved = _aurorae_config_path(theme)
            if resolved:
                files.add(resolved)
                directories.add(str(Path(resolved).parent))
            # Keep the parent watched as QFileSystemWatcher drops a file watch
            # when KWin atomically replaces a theme config. It also lets a
            # temporarily removed file be watched again when recreated.
            for root in QStandardPaths.standardLocations(
                    QStandardPaths.StandardLocation.GenericDataLocation):
                candidate = Path(root) / relative
                directories.add(str(candidate.parent))
        return files, directories

    def _sync_decoration_watches(self):
        expected_files, expected_directories = self._decoration_watch_targets()
        expected_files = {path for path in expected_files if path}
        expected_directories = {path for path in expected_directories if Path(path).is_dir()}
        current_files = set(self._decoration_watcher.files())
        current_directories = set(self._decoration_watcher.directories())
        obsolete = (current_files - expected_files) | (current_directories - expected_directories)
        if obsolete:
            self._decoration_watcher.removePaths(sorted(obsolete))
        current_files = set(self._decoration_watcher.files())
        current_directories = set(self._decoration_watcher.directories())
        missing_files = {path for path in expected_files - current_files if Path(path).is_file()}
        missing_directories = expected_directories - current_directories
        additions = sorted(missing_files | missing_directories)
        if additions:
            self._decoration_watcher.addPaths(additions)

    def _schedule_decoration_reload(self, _path=''):
        self._decoration_reload_timer.start()

    def _reload_decoration(self):
        _invalidate_decoration_info()
        self._sync_decoration_watches()
        for button in self.buttons.values():
            button.reload()
        self._update_caption_group_metrics()
        self.updateGeometry()
        self.update_state(force_reload=False)

    def _screen_changed(self, _screen=None):
        for button in self.buttons.values():
            button.reload()
        self._update_caption_group_metrics()
        self.updateGeometry()
        self.update()

    def _sync_aurorae_group_hover(self):
        cursor = QCursor.pos()
        for group, buttons in ((self.left_group, self.left), (self.right_group, self.right)):
            in_group = group.rect().contains(group.mapFromGlobal(cursor))
            for button in buttons:
                button.set_parent_hovered(in_group and button.aurorae_metrics['button_group_hover'])

    def _update_caption_group_metrics(self):
        decoration = _decoration_info()
        if decoration['kind'] == 'aurorae':
            metrics = self.buttons['close'].aurorae_metrics
            spacing = metrics['spacing']
            left_inset = metrics['leading_inset']
            right_inset = metrics['trailing_inset']
            self.layout().setContentsMargins(0, 0, 0, 0)
            self.left_layout.setContentsMargins(left_inset, 0, 0, 0)
            self.right_layout.setContentsMargins(0, 0, right_inset, 0)
        elif decoration['kind'] == 'oxygen':
            metrics = _oxygen_metrics()
            spacing, leading = metrics['spacing'], metrics['leading']
            left_inset = right_inset = 0
            self.left_layout.setContentsMargins(0, 0, 0, 0)
            self.right_layout.setContentsMargins(0, 0, 0, 0)
        elif decoration['kind'] == 'breeze':
            spacing, leading = 0, 2
            left_inset = right_inset = 0
            self.left_layout.setContentsMargins(0, 0, 0, 0)
            self.right_layout.setContentsMargins(0, 0, 0, 0)
        else:
            spacing, leading = 0, 0
            left_inset = right_inset = 0
            self.left_layout.setContentsMargins(0, 0, 0, 0)
            self.right_layout.setContentsMargins(0, 0, 0, 0)
        self.left_layout.setSpacing(spacing)
        self.right_layout.setSpacing(spacing)
        if decoration['kind'] != 'aurorae':
            self.layout().setContentsMargins(leading, 0, leading, 0)
        self.left_group.updateGeometry()
        self.right_group.updateGeometry()
        self.layout().invalidate()
        self.layout().activate()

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

    def update_state(self, force_reload=True):
        maximized = self._window.isMaximized()
        metrics_changed = False
        for button in self.buttons.values():
            button.active = self._window.isActiveWindow()
            if force_reload and button.maximized != maximized:
                button.maximized = maximized
                button.reload()
                metrics_changed = True
            else:
                button.update()
        if metrics_changed:
            self._update_caption_group_metrics()

    def toggle_maximize(self):
        self._window.showNormal() if self._window.isMaximized() else self._window.showMaximized()

    def eventFilter(self, obj, event):
        if isinstance(obj, _CaptionButton) and event.type() in (
                _enum(QEvent, 'Enter', 'Type'), _enum(QEvent, 'Leave', 'Type'),
                _enum(QEvent, 'HoverEnter', 'Type'), _enum(QEvent, 'HoverLeave', 'Type')):
            QTimer.singleShot(0, self._sync_aurorae_group_hover)
        if obj is self._window and event.type() in (
                _enum(QEvent, 'WindowStateChange', 'Type'),
                _enum(QEvent, 'ActivationChange', 'Type')):
            self.update_state()
        if obj is self._window and event.type() in (
                _enum(QEvent, 'ApplicationPaletteChange', 'Type'),
                _enum(QEvent, 'PaletteChange', 'Type'),
                _enum(QEvent, 'StyleChange', 'Type')):
            for button in self.buttons.values():
                button.reload()
            self._update_caption_group_metrics()
            self.update()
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
        self._owns_blur = False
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
        if not ENABLE_ALPHA_SURFACE or not self._window.isVisible():
            return
        host = self._window.centralWidget()
        content = host.layout().itemAt(1).widget() if host and host.layout() else None
        # Keep an alpha-capable top-level for the four corner cutouts. The
        # opaque styles still get an opaque host interior and retain their
        # ordinary central-widget polish. Only a theme that opted into window
        # translucency gets a transparent content child.
        surfaces = [self._window, host]
        if getattr(self._window, '_flashlark_theme_translucent', False):
            surfaces.append(content)
        for surface in surfaces:
            if surface is None:
                continue
            surface.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
            surface.setAttribute(_enum(Qt, 'WA_NoSystemBackground', 'WidgetAttribute'))
            surface.setAttribute(_enum(Qt, 'WA_StyledBackground', 'WidgetAttribute'), False)
            if surface is host or surface is content:
                surface.setAutoFillBackground(False)
            surface.update()

    def _load_blur_bridge(self):
        if self._blur_api is not None:
            return self._blur_api is not False
        library_path = Path(__file__).with_name('libflashlark_kwin_blur.so')
        if not library_path.exists():
            self._blur_api = False
            return False
        try:
            from shiboken6 import getCppPointer
            self._blur_library = ctypes.CDLL(str(library_path))
            self._initialize_effects = self._blur_library.flashlark_initialize_effects
            self._initialize_effects.argtypes = ()
            self._initialize_effects.restype = ctypes.c_bool
            self._blur_api = self._blur_library.flashlark_set_blur
            self._blur_api.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_int)
            self._blur_api.restype = ctypes.c_bool
            self._get_cpp_pointer = lambda widget: getCppPointer(widget)[0]
            self._initialize_effects()
            return True
        except (OSError, ImportError, AttributeError):
            self._blur_api = False
            return False

    def _update_blur(self):
        policy = _kvantum_policy()
        should_manage = policy['active'] and policy['supported'] and policy['translucent'] and policy['blur']
        if should_manage:
            if self._blur_api is None:
                self._load_blur_bridge()
            if self._blur_api is False:
                self._window.setProperty('Kvantum.ManageBlurRegion', False)
                return
            # This optional contract suppresses only Kvantum's BlurHelper for
            # this top-level. All palette, SVG and translucency polish remains
            # with Kvantum. Other styles never receive this property.
            self._window.setProperty('Kvantum.ManageBlurRegion', True)
        elif self._owns_blur or bool(self._window.property('Kvantum.ManageBlurRegion')):
            self._window.setProperty('Kvantum.ManageBlurRegion', False)
            if self._owns_blur and self._blur_api is not None and self._blur_api is not False:
                pointer = self._get_cpp_pointer(self._window)
                self._blur_api(pointer, False, 0)
            self._owns_blur = False
            return
        else:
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
        pointer = self._get_cpp_pointer(self._window)
        rounded = not self._window.isMaximized() and not self._window.isFullScreen()
        # Submit the KWindowEffects request as soon as the native surface
        # exists, including before show(). KWin may accept it immediately or
        # become ready later; the normal event-driven retry path remains.
        self._blur_api(pointer, True, CORNER_RADIUS if rounded else 0)
        self._owns_blur = True

    def eventFilter(self, watched, event):
        if watched is self._window and event.type() in (
                _enum(QEvent, 'Show', 'Type'), _enum(QEvent, 'ActivationChange', 'Type')):
            QTimer.singleShot(0, self._restore_translucent_surface)
        if watched is self._window and event.type() in (
                _enum(QEvent, 'ApplicationPaletteChange', 'Type'),
                _enum(QEvent, 'PaletteChange', 'Type'),
                _enum(QEvent, 'StyleChange', 'Type')):
            self._update_blur()
            self._window.centralWidget().update()
            self.titlebar.update()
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
    # Capture any transparency requested by the active style before changing
    # the window flags. Rounded corner cutouts require an alpha-capable native
    # surface even for opaque themes; their interior is painted fully opaque.
    style_requested_translucency = window.testAttribute(
        _enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
    policy = _kvantum_policy()
    window._flashlark_style_requested_translucency = style_requested_translucency
    window._flashlark_theme_translucent = bool(
        style_requested_translucency or (policy['active'] and policy['translucent']))
    blur_bridge_exists = Path(__file__).with_name('libflashlark_kwin_blur.so').is_file()
    if policy['active'] and policy['supported'] and policy['translucent'] and policy['blur'] and blur_bridge_exists:
        # Set the opt-out before changing the flags, taking the central widget
        # or creating a native surface. Kvantum can then skip its BlurHelper at
        # the first polish while retaining every other style operation.
        window.setProperty('Kvantum.ManageBlurRegion', True)
    window.setWindowFlags(window.windowFlags() | _enum(Qt, 'FramelessWindowHint', 'WindowType'))
    if ENABLE_ALPHA_SURFACE:
        # Qt requires translucency on the native top-level window for child
        # overlays to expose the desktop at rounded corners.
        window.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
    # Replacing QMainWindow's central widget deletes the old one. Detach it
    # first so its parent is cleared before it is reparented into our host.
    central = window.takeCentralWidget()
    if central is not None and ENABLE_ALPHA_SURFACE and window._flashlark_theme_translucent:
        # The original central QWidget becomes a child surface beneath the
        # frameless host. Keep its empty area alpha-transparent so it does not
        # cover Kvantum's translucent window background or KWin's blur.
        central.setAttribute(_enum(Qt, 'WA_TranslucentBackground', 'WidgetAttribute'))
        central.setAttribute(_enum(Qt, 'WA_NoSystemBackground', 'WidgetAttribute'))
        central.setAutoFillBackground(False)
    host = _TitleBarHost(window)
    host.setObjectName('flashlarkTitleBarHost')
    if ENABLE_ALPHA_SURFACE:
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
    handle = window.windowHandle()
    if handle is not None:
        try:
            handle.screenChanged.connect(titlebar._screen_changed)
        except (AttributeError, TypeError):
            pass
    controller._update_blur()
    return titlebar
