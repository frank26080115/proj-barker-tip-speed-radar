#ifndef LV_CONF_H
#define LV_CONF_H

// LVGL 9.4. Use the platform heap instead of reserving a second static heap
// alongside the radar buffers.
#define LV_COLOR_DEPTH 16
#define LV_USE_STDLIB_MALLOC LV_STDLIB_CLIB
#define LV_USE_OS LV_OS_NONE
#define LV_BUILD_EXAMPLES 0
#define LV_BUILD_DEMOS 0

// M5GFX uses LVGL's font data for the two sizes in configure_screen.cpp.
#define LV_FONT_MONTSERRAT_22 1
#define LV_FONT_MONTSERRAT_28 1
#define LV_FONT_MONTSERRAT_14 0
#define LV_FONT_DEFAULT &lv_font_montserrat_22

// M5GFX 0.2.20's font renderer also accepts these legacy formats. LVGL 9.4
// removed their names. Preserve the values from M5GFX's lv_font/font.h.
#define LV_FONT_GLYPH_FORMAT_A1_ALIGNED 0x011
#define LV_FONT_GLYPH_FORMAT_A2_ALIGNED 0x012
#define LV_FONT_GLYPH_FORMAT_A4_ALIGNED 0x014

// The current screens draw their own controls. Enable widgets as we use them.
#define LV_USE_ANIMIMG 0
#define LV_USE_ARC 0
#define LV_USE_ARCLABEL 0
#define LV_USE_BAR 0
#define LV_USE_BUTTON 0
#define LV_USE_BUTTONMATRIX 0
#define LV_USE_CALENDAR 0
#define LV_USE_CANVAS 0
#define LV_USE_CHART 0
#define LV_USE_CHECKBOX 0
#define LV_USE_DROPDOWN 0
#define LV_USE_IMAGE 0
#define LV_USE_IMAGEBUTTON 0
#define LV_USE_KEYBOARD 0
#define LV_USE_LABEL 0
#define LV_USE_LED 0
#define LV_USE_LINE 0
#define LV_USE_LIST 0
#define LV_USE_LOTTIE 0
#define LV_USE_MENU 0
#define LV_USE_MSGBOX 0
#define LV_USE_ROLLER 0
#define LV_USE_SCALE 0
#define LV_USE_SLIDER 0
#define LV_USE_SPAN 0
#define LV_USE_SPINBOX 0
#define LV_USE_SPINNER 0
#define LV_USE_SWITCH 0
#define LV_USE_TABLE 0
#define LV_USE_TABVIEW 0
#define LV_USE_TEXTAREA 0
#define LV_USE_TILEVIEW 0
#define LV_USE_WIN 0
#define LV_USE_THEME_DEFAULT 0
#define LV_USE_THEME_SIMPLE 0
#define LV_USE_THEME_MONO 0
#define LV_USE_FLEX 0
#define LV_USE_GRID 0
#define LV_USE_OBSERVER 0

#endif // LV_CONF_H
