#include <unity.h>

#include "flam_e/render.h"

using namespace flam_e;

void setUp(void) {}
void tearDown(void) {}

bool framesEqual(const Frame& a, const Frame& b) {
    for (int i = 0; i < kLedCount; ++i) {
        if (a.pixels[i].r != b.pixels[i].r ||
            a.pixels[i].g != b.pixels[i].g ||
            a.pixels[i].b != b.pixels[i].b) {
            return false;
        }
    }
    return true;
}

long brightnessOf(const Frame& f) {
    long total = 0;
    for (int i = 0; i < kLedCount; ++i) {
        total += f.pixels[i].r + f.pixels[i].g + f.pixels[i].b;
    }
    return total;
}

void test_led_index_is_zigzag(void) {
    TEST_ASSERT_EQUAL_INT(0, ledIndex(0, 0));
    TEST_ASSERT_EQUAL_INT(15, ledIndex(15, 0));
    TEST_ASSERT_EQUAL_INT(31, ledIndex(0, 1));
    TEST_ASSERT_EQUAL_INT(16, ledIndex(15, 1));
    TEST_ASSERT_EQUAL_INT(32, ledIndex(0, 2));
}

void test_same_seed_gives_same_frame(void) {
    Frame a = renderFrame(Mood::Content, 5, 42);
    Frame b = renderFrame(Mood::Content, 5, 42);
    TEST_ASSERT_TRUE(framesEqual(a, b));
}

void test_content_bed_is_lit(void) {
    Frame f = renderFrame(Mood::Content, 0, 42);
    for (int y = 14; y < 16; ++y) {
        for (int x = 0; x < 16; ++x) {
            Rgb c = f.pixels[y * 16 + x];
            TEST_ASSERT_TRUE(c.r > 0 || c.g > 0 || c.b > 0);
        }
    }
}

void test_eyes_are_blue_and_off_the_bed(void) {
    Frame f = renderFrame(Mood::Content, 0, 42);

    bool hasBlue = false;
    for (int y = 0; y < 14; ++y) {
        for (int x = 0; x < 16; ++x) {
            Rgb c = f.pixels[y * 16 + x];
            if (c.b > c.r && c.b > 150) {
                hasBlue = true;
            }
        }
    }
    TEST_ASSERT_TRUE(hasBlue);

    for (int y = 14; y < 16; ++y) {
        for (int x = 0; x < 16; ++x) {
            Rgb c = f.pixels[y * 16 + x];
            TEST_ASSERT_FALSE(c.b > c.r && c.b > 150);
        }
    }
}

void test_sleepy_is_dimmer_than_content(void) {
    Frame awake = renderFrame(Mood::Content, 0, 42);
    Frame sleepy = renderFrame(Mood::Sleepy, 0, 42);
    TEST_ASSERT_TRUE(brightnessOf(sleepy) < brightnessOf(awake));
}

void test_blown_out_has_gray_smoke(void) {
    Frame f = renderFrame(Mood::BlownOut, 0, 42);
    bool hasGray = false;
    for (int i = 0; i < kLedCount; ++i) {
        Rgb c = f.pixels[i];
        if (c.r == c.g && c.g == c.b && c.r > 0) {
            hasGray = true;
        }
    }
    TEST_ASSERT_TRUE(hasGray);
}

bool isEyeBlue(const Rgb& c) {
    return c.b > c.r && c.b > 150;
}

// The flame must move: two different ticks give two different frames.
void test_content_frames_change_over_time(void) {
    Frame a = renderFrame(Mood::Content, 0, 42);
    Frame b = renderFrame(Mood::Content, 7, 42);
    TEST_ASSERT_FALSE(framesEqual(a, b));
}

// The hole inside each eye shows fire (lit, not blue), like target.png.
void test_content_eye_holes_show_fire(void) {
    for (uint32_t tick = 0; tick < 30; ++tick) {
        Frame f = renderFrame(Mood::Content, tick, 42);
        const int holes[4][2] = {{5, 9}, {5, 10}, {10, 9}, {10, 10}};
        for (int i = 0; i < 4; ++i) {
            Rgb c = f.pixels[holes[i][1] * 16 + holes[i][0]];
            TEST_ASSERT_TRUE(c.r > 0 || c.g > 0 || c.b > 0);
            TEST_ASSERT_FALSE(isEyeBlue(c));
        }
    }
}

