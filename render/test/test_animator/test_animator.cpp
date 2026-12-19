#include <unity.h>

#include <cmath>

#include "flam_e/animator.h"
#include "flam_e/engine.h"
#include "flam_e/render.h"

using namespace flam_e;

void setUp(void) {}
void tearDown(void) {}

const float kDt = 1.0f / 14.0f;

bool isLit(const Rgb& c) {
    return c.r > 0 || c.g > 0 || c.b > 0;
}

bool isEyeBlue(const Rgb& c) {
    return c.b > c.r && c.b > 150;
}

// How many pixels switch between lit and off from one frame to the next.
// This measures the silhouette changing, not the flame flickering inside it.
int silhouetteFlips(const Frame& a, const Frame& b) {
    int n = 0;
    for (int i = 0; i < kLedCount; ++i) {
        if (isLit(a.pixels[i]) != isLit(b.pixels[i])) ++n;
    }
    return n;
}

// Blow at 'level' for 'seconds' on a fresh Content flame; return the biggest
// tip lean reached (in pixels, away from the resting lean).
float peakLeanFor(float level, float seconds) {
    Animator a(7u);
    a.update(kDt, Mood::Content);
    const float rest = a.pose().lean;
    float peak = 0.0f;
    for (float t = 0.0f; t < seconds; t += kDt) {
        a.setBreath(level);
        a.update(kDt, Mood::Content);
        const float d = std::fabs(a.pose().lean - rest);
        if (d > peak) peak = d;
    }
    return peak;
}

// The core complaint: a harder blow must look different from a gentle one.
void test_stronger_breath_leans_more(void) {
    const float soft = peakLeanFor(0.2f, 1.0f);
    const float medium = peakLeanFor(0.5f, 1.0f);
    const float hard = peakLeanFor(0.9f, 1.0f);
    TEST_ASSERT_TRUE(soft < medium);
    TEST_ASSERT_TRUE(medium < hard);
    TEST_ASSERT_TRUE(hard > 2.0f * soft);
}

// The flame keeps reacting for as long as the blow lasts.
void test_breath_lasts_as_long_as_the_blow(void) {
    Animator a(7u);
    a.update(kDt, Mood::Content);
    for (int i = 0; i < 28; ++i) {          // 2 seconds of steady blowing
        a.setBreath(0.5f);
        a.update(kDt, Mood::Content);
    }
    TEST_ASSERT_TRUE(a.pose().lean > 1.0f);
    TEST_ASSERT_TRUE(a.pose().stream > 0.2f);
}

// After the breath stops the flame springs back to rest, not instantly.
void test_release_springs_back_gradually(void) {
    Animator a(7u);
    a.update(kDt, Mood::Content);
    const float rest = a.pose().lean;
    for (int i = 0; i < 14; ++i) {
        a.setBreath(0.9f);
        a.update(kDt, Mood::Content);
    }
    const float blown = a.pose().lean;
    a.setBreath(0.0f);
    a.update(kDt, Mood::Content);
    // One frame after release it has not snapped all the way back.
    TEST_ASSERT_TRUE(std::fabs(a.pose().lean - rest) > 0.4f * std::fabs(blown - rest));
    for (int i = 0; i < 42; ++i) {          // three seconds later it has settled
        a.update(kDt, Mood::Content);
    }
    TEST_ASSERT_TRUE(std::fabs(a.pose().lean - rest) < 0.4f);
}

// A mood change fades the layers over time instead of cutting.
void test_falling_asleep_is_gradual(void) {
    Animator a(7u);
    a.update(kDt, Mood::Content);
    a.update(kDt, Mood::Sleepy);
    TEST_ASSERT_TRUE(a.pose().sleepy < 0.3f);       // first frame: barely started
    for (int i = 0; i < 70; ++i) {                  // five seconds later: asleep
        a.update(kDt, Mood::Sleepy);
    }
    TEST_ASSERT_TRUE(a.pose().sleepy > 0.95f);
}

// The very first frame starts at the mood's look, with no fade-in at boot.
void test_first_frame_starts_at_the_mood(void) {
    Animator a(7u);
    a.update(kDt, Mood::Sleepy);
    TEST_ASSERT_TRUE(a.pose().sleepy > 0.99f);
}

// Cycling through every mood never cuts the silhouette in one frame.
void test_mood_changes_do_not_cut(void) {
    const Mood order[] = {Mood::Content, Mood::Happy, Mood::Content, Mood::Scared,
                          Mood::Content, Mood::Frustrated, Mood::Content,
                          Mood::BlownOut, Mood::Content, Mood::Sleepy, Mood::Content};
    Animator a(7u);
    a.update(kDt, Mood::Content);
    Frame prev = a.render(0, 42);
    uint32_t tick = 1;
    int worst = 0;
    for (Mood m : order) {
        for (int i = 0; i < 42; ++i, ++tick) {      // 3 seconds in each mood
            a.update(kDt, m);
            Frame cur = a.render(tick, 42);
            const int flips = silhouetteFlips(prev, cur);
            if (flips > worst) worst = flips;
            prev = cur;
        }
    }
    // A hard mood switch flips 60 to 113 pixels at once; smooth stays far below.
    TEST_ASSERT_TRUE(worst < 45);
}

