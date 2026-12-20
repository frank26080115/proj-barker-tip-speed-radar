// Core 1 USB command and sample stream. See docs/usb-debugging.md.
#include "cli.h"
#include "barker_common.h"
#include "imu.h"
#include "radar.h"

#include <Arduino.h>
#include <M5Unified.h>
#include <cmath>
#include <cstdio>
#include <cstring>

#define EMBEDDED_CLI_IMPL
#include <embedded_cli.h>

namespace barker::Cli
{
// -----------------------------------------------------------------------------
// Private state
// -----------------------------------------------------------------------------

constexpr uint32_t kTestMs = 500;
constexpr size_t   kChunk  = 256;

struct Reading
{
    CaptureId   capture;
    SampleIndex index;
    float       speedMps;
    bool        valid;
};

static EmbeddedCli* parser;
static Reading      reading{};
static bool         streaming;
static bool         shaking;
static uint32_t     shakeStart;
static SampleDump   dump{};
static bool         borrowed;
static uint32_t     word;
static char         pending[kChunk];
static size_t       sent, length;
static char         replies[512];
static size_t       replyLength;

static void     command(EmbeddedCli*, CliCommand* cmd);
static void     pumpOutput();
static void     prepareChunk();
static void     release();
static void     reply(const char* text);
static uint16_t magnitude(uint32_t bin);

// -----------------------------------------------------------------------------
// Main flow
// -----------------------------------------------------------------------------

bool init()
{
    if (parser)
    {
        return true;
    }
    auto* config               = embeddedCliDefaultConfig();
    config->invitation         = "";
    config->enableAutoComplete = false;
    parser                     = embeddedCliNew(config);
    if (!parser)
    {
        return false;
    }

    // Suppress terminal editing, echo and prompts. Only our framed output reaches USB.
    parser->writeChar = [](EmbeddedCli*, char) {};
    parser->onCommand = command;
    return true;
}

void poll()
{
    if (!parser)
    {
        return;
    }
    if (shaking && uint32_t(millis() - shakeStart) >= kTestMs)
    {
        M5.Power.setVibration(0);
        shaking = false;
    }

    // Keep processing stop even when the transmit buffer is full.
    for (int i = 0; i < 48 && Serial.available(); ++i)
    {
        int c = Serial.read();
        if (c >= 0)
        {
            embeddedCliReceiveChar(parser, char(c));
        }
    }
    embeddedCliProcess(parser);
    pumpOutput();
}

void onReading(const RadarEvent& event, float speedMps, bool valid)
{
    // Capture supplies the final, possibly compensated speed before the dump is offered.
    reading = {event.capture, event.index, speedMps, valid};
}

// -----------------------------------------------------------------------------
// Commands
// -----------------------------------------------------------------------------

static void command(EmbeddedCli*, CliCommand* cmd)
{
    const char* name = cmd->name;
    if (cmd->args)
    {
        reply("ERR arguments");
    }
    else if (!strcmp(name, "start"))
    {
        streaming = true;
        Radar::setDumpEnabled(true);
    }
    else if (!strcmp(name, "stop"))
    {
        streaming = false;
        Radar::setDumpEnabled(false);
        if (borrowed)
        {
            release();
            // Terminate a partial line so the next response starts cleanly.
            pending[0] = '\n';
            sent       = 0;
            length     = 1;
        }
    }
    else if (!strcmp(name, "imu"))
    {
        const auto a = Imu::latest();
        if (!a.valid)
        {
            reply("IMU unavailable");
            return;
        }
        char line[96];
        snprintf(line, sizeof(line), "IMU roll=%.2f pitch=%.2f yaw=%.2f", a.rollDeg, a.pitchDeg, a.yawDeg);
        reply(line);
    }
    else if (!strcmp(name, "beep"))
    {
        if (!M5.Speaker.tone(cfg::kBeepHz, kTestMs))
        {
            reply("ERR speaker");
        }
    }
    else if (!strcmp(name, "shake"))
    {
        M5.Power.setVibration(255);
        shakeStart = millis();
        shaking    = true;
    }
    else if (!strcmp(name, "version"))
    {
        reply(kFirmwareVersion);
    }
    else if (!strcmp(name, "reboot"))
    {
        M5.Power.setVibration(0);
        ESP.restart();
    }
    else
    {
        reply("ERR command");
    }
}

// -----------------------------------------------------------------------------
// Nonblocking transmission
// -----------------------------------------------------------------------------

static void pumpOutput()
{
    if (sent == length)
    {
        sent = length = 0;
        if (borrowed)
        {
            prepareChunk();
        }
        else if (replyLength)
        {
            length = replyLength < kChunk ? replyLength : kChunk;
            memcpy(pending, replies, length);
            replyLength -= length;
            memmove(replies, replies + length, replyLength);
        }
        else if (streaming && Radar::acquireDump(dump))
        {
            borrowed           = true;
            word               = 0;
            const bool   valid = reading.valid && reading.capture == dump.capture && reading.index == dump.index;
            const bool   mph   = settings.unit == SpeedUnit::Mph;
            const double speed =
                valid ? (mph ? reading.speedMps / constants::kMpsPerMph : reading.speedMps * constants::kKmhPerMps)
                      : NAN;
            length = snprintf(pending,
                              kChunk,
                              "RADARIF[%lu]:%.1f;%s;",
                              (unsigned long)millis(),
                              speed,
                              mph ? "MPH" : "KM/H");
        }
    }
    int room = Serial.availableForWrite();
    if (room <= 0 || sent == length)
    {
        return;
    }
    size_t bytes = length - sent;
    if (bytes > size_t(room))
    {
        bytes = room;
    }
    sent += Serial.write(reinterpret_cast<const uint8_t*>(pending + sent), bytes);
}

static void prepareChunk()
{
    static constexpr char hex[] = "0123456789ABCDEF";
    while (length + 6 <= kChunk)
    {
        uint16_t value = word < dump.count ? dump.raw[word] : magnitude(word - dump.count);
        for (int shift = 12; shift >= 0; shift -= 4)
        {
            pending[length++] = hex[(value >> shift) & 15];
        }
        ++word;
        if (word == dump.count)
        {
            pending[length++] = ';';
        }
        if (word == 2 * dump.count)
        {
            pending[length++] = ';';
            pending[length++] = '\n';
            release();
            break;
        }
    }
}

static void release()
{
    Radar::releaseDump();
    dump     = {};
    borrowed = false;
}

static void reply(const char* text)
{
    // Defer replies until the current radar line finishes.
    size_t n = strlen(text);
    if (replyLength + n + 1 > sizeof(replies))
    {
        return;
    }
    memcpy(replies + replyLength, text, n);
    replyLength += n;
    replies[replyLength++] = '\n';
}

static uint16_t magnitude(uint32_t bin)
{
    // Fixed scale across captures. One LSB is 1/16 ADC count after normalization by N.
    const float* pair   = dump.bins + 2 * bin;
    float        scaled = hypotf(pair[0], pair[1]) * (16.0f / dump.count);
    return uint16_t(lroundf(fminf(65535.0f, scaled)));
}
} // namespace barker::Cli
