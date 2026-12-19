#include <array>
#include <chrono>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <string>
#include <thread>

#include "lgfx/v1/LGFX_Sprite.hpp"
#include "lgfx/utility/pgmspace.h"

namespace
{
constexpr std::array samples = {
    "12345.67890",
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "abcdefghijklmnopqrstuvwxyz",
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~",
};

struct Font
{
    const char* name;
    const lgfx::IFont* font;
};

// This alternate Font8 bitmap ships in Fonts but has no lgfx::fonts entry.
#include "lgfx/Fonts/Font72x53rle.h"
const lgfx::RLEfont font72x53 = {chrtbl_f72, widtbl_f72, 0, chr_hgt_f72, baseline_f72};

const Font fontEntries[] = {
#include "font_entries.inc"
    {"Font72x53rle", &font72x53},
};

bool renderSample(lgfx::LGFX_Sprite& sprite, const char* sample, const std::string& path);
}

int main()
{
    lgfx::LGFX_Sprite sprite;
    sprite.setColorDepth(24);
    sprite.setTextColor(TFT_WHITE, TFT_BLACK);
    sprite.setTextDatum(lgfx::textdatum_t::top_left);

    for (const auto& entry : fontEntries)
    {
        sprite.setFont(entry.font);
        std::cout << entry.name << '\t' << sprite.fontHeight() << '\n';
        for (size_t index = 0; index < samples.size(); ++index)
        {
            const auto path = std::string(entry.name) + "-" + std::to_string(index) + ".pgm";
            if (!renderSample(sprite, samples[index], path))
            {
                std::cerr << "Could not render " << path << '\n';
                return 1;
            }
        }
    }
}

namespace
{
bool renderSample(lgfx::LGFX_Sprite& sprite, const char* sample, const std::string& path)
{
    // Leave room for glyphs with overhangs. The PNG script trims the margins.
    const int padding = sprite.fontHeight();
    const int width = sprite.textWidth(sample) + 2 * padding;
    const int height = 3 * padding;
    if (padding <= 0 || !sprite.createSprite(width, height))
    {
        return false;
    }
    sprite.fillScreen(TFT_BLACK);
    sprite.drawString(sample, padding, padding);

    std::ofstream file(path, std::ios::binary);
    file << "P5\n" << width << ' ' << height << "\n255\n";
    for (int y = 0; y < height; ++y)
    {
        for (int x = 0; x < width; ++x)
        {
            file.put(static_cast<char>(sprite.readPixelRGB(x, y).R8()));
        }
    }
    sprite.deleteSprite();
    return static_cast<bool>(file);
}
}

// LGFXBase links its timing functions even when drawing to an in-memory sprite.
void lgfx::v1::delay(unsigned long milliseconds)
{
    std::this_thread::sleep_for(std::chrono::milliseconds(milliseconds));
}

// A sprite never touches a hardware panel. Fail if this renderer tries to.
void lgfx::v1::gpio_hi(uint32_t) { std::abort(); }
void lgfx::v1::gpio_lo(uint32_t) { std::abort(); }
void lgfx::v1::pinMode(int_fast16_t, pin_mode_t) { std::abort(); }
