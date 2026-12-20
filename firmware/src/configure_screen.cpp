// Speed limit, units and laser mode share a single draft. See docs/gui-design.md.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "configure_screen.h"
#include "barker_common.h"
#include "sprites.h"

#include <M5GFX.h>
#include <cstdio>

namespace barker::ConfigureScreen
{
// -----------------------------------------------------------------------------
// Private state
// -----------------------------------------------------------------------------

// The editor works in tenths so every touch changes exactly one displayed digit.
constexpr int   kPlace[constants::kLimitDigits] = {1000, 100, 10, 1};
static Settings pending                         = cfg::kDefaultSettings;
static bool     waitForRelease;
static bool     invalidLimit;

static bool editAt(int x, int y);
static void drawDigits(Canvas& canvas);
static void drawUnits(Canvas& canvas);
static void drawLaserMode(Canvas& canvas);

// -----------------------------------------------------------------------------
// Main flow
// -----------------------------------------------------------------------------

void open(const Settings& saved)
{
    pending        = saved;
    invalidLimit   = false;
    waitForRelease = true;
}

Action poll(const Input& input)
{
    // The same left button clears history, opens this screen and discards the draft.
    // Require a lift after the five-second hold so one press can't do all three.
    if (waitForRelease)
    {
        waitForRelease = input.left.down || input.center.down || input.right.down || input.touchDown;
        return Action::Editing;
    }
    if (input.left.pressed)
    {
        return Action::Discard;
    }
    if (input.right.pressed)
    {
        // Going through 000.0 is fine while editing. Never persist it as the plot scale.
        invalidLimit =
            pending.limitTenths < constants::kMinLimitTenths || pending.limitTenths > constants::kMaxLimitTenths;
        return invalidLimit ? Action::Invalid : Action::Save;
    }

    // Only accept the initial touch. Dragging into an adjacent cell or holding a
    // laser icon must not repeat, even if a new frame has already been drawn.
    if (input.touchPressed && editAt(input.touchX, input.touchY))
    {
        invalidLimit = false;
        return Action::Changed;
    }
    return Action::Editing;
}

const Settings& draft()
{
    return pending;
}

void draw(Canvas& canvas)
{
    // The GUI owns the divider and the entire button row on both screens.
    canvas.fillRect(0, 0, constants::kDisplayWidth, cfg::kButtonDividerY, cfg::kBackground);
    const auto style = canvas.getTextStyle();
    canvas.setTextSize(1);
    canvas.setTextPadding(0);
    canvas.setTextDatum(lgfx::textdatum_t::middle_center);
    canvas.setTextColor(invalidLimit ? cfg::kRed : cfg::kWhite);
    char minimum[32];
    if (invalidLimit)
    {
        snprintf(minimum,
                 sizeof(minimum),
                 "Minimum %03d.%d",
                 constants::kMinLimitTenths / 10,
                 constants::kMinLimitTenths % 10);
    }
    canvas.drawString(invalidLimit ? minimum : "Configure Speed Limit",
                      constants::kDisplayWidth / 2,
                      cfg::kConfigTitleY,
                      &lgfx::fonts::lv_font_montserrat_22);
    canvas.setTextColor(cfg::kWhite);
    drawDigits(canvas);
    drawUnits(canvas);
    drawLaserMode(canvas);
    canvas.setTextStyle(style);
}

// -----------------------------------------------------------------------------
// Touch targets
// -----------------------------------------------------------------------------

static bool editAt(int x, int y)
{
    // The whole strip is tappable, including the gaps between dashes and the
    // empty space below the red X. This screen never energizes the laser.
    if (x >= cfg::kLaserTouchLeft && x < constants::kDisplayWidth && y >= cfg::kLaserIconY &&
        y < cfg::kLaserIconY + cfg::kLaserIconHeight)
    {
        switch (pending.laserMode)
        {
        case LaserMode::Continuous:
            pending.laserMode = LaserMode::Blink;
            break;
        case LaserMode::Blink:
            pending.laserMode = LaserMode::Off;
            break;
        case LaserMode::Off:
            pending.laserMode = LaserMode::Continuous;
            break;
        }
        return true;
    }

    // A judge might enter the number first and select the unit last. Keep every
    // digit unchanged. The hit areas extend beyond the thin green outline.
    if (y >= cfg::kUnitY && y < cfg::kButtonDividerY && x >= cfg::kMphCenterX - cfg::kMphWidth / 2 - 10 &&
        x < cfg::kLaserTouchLeft)
    {
        pending.unit = x < (cfg::kMphCenterX + cfg::kKmhCenterX) / 2 ? SpeedUnit::Mph : SpeedUnit::Kmh;
        return true;
    }

    // Give the small signs a whole fingertip's worth of vertical space. Leave
    // the decimal column and the digits themselves inert.
    const bool plus  = y >= cfg::kPlusY - 18 && y < cfg::kDigitY;
    const bool minus = y >= cfg::kMinusY - 17 && y < cfg::kUnitY;
    if (!plus && !minus)
    {
        return false;
    }
    for (int i = 0; i < constants::kLimitDigits; ++i)
    {
        const int offset = x - cfg::kDigitCentersX[i];
        if (offset < -cfg::kDigitTouchHalfWidth || offset > cfg::kDigitTouchHalfWidth)
        {
            continue;
        }
        const int digit       = pending.limitTenths / kPlace[i] % 10;
        const int replacement = (digit + (plus ? 1 : 9)) % 10;
        pending.limitTenths += (replacement - digit) * kPlace[i];
        return true;
    }
    return false;
}

// -----------------------------------------------------------------------------
// Drawing
// -----------------------------------------------------------------------------

static void drawDigits(Canvas& canvas)
{
    // Place each glyph separately. Even a narrow '1' stays under its own +/-
    // controls when the other digits change. Leading zeros are intentional.
    canvas.setTextSize(1.38f, 1.86f);
    for (int i = 0; i < constants::kLimitDigits; ++i)
    {
        const int  x       = cfg::kDigitCentersX[i];
        const char glyph[] = {char('0' + pending.limitTenths / kPlace[i] % 10), '\0'};
        canvas.drawString(glyph, x, cfg::kDigitY + 24, &lgfx::fonts::Orbitron_Light_32);
        canvas.fillRoundRect(x - 10, cfg::kPlusY - 2, 20, 4, 2, cfg::kWhite);
        canvas.fillRoundRect(x - 2, cfg::kPlusY - 10, 4, 20, 2, cfg::kWhite);
        canvas.fillRoundRect(x - 7, cfg::kMinusY - 2, 14, 5, 2, cfg::kWhite);
    }
    canvas.setTextSize(1);
    const int dot = (cfg::kDigitCentersX[2] + cfg::kDigitCentersX[3]) / 2;
    canvas.fillRoundRect(dot - 6, cfg::kDigitY + 28, 12, 11, 3, cfg::kWhite);
}

static void drawUnits(Canvas& canvas)
{
    const int y = cfg::kUnitY + cfg::kUnitHeight / 2;
    canvas.drawString("MPH", cfg::kMphCenterX, y, &lgfx::fonts::lv_font_montserrat_28);
    canvas.drawString("KM/H", cfg::kKmhCenterX, y, &lgfx::fonts::lv_font_montserrat_28);
    const bool mph   = pending.unit == SpeedUnit::Mph;
    const int  x     = mph ? cfg::kMphCenterX : cfg::kKmhCenterX;
    const int  width = mph ? cfg::kMphWidth : cfg::kKmhWidth;
    canvas.drawRect(x - width / 2, cfg::kUnitY, width, cfg::kUnitHeight, cfg::kGreen);
}

static void drawLaserMode(Canvas& canvas)
{
    switch (pending.laserMode)
    {
    case LaserMode::Continuous:
        canvas.drawPng(sprite_laser_mode_on, SPRITE_LASER_MODE_ON_BYTES, cfg::kLaserIconX, cfg::kLaserIconY);
        break;
    case LaserMode::Blink:
        canvas.drawPng(sprite_laser_mode_blink, SPRITE_LASER_MODE_BLINK_BYTES, cfg::kLaserIconX, cfg::kLaserIconY);
        break;
    case LaserMode::Off:
        canvas.drawPng(sprite_laser_mode_off, SPRITE_LASER_MODE_OFF_BYTES, cfg::kLaserIconX, cfg::kLaserIconY);
        break;
    }
}
} // namespace barker::ConfigureScreen
