/* Small ABI bridge to KDE's supported blur-behind API for PyQt6. */
#include <KWindowEffects>

#include <QPainterPath>
#include <QRegion>
#include <QWidget>

extern "C" bool batchlark_initialize_effects()
{
    // Force creation of KF6's platform effects backend while QApplication is
    // alive but before the Batchlark QWindow/native Wayland surface is made.
    // On Wayland the blur manager may still be pending; KWindowEffects keeps
    // its extension active state and updates it asynchronously from the
    // registry without blocking the GUI thread.
    const bool available = KWindowEffects::isEffectAvailable(KWindowEffects::BlurBehind);
    return available;
}

extern "C" bool batchlark_set_blur(void *widgetPointer, bool enabled, int radius)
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
