/* Small ABI bridge to KDE's supported blur-behind API for PyQt6. */
#include <KWindowEffects>
#include <KSvg/FrameSvg>

#include <QImage>
#include <QPainter>
#include <QPainterPath>
#include <QRegion>
#include <QString>
#include <QWidget>

extern "C" bool flashlark_initialize_effects()
{
    // Force creation of KF6's platform effects backend while QApplication is
    // alive but before the Batchlark QWindow/native Wayland surface is made.
    // On Wayland the blur manager may still be pending; KWindowEffects keeps
    // its extension active state and updates it asynchronously from the
    // registry without blocking the GUI thread.
    const bool available = KWindowEffects::isEffectAvailable(KWindowEffects::BlurBehind);
    return available;
}

extern "C" bool flashlark_set_blur(void *widgetPointer, bool enabled, int radius)
{
    auto *widget = static_cast<QWidget *>(widgetPointer);
    if (!widget || !widget->windowHandle()) {
        return false;
    }

    QRegion region;
    if (enabled && radius > 0 && !widget->isMaximized() && !widget->isFullScreen()) {
        QPainterPath rounded;
        rounded.addRoundedRect(widget->rect(), radius, radius);
        region = QRegion(rounded.toFillPolygon().toPolygon());
    }
    // KWindowEffects caches this region and replays it when its Wayland
    // BlurManager extension becomes active. Do not gate this call on
    // isEffectAvailable(): on Wayland the registry announcement is
    // asynchronous and the first query commonly returns false during startup.
    KWindowEffects::enableBlurBehind(widget->windowHandle(), enabled, region);
    // True means KWindowEffects accepted the request into its per-window
    // state; it does not mean the compositor has rendered the effect yet.
    return true;
}

extern "C" bool flashlark_render_aurorae_frame(const char *svgPath,
                                                const char *elementPrefix,
                                                int pixelWidth,
                                                int pixelHeight,
                                                int bytesPerLine,
                                                double devicePixelRatio,
                                                unsigned char *pixels)
{
    if (!svgPath || !elementPrefix || !pixels || pixelWidth <= 0 || pixelHeight <= 0 || bytesPerLine <= 0
        || devicePixelRatio <= 0.0) {
        return false;
    }

    QImage image(pixels, pixelWidth, pixelHeight, bytesPerLine, QImage::Format_ARGB32_Premultiplied);
    image.setDevicePixelRatio(devicePixelRatio);
    image.fill(Qt::transparent);

    KSvg::FrameSvg renderer;
    renderer.setImagePath(QString::fromUtf8(svgPath));
    renderer.setDevicePixelRatio(devicePixelRatio);
    renderer.setElementPrefix(QString::fromUtf8(elementPrefix));
    if (!renderer.isValid() || !renderer.hasElementPrefix(QString::fromUtf8(elementPrefix))) {
        return false;
    }

    renderer.resizeFrame(QSizeF(pixelWidth / devicePixelRatio, pixelHeight / devicePixelRatio));
    QPainter painter(&image);
    renderer.paintFrame(&painter);
    return true;
}
