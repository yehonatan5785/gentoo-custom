/* Small ABI bridge to KDE's supported blur-behind API for PySide6. */
#include <KWindowEffects>

#include <QPainterPath>
#include <QRegion>
#include <QWidget>

extern "C" bool flashlark_set_blur(void *widgetPointer, bool enabled, int radius)
{
    auto *widget = static_cast<QWidget *>(widgetPointer);
    if (!widget || !widget->windowHandle()) {
        return false;
    }

    if (!KWindowEffects::isEffectAvailable(KWindowEffects::BlurBehind)) {
        return false;
    }

    QRegion region;
    if (enabled && radius > 0 && !widget->isMaximized() && !widget->isFullScreen()) {
        QPainterPath rounded;
        rounded.addRoundedRect(widget->rect(), radius, radius);
        region = QRegion(rounded.toFillPolygon().toPolygon());
    }
    KWindowEffects::enableBlurBehind(widget->windowHandle(), enabled, region);
    return true;
}