// Every mood shows blue eyes above the bed and never on the bed rows.
void test_every_mood_has_eyes_off_the_bed(void) {
    const Mood moods[8] = {Mood::Content, Mood::Happy, Mood::Curious, Mood::Scared,
                           Mood::Frustrated, Mood::Sleepy, Mood::BlownOut,
                           Mood::Relighting};
    for (int m = 0; m < 8; ++m) {
        for (uint32_t tick = 0; tick < 30; ++tick) {
            Frame f = renderFrame(moods[m], tick, 42);
            bool hasEyes = false;
            for (int y = 0; y < 14; ++y) {
                for (int x = 0; x < 16; ++x) {
                    if (isEyeBlue(f.pixels[y * 16 + x])) hasEyes = true;
                }
            }
            TEST_ASSERT_TRUE(hasEyes);
            for (int y = 14; y < 16; ++y) {
                for (int x = 0; x < 16; ++x) {
                    TEST_ASSERT_FALSE(isEyeBlue(f.pixels[y * 16 + x]));
                }
            }
        }
    }
}

bool isLit(const Rgb& c) {
    return c.r > 0 || c.g > 0 || c.b > 0;
}

// Average number of lit pixels in one row over the first 40 ticks.
float averageRowWidth(Mood mood, int row) {
    float total = 0.0f;
    for (uint32_t tick = 0; tick < 40; ++tick) {
        Frame f = renderFrame(mood, tick, 42);
        for (int x = 0; x < 16; ++x) {
            if (isLit(f.pixels[row * 16 + x])) total += 1.0f;
        }
    }
    return total / 40.0f;
}

// Happy must not look chubbier than Content.
void test_happy_is_not_wider_than_content(void) {
    for (int row = 7; row <= 11; row += 2) {
        TEST_ASSERT_TRUE(averageRowWidth(Mood::Happy, row) <=
                         averageRowWidth(Mood::Content, row) + 0.5f);
    }
}

// Sleepy and BlownOut have a solid, fully lit bed on every tick, so nothing
// looks like it is floating.
void test_sleepy_and_blownout_bed_is_solid(void) {
    const Mood moods[2] = {Mood::Sleepy, Mood::BlownOut};
    for (int m = 0; m < 2; ++m) {
        for (uint32_t tick = 0; tick < 60; ++tick) {
            Frame f = renderFrame(moods[m], tick, 42);
            for (int y = 14; y < 16; ++y) {
                for (int x = 0; x < 16; ++x) {
                    TEST_ASSERT_TRUE(isLit(f.pixels[y * 16 + x]));
                }
            }
        }
    }
}

// Sleepy: no pixel in the mound or bed (rows 11-15) switches on or off
// between ticks, so nothing pops in and out.
void test_sleepy_mound_does_not_pop(void) {
    Frame prev = renderFrame(Mood::Sleepy, 0, 42);
    for (uint32_t tick = 1; tick < 80; ++tick) {
        Frame cur = renderFrame(Mood::Sleepy, tick, 42);
        for (int y = 11; y < 16; ++y) {
            for (int x = 0; x < 16; ++x) {
                TEST_ASSERT_EQUAL(isLit(prev.pixels[y * 16 + x]),
                                  isLit(cur.pixels[y * 16 + x]));
            }
        }
        prev = cur;
    }
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_led_index_is_zigzag);
    RUN_TEST(test_same_seed_gives_same_frame);
    RUN_TEST(test_content_bed_is_lit);
    RUN_TEST(test_eyes_are_blue_and_off_the_bed);
    RUN_TEST(test_sleepy_is_dimmer_than_content);
    RUN_TEST(test_blown_out_has_gray_smoke);
    RUN_TEST(test_content_frames_change_over_time);
    RUN_TEST(test_content_eye_holes_show_fire);
    RUN_TEST(test_every_mood_has_eyes_off_the_bed);
    RUN_TEST(test_happy_is_not_wider_than_content);
    RUN_TEST(test_sleepy_and_blownout_bed_is_solid);
    RUN_TEST(test_sleepy_mound_does_not_pop);
    return UNITY_END();
}
