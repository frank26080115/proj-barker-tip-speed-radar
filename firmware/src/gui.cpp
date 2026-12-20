// Core 1 screen navigation, touch handling and composition. See docs/gui-design.md.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "gui.h"
#include "barker_common.h"
#include "artificial_horizon.h"
#include "battery.h"
#include "capture.h"
#include "configure_screen.h"
#include "feedback.h"
#include "imu.h"
#include "nvm.h"
#include "plot.h"
#include "sprites.h"
#include <M5Unified.h>

namespace barker::Gui
{
// -----------------------------------------------------------------------------
// Private state
// -----------------------------------------------------------------------------

static TimeUs flashUntil;
static bool   rightDown;

// -----------------------------------------------------------------------------
// Function Prototypes
// -----------------------------------------------------------------------------

static void drawRightButton(Screen screen, TimeUs nowUs);

// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

bool init()
{
    // Set up the landscape dashboard after the display and saved settings are ready.
    // Check canvas allocation before trying to draw any of the layers.
    return false;
}

Input readInput(TimeUs nowUs)
{
    // Snapshot BtnA/B/C and the screen touch once. Don't count the same finger twice
    // in the bottom button area. Preserve the press time through a hold.
    Input input{};
    if (currentScreen == Screen::Configure || Imu::available())
    {
        input.right.down     = M5.BtnC.isPressed();
        input.right.pressed  = M5.BtnC.wasPressed();
        input.right.released = M5.BtnC.wasReleased();
    }
    return input;
}

void handleInput(const Input& input, TimeUs nowUs)
{
    rightDown = input.right.down;
    if (currentScreen == Screen::Dashboard)
    {
        if (!Imu::available())
        {
            Capture::setCompensation(false);
            flashUntil = 0;
        }
        else if (input.right.pressed)
        {
            Capture::setCompensation(!Capture::compensated());
            Feedback::onPress(Button::Right, nowUs);
            flashUntil = nowUs + cfg::kButtonFlashMs * constants::kUsPerMs;
        }
    }
    // Dashboard: left clears immediately. After five seconds open ConfigureScreen
    // with a draft copy and require release before interpreting a new left press.
    // Center edges go to Capture::setHeld immediately. Right toggles compensation.
    // While idle, map a plot drag to a ring slot and latch it on lift.
    //
    // Configuration: suppress dashboard actions and force the laser off. On Save,
    // persist the draft with Nvm::save before replacing settings. Discard restores
    // the dashboard without applying edits. Swallow the exit press until release.
    //
    // On accepted button presses call Feedback::onPress once and start the outline.
}

void draw(TimeUs nowUs)
{
    drawRightButton(currentScreen, nowUs);
    static Canvas horizon(&M5.Display);
    static TimeUs nextFrame;
    static bool   visible;
    const int     x = constants::kDisplayWidth - cfg::kHorizonWidth;
    if (currentScreen != Screen::Dashboard || !Capture::compensated())
    {
        if (visible)
        {
            M5.Display.fillRect(x, 0, cfg::kHorizonWidth, cfg::kButtonY, cfg::kBackground);
        }
        visible = false;
        return;
    }
    if (visible && nowUs < nextFrame)
    {
        return;
    }
    if (!horizon.getBuffer() && !horizon.createSprite(cfg::kHorizonWidth, cfg::kButtonY))
    {
        return;
    }
    ArtificialHorizon::draw(horizon, Imu::latest());
    horizon.pushSprite(x, 0);
    visible   = true;
    nextFrame = nowUs + cfg::kFramePeriodMs * constants::kUsPerMs;
    // Draw at the frame deadline even if no new speed arrived. The live horizon and
    // button outlines must remain responsive while reviewing a stopped measurement.
    //
    // Dashboard: Plot::draw, the optional ArtificialHorizon::draw with Imu::latest(),
    // and Battery::icon over the plot at (0,0). Configuration: ConfigureScreen::draw.
    // Finish either screen with its bottom controls, then present the composed frame.
}

// -----------------------------------------------------------------------------
// Bottom bar
// -----------------------------------------------------------------------------

static void drawRightButton(Screen screen, TimeUs nowUs)
{
    const bool save     = screen == Screen::Configure;
    const bool show     = save || Imu::available();
    const bool outline  = show && (rightDown || nowUs < flashUntil);
    static int previous = 0;
    const int  state    = !show ? 0 : (save ? 2 : 1) + (outline ? 4 : 0);
    if (state == previous)
    {
        return;
    }
    previous        = state;
    constexpr int x = cfg::kRightCenterX - SPRITE_ANGLE_WIDTH / 2;
    M5.Display.fillRect(x, cfg::kButtonY, SPRITE_ANGLE_WIDTH, SPRITE_ANGLE_HEIGHT, cfg::kBackground);
    if (!show)
    {
        return;
    }
    M5.Display.drawPng(save ? sprite_save : sprite_angle,
                       save ? SPRITE_SAVE_BYTES : SPRITE_ANGLE_BYTES,
                       x,
                       cfg::kButtonY);
    if (outline)
    {
        M5.Display.drawRect(x, cfg::kButtonY, SPRITE_ANGLE_WIDTH, SPRITE_ANGLE_HEIGHT, cfg::kWhite);
    }
    // Center the left, middle and right graphics at X=53,160,266 using sprite widths.
    // Dashboard uses trash / radar / angle. Configuration uses trash / blank / save.
    // Outline in white, green for radar. From the first visible frame keep the outline
    // for at least 100 ms and until release. The minimum is visual only.
}
} // namespace barker::Gui
