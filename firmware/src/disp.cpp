// LVGL transport only. Screen layout and button actions belong to the GUI.

#include "disp.h"
#include "barker_consts.h"
#include <M5Unified.h>
#include <lvgl.h>

namespace barker::Disp
{
// A partial redraw needs only 10 KiB. The dashboard already has a full sprite.
alignas(4) static uint16_t pixels[constants::kDisplayWidth * 16];

static void flush(lv_display_t* display, const lv_area_t* area, uint8_t* data);
static void readTouch(lv_indev_t* device, lv_indev_data_t* data);

bool init()
{
    lv_init();
    lv_tick_set_cb([]() -> uint32_t { return millis(); });
    auto* display = lv_display_create(M5.Display.width(), M5.Display.height());
    if (!display)
    {
        return false;
    }
    lv_display_set_color_format(display, LV_COLOR_FORMAT_RGB565);
    lv_display_set_buffers(display, pixels, nullptr, sizeof(pixels), LV_DISPLAY_RENDER_MODE_PARTIAL);
    lv_display_set_flush_cb(display, flush);

    auto* pointer = lv_indev_create();
    if (!pointer)
    {
        return false;
    }
    lv_indev_set_type(pointer, LV_INDEV_TYPE_POINTER);
    lv_indev_set_display(pointer, display);
    lv_indev_set_read_cb(pointer, readTouch);

    // Consume LVGL's initial full-screen refresh before the first dashboard
    // frame. The empty root must never scroll over the M5GFX artwork.
    auto* root = lv_display_get_screen_active(display);
    lv_obj_remove_flag(root, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_style_bg_color(root, lv_color_black(), 0);
    lv_obj_set_style_bg_opa(root, LV_OPA_COVER, 0);
    lv_refr_now(display);
    return true;
}

void poll()
{
    lv_timer_handler();
}

static void flush(lv_display_t* display, const lv_area_t* area, uint8_t* data)
{
    // LVGL uses native RGB565. The typed overload handles SPI byte order
    // without changing the swap setting used by the other M5GFX drawing calls.
    M5.Display.pushImage(area->x1, area->y1, lv_area_get_width(area), lv_area_get_height(area),
                         reinterpret_cast<const lgfx::rgb565_t*>(data));
    // pushImage is synchronous, so LVGL can immediately reuse the strip.
    lv_display_flush_ready(display);
}

static void readTouch(lv_indev_t*, lv_indev_data_t* data)
{
    // M5.update() already sampled the panel. Ignore the off-screen bezel
    // and retain the last valid point when the finger lifts.
    static lv_point_t last{};
    data->state = LV_INDEV_STATE_RELEASED;
    for (int i = 0; i < M5.Touch.getCount(); ++i)
    {
        const auto& touch = M5.Touch.getDetail(i);
        if (touch.isPressed() && touch.base_y < M5.Display.height() && touch.x >= 0 &&
            touch.x < M5.Display.width() && touch.y >= 0 && touch.y < M5.Display.height())
        {
            last = {touch.x, touch.y};
            data->state = LV_INDEV_STATE_PRESSED;
            break;
        }
    }
    data->point = last;
}
} // namespace barker::Disp