// A notification shows a blue "!" at the top right, then it goes away.
void test_notification_shows_exclamation(void) {
    Animator a(7u);
    a.update(kDt, Mood::Content);
    a.onEvent(Event::Notification, 1.0f);
    bool seen = false;
    for (uint32_t tick = 1; tick < 14; ++tick) {
        a.update(kDt, Mood::Curious);
        const Frame f = a.render(tick, 42);
        const Rgb top = f.pixels[2 * kGridWidth + 14];
        if (isEyeBlue(top) || (top.b > top.r && top.b > 60)) seen = true;
    }
    TEST_ASSERT_TRUE(seen);
    for (uint32_t tick = 14; tick < 60; ++tick) {   // later it is gone
        a.update(kDt, Mood::Content);
    }
    const Frame f = a.render(60, 42);
    TEST_ASSERT_FALSE(isLit(f.pixels[2 * kGridWidth + 14]) &&
                      f.pixels[2 * kGridWidth + 14].b > f.pixels[2 * kGridWidth + 14].r);
}

// A reaction event shows more strongly when it is stronger.
void test_event_strength_scales_the_reaction(void) {
    Animator soft(7u), hard(7u);
    soft.update(kDt, Mood::Content);
    hard.update(kDt, Mood::Content);
    soft.onEvent(Event::GentlePuff, 0.1f);
    hard.onEvent(Event::GentlePuff, 1.0f);
    for (int i = 0; i < 28; ++i) {
        soft.update(kDt, Mood::Happy);
        hard.update(kDt, Mood::Happy);
    }
    TEST_ASSERT_TRUE(hard.pose().height > soft.pose().height + 0.05f);
}

// The same inputs always give the same frames.
void test_same_inputs_give_same_frames(void) {
    Animator a(7u), b(7u);
    for (uint32_t tick = 0; tick < 100; ++tick) {
        const float breath = (tick % 40 < 10) ? 0.7f : 0.0f;
        a.setBreath(breath); b.setBreath(breath);
        a.update(kDt, Mood::Happy);
        b.update(kDt, Mood::Happy);
        const Frame fa = a.render(tick, 42);
        const Frame fb = b.render(tick, 42);
        for (int i = 0; i < kLedCount; ++i) {
            TEST_ASSERT_EQUAL(fa.pixels[i].r, fb.pixels[i].r);
            TEST_ASSERT_EQUAL(fa.pixels[i].g, fb.pixels[i].g);
            TEST_ASSERT_EQUAL(fa.pixels[i].b, fb.pixels[i].b);
        }
    }
}

// Eyes stay above the bed through blinks, breaths and mood changes.
void test_eyes_never_on_the_bed(void) {
    Animator a(7u);
    uint32_t tick = 0;
    const Mood moods[] = {Mood::Content, Mood::Happy, Mood::Scared, Mood::BlownOut,
                          Mood::Sleepy, Mood::Curious};
    for (Mood m : moods) {
        for (int i = 0; i < 60; ++i, ++tick) {
            a.setBreath((i % 30 < 8) ? 0.9f : 0.0f);
            a.update(kDt, m);
            const Frame f = a.render(tick, 42);
            for (int y = 14; y < kGridHeight; ++y) {
                for (int x = 0; x < kGridWidth; ++x) {
                    TEST_ASSERT_FALSE(isEyeBlue(f.pixels[y * kGridWidth + x]));
                }
            }
        }
    }
}

// renderFrame is exactly the resting pose of a mood.
void test_render_frame_matches_rest_pose(void) {
    const Frame a = renderFrame(Mood::Happy, 33, 42);
    const Frame b = renderPose(poseForMood(Mood::Happy, 33), 33, 42);
    for (int i = 0; i < kLedCount; ++i) {
        TEST_ASSERT_EQUAL(a.pixels[i].r, b.pixels[i].r);
        TEST_ASSERT_EQUAL(a.pixels[i].g, b.pixels[i].g);
        TEST_ASSERT_EQUAL(a.pixels[i].b, b.pixels[i].b);
    }
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_stronger_breath_leans_more);
    RUN_TEST(test_breath_lasts_as_long_as_the_blow);
    RUN_TEST(test_release_springs_back_gradually);
    RUN_TEST(test_falling_asleep_is_gradual);
    RUN_TEST(test_first_frame_starts_at_the_mood);
    RUN_TEST(test_mood_changes_do_not_cut);
    RUN_TEST(test_notification_shows_exclamation);
    RUN_TEST(test_event_strength_scales_the_reaction);
    RUN_TEST(test_same_inputs_give_same_frames);
    RUN_TEST(test_eyes_never_on_the_bed);
    RUN_TEST(test_render_frame_matches_rest_pose);
    return UNITY_END();
}
