// Core 1 touch handling and display composition. See docs/gui-design.md.
// Keep input edges on the fast loop, independent of how often we push pixels.

#include "gui.h"
#include "barker_common.h"
#include "artificial_horizon.h"
#include "battery.h"
#include "capture.h"
#include "configure_screen.h"
#include "feedback.h"
#include "imu.h"
#include "laser.h"
#include "nvm.h"
#include "plot.h"
#include "sprites.h"
#include <M5Unified.h>
#include <esp_timer.h>

namespace barker::Gui
{
// -----------------------------------------------------------------------------
// Private state
// -----------------------------------------------------------------------------

struct Flash
{
    bool   pending;
    TimeUs until;
};

static Canvas canvas;
static Input  previous{};
static Flash  flashes[3]{};
static bool   waitForRelease, saveFailed, editingChanged;
static bool   leftHold;
static TimeUs nextFrame;
static bool   repaint = true;

static void        dashboardInput(const Input& input, TimeUs nowUs);
static void        configurationInput(const Input& input, TimeUs nowUs);
static void        press(Button button, TimeUs nowUs);
static void        drawButtons(bool showAngle, unsigned outlines);
static void        present(int x, int y, int w, int h);
static ButtonState edge(bool down, const ButtonState& old, TimeUs nowUs);
static unsigned    activeOutlines(TimeUs nowUs);

// -----------------------------------------------------------------------------
// Main flow
// -----------------------------------------------------------------------------

bool init()
{
    // Keep the 150 KiB framebuffer out of the internal heap needed by ADC DMA.
    // The original Core2 has PSRAM. Allow internal allocation if it's absent.
    canvas.setPsram(psramFound());
    canvas.setColorDepth(16);
    return canvas.createSprite(constants::kDisplayWidth, constants::kDisplayHeight) != nullptr;
}

Input readInput(TimeUs nowUs)
{
    // The Core2's touch panel extends below the LCD. Accept both the visible
    // graphics and the bezel below them as the same buttons. Track the region
    // where each finger landed so a plot drag can never slide onto Delete.
    bool  buttons[3]{};
    Input input{};
    for (int i = 0; i < M5.Touch.getCount(); ++i)
    {
        const auto& touch = M5.Touch.getDetail(i);
        if (!touch.isPressed())
        {
            continue;
        }
        if (touch.base_y >= cfg::kButtonY)
        {
            if (touch.base_x >= 0 && touch.base_x < constants::kDisplayWidth)
            {
                buttons[touch.base_x * 3 / constants::kDisplayWidth] = true;
            }
        }
        else if (!input.touchDown)
        {
            input.touchDown    = true;
            input.touchPressed = !previous.touchDown;
            input.touchX       = touch.x;
            input.touchY       = touch.y;
        }
    }
    input.left   = edge(buttons[0], previous.left, nowUs);
    input.center = edge(buttons[1], previous.center, nowUs);
    input.right  = edge(buttons[2], previous.right, nowUs);
    previous     = input;
    return input;
}

void handleInput(const Input& input, TimeUs nowUs)
{
    // Always service release first. The 100 ms flash and any remaining USB
    // traffic must never extend acquisition or hold the MOSFET on.
    if (input.center.released)
    {
        Capture::setHeld(false, nowUs);
    }
    if (!Imu::available())
    {
        Capture::setCompensation(false, nowUs);
    }

    if (waitForRelease)
    {
        // Save and discard occupy the same positions as Angle and Delete.
        // Swallow the entire gesture before accepting actions on the new page.
        waitForRelease = input.left.down || input.center.down || input.right.down || input.touchDown;
        return;
    }

    if (currentScreen == Screen::Configure)
    {
        configurationInput(input, nowUs);
    }
    else
    {
        dashboardInput(input, nowUs);
    }
}

void draw(TimeUs nowUs)
{
    static uint32_t       revision;
    static const uint8_t* batteryData;
    static bool           lastAngle, lastFault, lastSaveError;
    static unsigned       lastOutlines;
    const bool            config   = currentScreen == Screen::Configure;
    const bool            angle    = Imu::available();
    const bool            horizon  = !config && Capture::compensated();
    const unsigned        outlines = activeOutlines(nowUs);
    // A second tap inside the first 100 ms must restart the timer even if the
    // outline is already on. Otherwise pending would never be consumed.
    const bool newPress = flashes[0].pending || flashes[1].pending || flashes[2].pending;
    const bool buttonsChanged =
        repaint || newPress || lastOutlines != outlines || lastAngle != angle || lastSaveError != saveFailed;

    // A press paints immediately. Continuous motion and plot dragging are
    // paced separately, so they can't starve the input loop.
    if (!buttonsChanged && !editingChanged && nowUs < nextFrame)
    {
        return;
    }
    nextFrame = nowUs + cfg::kFramePeriodMs * constants::kUsPerMs;

    const auto battery     = Battery::icon();
    const bool bodyChanged = repaint || (config ? editingChanged
                                                : revision != Capture::revision() || batteryData != battery.data ||
                                                      lastFault != Capture::faulted());
    if (bodyChanged)
    {
        if (config)
        {
            ConfigureScreen::draw(canvas);
            canvas.drawFastHLine(0, cfg::kButtonDividerY, constants::kDisplayWidth, cfg::kDivider);
        }
        else
        {
            Plot::draw(canvas, Capture::history(), settings, horizon);
            // The plot goes behind the icon. Don't reserve 30 columns of data.
            if (battery.data)
            {
                canvas.drawPng(battery.data, battery.bytes, 0, 0);
            }
            if (Capture::faulted())
            {
                canvas.setTextSize(1);
                canvas.setTextDatum(top_center);
                canvas.setTextColor(cfg::kRed);
                canvas.drawString("RADAR ERROR", cfg::kMiddleCenterX, 2, &fonts::Font2);
            }
        }
    }

    // Always use the live attitude, even with a selection frozen on the plot.
    // A 50 x 200 strip costs a fraction of the SPI time of a full refresh.
    if (horizon)
    {
        ArtificialHorizon::draw(canvas, Imu::latest());
    }
    if (buttonsChanged)
    {
        drawButtons(angle, outlines);
        present(0, cfg::kButtonY, constants::kDisplayWidth, constants::kDisplayHeight - cfg::kButtonY);
        // Time the minimum flash from its first appearance on the LCD. A short
        // tap can have ended before the first frame is complete.
        const auto shown = esp_timer_get_time();
        for (auto& flash : flashes)
        {
            if (!flash.pending)
            {
                continue;
            }
            flash.pending = false;
            flash.until   = shown + cfg::kButtonFlashMs * constants::kUsPerMs;
        }
    }
    if (bodyChanged)
    {
        present(0, 0, constants::kDisplayWidth, cfg::kButtonY);
    }
    else if (horizon)
    {
        present(constants::kDisplayWidth - cfg::kHorizonWidth, 0, cfg::kHorizonWidth, cfg::kButtonY);
    }

    revision      = Capture::revision();
    batteryData   = battery.data;
    lastFault     = Capture::faulted();
    lastOutlines  = outlines;
    lastAngle     = angle;
    lastSaveError = saveFailed;
    repaint = editingChanged = false;
}

// -----------------------------------------------------------------------------
// Dashboard and configuration actions
// -----------------------------------------------------------------------------

static void dashboardInput(const Input& input, TimeUs nowUs)
{
    if (input.left.pressed)
    {
        Capture::clear(nowUs);
        press(Button::Left, nowUs);
        leftHold = true;
    }
    if (input.left.down)
    {
        if (leftHold && nowUs - input.left.pressedAtUs >= cfg::kConfigureHoldMs * constants::kUsPerMs)
        {
            // Clearing happened on the original press. The editor gets a copy,
            // and requires a positive release before any new action.
            leftHold = false;
            Laser::off();
            ConfigureScreen::open(settings);
            currentScreen = Screen::Configure;
            repaint       = true;
        }
        return;
    }
    if (input.right.pressed && Imu::available())
    {
        Capture::setCompensation(!Capture::compensated(), nowUs);
        press(Button::Right, nowUs);
    }
    if (input.center.pressed)
    {
        Capture::setHeld(true, nowUs);
        press(Button::Center, nowUs);
    }

    // Selection is a physical ring slot. Keep it on lift and ignore blank
    // space before the first sample. A real gap remains selectable.
    if (input.touchDown && input.touchY >= 0 && input.touchY < cfg::kButtonDividerY &&
        Capture::phase() == CapturePhase::Idle)
    {
        const auto slot = Plot::slotAt(Capture::history(), input.touchX, Capture::compensated());
        if (slot >= 0)
        {
            Capture::select(slot);
        }
    }
}

static void configurationInput(const Input& input, TimeUs nowUs)
{
    using ConfigureScreen::Action;
    const auto action = ConfigureScreen::poll(input);
    if (action == Action::Editing)
    {
        return;
    }
    saveFailed     = false;
    editingChanged = true;
    if (action == Action::Changed)
    {
        Feedback::vibrate(nowUs, cfg::kHapticMs);
        return;
    }

    press(action == Action::Discard ? Button::Left : Button::Right, nowUs);
    if (action == Action::Invalid)
    {
        return;
    }
    if (action == Action::Save)
    {
        // Never tell the operator a change succeeded if flash refused it.
        // Keep the draft open for a retry, and retain the old live settings.
        if (!Nvm::save(ConfigureScreen::draft()))
        {
            saveFailed = true;
            return;
        }
        settings = ConfigureScreen::draft();
    }
    currentScreen = Screen::Dashboard;
    repaint = waitForRelease = true;
}

// -----------------------------------------------------------------------------
// Button feedback and display helpers
// -----------------------------------------------------------------------------

static void press(Button button, TimeUs nowUs)
{
    flashes[unsigned(button)].pending = true;
    Feedback::onPress(button, nowUs);
}

static void drawButtons(bool showAngle, unsigned outlines)
{
    constexpr int y      = cfg::kButtonY;
    constexpr int height = constants::kDisplayHeight - y;
    canvas.fillRect(0, y, constants::kDisplayWidth, height, cfg::kBackground);
    const auto draw = [&](Button button, int center, const uint8_t* data, size_t size, int width)
    {
        const int x = center - width / 2;
        canvas.drawPng(data, size, x, y);
        if (outlines & (1u << unsigned(button)))
        {
            canvas.drawRect(x, y, width, height, button == Button::Center ? cfg::kGreen : cfg::kWhite);
        }
    };

    draw(Button::Left, cfg::kLeftCenterX, sprite_trash, SPRITE_TRASH_BYTES, SPRITE_TRASH_WIDTH);
    if (currentScreen == Screen::Configure)
    {
        draw(Button::Right, cfg::kRightCenterX, sprite_save, SPRITE_SAVE_BYTES, SPRITE_SAVE_WIDTH);
        if (saveFailed)
        {
            canvas.setTextColor(cfg::kRed);
            canvas.setTextDatum(middle_center);
            canvas.drawString("Save failed", cfg::kMiddleCenterX, y + height / 2, &fonts::Font2);
        }
    }
    else
    {
        draw(Button::Center, cfg::kMiddleCenterX, sprite_radar, SPRITE_RADAR_BYTES, SPRITE_RADAR_WIDTH);
        if (showAngle)
        {
            draw(Button::Right, cfg::kRightCenterX, sprite_angle, SPRITE_ANGLE_BYTES, SPRITE_ANGLE_WIDTH);
        }
    }
}

static void present(int x, int y, int w, int h)
{
    M5.Display.setClipRect(x, y, w, h);
    canvas.pushSprite(&M5.Display, 0, 0);
    M5.Display.clearClipRect();
}

static ButtonState edge(bool down, const ButtonState& old, TimeUs nowUs)
{
    return {down, down && !old.down, !down && old.down, down && !old.down ? nowUs : old.pressedAtUs};
}

static unsigned activeOutlines(TimeUs nowUs)
{
    unsigned   mask   = 0;
    const bool down[] = {previous.left.down, previous.center.down, previous.right.down};
    for (int i = 0; i < 3; ++i)
    {
        auto& flash = flashes[i];
        if (!down[i] && nowUs >= flash.until)
        {
            flash.until = 0;
        }
        if (flash.pending || flash.until)
        {
            mask |= 1u << i;
        }
    }
    return mask;
}
} // namespace barker::Gui
