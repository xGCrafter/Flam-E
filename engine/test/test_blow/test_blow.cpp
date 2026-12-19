// Tests for blow strength and blow holding (Phase 1: "how hard and how long").
//
// Rules under test:
//   - handleEvent(event, strength): strength 0..1 scales the hold time of the
//     BLOW reactions only (GentlePuff, HardBlow, BlowOut): scale = 0.6 + 0.8 * strength,
//     so 0.5 means exactly 1.0x and the old behaviour is unchanged.
//   - setBlowHeld(true) every tick while someone keeps blowing keeps a blow
//     reaction alive, up to 8 s of holding. A short tap still gets its full
//     (scaled) duration; a long hold ends with a 0.6 s recovery tail.
//   - Pet and Notification ignore strength and holding.

#include <unity.h>

#include "flam_e/engine.h"

using namespace flam_e;

void setUp(void) {}
void tearDown(void) {}

const float kStep = 0.01f;

// Run until the engine leaves mood 'm'. Returns the seconds that took (or 30).
float secondsInMood(Engine& e, Mood m) {
    float t = 0.0f;
    while (e.mood() == m && t < 30.0f) {
        e.update(kStep);
        t += kStep;
    }
    return t;
}

// Same, but the blow is held (breath on) for the first 'heldSeconds'.
float secondsInMoodHolding(Engine& e, Mood m, float heldSeconds) {
    float t = 0.0f;
    while (e.mood() == m && t < 30.0f) {
        e.setBlowHeld(t < heldSeconds);
        e.update(kStep);
        t += kStep;
    }
    return t;
}

// ---- The scale itself -------------------------------------------------------

void test_blow_scale_runs_from_0_6_to_1_4(void) {
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 0.6f, blowScale(0.0f));
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 1.0f, blowScale(0.5f));
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 1.4f, blowScale(1.0f));
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 0.6f, blowScale(-3.0f));   // clamped
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 1.4f, blowScale(7.0f));    // clamped
}

// ---- Strength sweep ---------------------------------------------------------

void test_default_strength_keeps_the_old_2_6_seconds(void) {
    Engine e;
    e.handleEvent(Event::GentlePuff);
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 2.6f, secondsInMood(e, Mood::Happy));
}

void test_gentle_puff_hold_scales_with_strength(void) {
    const float strengths[] = {0.0f, 0.25f, 0.5f, 0.75f, 1.0f};
    const float expected[] = {1.56f, 2.08f, 2.60f, 3.12f, 3.64f};
    for (int i = 0; i < 5; ++i) {
        Engine e;
        e.handleEvent(Event::GentlePuff, strengths[i]);
        TEST_ASSERT_EQUAL(static_cast<int>(Mood::Happy), static_cast<int>(e.mood()));
        TEST_ASSERT_FLOAT_WITHIN(0.03f, expected[i], secondsInMood(e, Mood::Happy));
        TEST_ASSERT_EQUAL(static_cast<int>(Mood::Content), static_cast<int>(e.mood()));
    }
}

void test_hard_blow_hold_scales_with_strength(void) {
    Engine soft, hard;
    soft.handleEvent(Event::HardBlow, 0.0f);
    hard.handleEvent(Event::HardBlow, 1.0f);
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 1.56f, secondsInMood(soft, Mood::Frustrated));
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 3.64f, secondsInMood(hard, Mood::Frustrated));
}

void test_blow_out_hold_scales_from_2_4_to_5_6(void) {
    Engine weak, strong, normal;
    weak.handleEvent(Event::BlowOut, 0.0f);
    strong.handleEvent(Event::BlowOut, 1.0f);
    normal.handleEvent(Event::BlowOut);
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 2.4f, secondsInMood(weak, Mood::BlownOut));
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 5.6f, secondsInMood(strong, Mood::BlownOut));
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 4.0f, secondsInMood(normal, Mood::BlownOut));
}

// ---- Relighting: BlownOut -> Relighting -> Content ---------------------------

void test_blow_out_relights_before_settling_to_content(void) {
    Engine e;
    e.handleEvent(Event::BlowOut, 1.0f);
    secondsInMood(e, Mood::BlownOut);
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Relighting), static_cast<int>(e.mood()));
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 1.5f, secondsInMood(e, Mood::Relighting));
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Content), static_cast<int>(e.mood()));
}

void test_relighting_follows_a_held_blow_out(void) {
    Engine e;
    e.handleEvent(Event::BlowOut, 0.5f);                // base 4.0 s
    secondsInMoodHolding(e, Mood::BlownOut, 6.0f);      // held 6 s, then 0.6 s tail
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Relighting), static_cast<int>(e.mood()));
}

void test_relighting_time_does_not_depend_on_strength(void) {
    Engine weak, strong;
    weak.handleEvent(Event::BlowOut, 0.0f);
    strong.handleEvent(Event::BlowOut, 1.0f);
    secondsInMood(weak, Mood::BlownOut);
    secondsInMood(strong, Mood::BlownOut);
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 1.5f, secondsInMood(weak, Mood::Relighting));
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 1.5f, secondsInMood(strong, Mood::Relighting));
}

Engine relightingEngine() {
    Engine e;
    e.handleEvent(Event::BlowOut, 0.5f);
    secondsInMood(e, Mood::BlownOut);
    return e;                                           // now Relighting
}

void test_gentle_puff_does_not_interrupt_relighting(void) {
    Engine e = relightingEngine();
    e.update(0.5f);
    e.handleEvent(Event::GentlePuff, 1.0f);
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Relighting), static_cast<int>(e.mood()));
    TEST_ASSERT_FLOAT_WITHIN(0.04f, 1.0f, secondsInMood(e, Mood::Relighting));
}

void test_hard_blow_interrupts_relighting(void) {
    Engine e = relightingEngine();
    e.handleEvent(Event::HardBlow, 0.5f);
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Frustrated), static_cast<int>(e.mood()));
}

void test_blow_out_during_relighting_puts_it_out_again(void) {
    Engine e = relightingEngine();
    e.handleEvent(Event::BlowOut, 0.5f);
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::BlownOut), static_cast<int>(e.mood()));
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 4.0f, secondsInMood(e, Mood::BlownOut));
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Relighting), static_cast<int>(e.mood()));
}

void test_pet_and_notification_interrupt_relighting(void) {
    Engine pet = relightingEngine();
    Engine note = relightingEngine();
    pet.handleEvent(Event::Pet);
    note.handleEvent(Event::Notification);
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Happy), static_cast<int>(pet.mood()));
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Curious), static_cast<int>(note.mood()));
}

void test_sleep_countdown_starts_after_relighting(void) {
    Engine e;
    e.handleEvent(Event::BlowOut, 0.5f);
    for (int i = 0; i < 400 + 150 + 1400; ++i) e.update(0.01f);     // 4 + 1.5 + 14 s = 19.5 s
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Content), static_cast<int>(e.mood()));
    for (int i = 0; i < 200; ++i) e.update(0.01f);                  // 21.5 s: past 15 s idle
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Sleepy), static_cast<int>(e.mood()));
}

// ---- Non-blow events ignore strength and holding -----------------------------

void test_pet_and_notification_ignore_strength(void) {
    Engine pet, note;
    pet.handleEvent(Event::Pet, 0.0f);
    note.handleEvent(Event::Notification, 1.0f);
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 3.0f, secondsInMood(pet, Mood::Happy));
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 1.3f, secondsInMood(note, Mood::Curious));
}

void test_non_blow_reactions_ignore_holding(void) {
    Engine note, pet;
    note.handleEvent(Event::Notification);
    pet.handleEvent(Event::Pet);
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 1.3f, secondsInMoodHolding(note, Mood::Curious, 20.0f));
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 3.0f, secondsInMoodHolding(pet, Mood::Happy, 20.0f));
}

// ---- Holding ----------------------------------------------------------------

// A quick tap still plays the full scaled duration.
void test_a_tap_still_gets_its_full_duration(void) {
    Engine e;
    e.handleEvent(Event::GentlePuff, 0.5f);
    TEST_ASSERT_FLOAT_WITHIN(0.04f, 2.6f, secondsInMoodHolding(e, Mood::Happy, 0.3f));
}

// Holding for a bit less than the base time changes nothing: the held time
// counts toward the base.
void test_holding_inside_the_base_time_keeps_the_base(void) {
    Engine e;
    e.handleEvent(Event::GentlePuff, 0.5f);
    TEST_ASSERT_FLOAT_WITHIN(0.04f, 2.6f, secondsInMoodHolding(e, Mood::Happy, 2.0f));
}

// Holding longer than the base keeps the mood alive, then a 0.6 s tail.
void test_long_hold_stays_alive_then_0_6_second_tail(void) {
    Engine e;
    e.handleEvent(Event::GentlePuff, 0.5f);
    float t = 0.0f;
    while (t < 4.0f) {                      // hold for 4 s (base is 2.6 s)
        e.setBlowHeld(true);
        e.update(kStep);
        t += kStep;
        TEST_ASSERT_EQUAL(static_cast<int>(Mood::Happy), static_cast<int>(e.mood()));
    }
    e.setBlowHeld(false);                   // release
    TEST_ASSERT_FLOAT_WITHIN(0.04f, 0.6f, secondsInMood(e, Mood::Happy));
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Content), static_cast<int>(e.mood()));
}

// Held forever: the mood is released after 8 s of holding plus the tail.
void test_hold_is_capped_at_8_seconds(void) {
    Engine e;
    e.handleEvent(Event::GentlePuff, 0.5f);
    float t = 0.0f;
    while (e.mood() == Mood::Happy && t < 30.0f) {
        e.setBlowHeld(true);                // never lets go
        e.update(kStep);
        t += kStep;
        if (t < 7.9f) {
            TEST_ASSERT_EQUAL(static_cast<int>(Mood::Happy), static_cast<int>(e.mood()));
        }
    }
    TEST_ASSERT_FLOAT_WITHIN(0.06f, 8.6f, t);
}

// A strong blow's long hold also works for the blow-out mood.
void test_blow_out_can_be_held_too(void) {
    Engine e;
    e.handleEvent(Event::BlowOut, 0.5f);    // base 4.0 s
    TEST_ASSERT_FLOAT_WITHIN(0.06f, 6.6f, secondsInMoodHolding(e, Mood::BlownOut, 6.0f));
}

// ---- Priority while held ----------------------------------------------------

void test_higher_priority_still_interrupts_a_held_blow(void) {
    Engine e;
    e.handleEvent(Event::GentlePuff);
    e.setBlowHeld(true);
    e.update(0.5f);
    e.handleEvent(Event::HardBlow, 0.5f);
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Frustrated), static_cast<int>(e.mood()));
}

void test_lower_priority_cannot_interrupt_a_held_blow(void) {
    Engine e;
    e.handleEvent(Event::HardBlow);
    e.setBlowHeld(true);
    e.update(0.5f);
    e.handleEvent(Event::GentlePuff, 1.0f);
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Frustrated), static_cast<int>(e.mood()));
}

void test_pet_interrupts_a_held_puff_and_ignores_the_hold(void) {
    Engine e;
    e.handleEvent(Event::GentlePuff);
    e.setBlowHeld(true);
    e.update(0.5f);
    e.handleEvent(Event::Pet);
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Happy), static_cast<int>(e.mood()));
    TEST_ASSERT_FLOAT_WITHIN(0.04f, 3.0f, secondsInMoodHolding(e, Mood::Happy, 20.0f));
}

// ---- Waking up --------------------------------------------------------------

Engine asleepEngine() {
    Engine e;
    for (int i = 0; i < 1600; ++i) e.update(0.01f);     // 16 s idle
    return e;
}

void test_waking_hard_blow_hold_is_scaled(void) {
    Engine e = asleepEngine();
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Sleepy), static_cast<int>(e.mood()));
    e.handleEvent(Event::HardBlow, 1.0f);
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Scared), static_cast<int>(e.mood()));
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 3.64f, secondsInMood(e, Mood::Scared));
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Content), static_cast<int>(e.mood()));
}

void test_stirring_gentle_puff_hold_is_scaled_then_sleeps(void) {
    Engine e = asleepEngine();
    e.handleEvent(Event::GentlePuff, 0.0f);
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Content), static_cast<int>(e.mood()));
    TEST_ASSERT_FLOAT_WITHIN(0.03f, 1.56f, secondsInMood(e, Mood::Content));
    TEST_ASSERT_EQUAL(static_cast<int>(Mood::Sleepy), static_cast<int>(e.mood()));
}

// ---- Rejected events do not disturb the active reaction ----------------------

void test_a_rejected_event_does_not_change_the_timer(void) {
    Engine e;
    e.handleEvent(Event::HardBlow, 0.5f);       // 2.6 s
    e.update(1.0f);
    e.handleEvent(Event::GentlePuff, 1.0f);     // rejected: lower priority
    TEST_ASSERT_FLOAT_WITHIN(0.04f, 1.6f, secondsInMood(e, Mood::Frustrated));
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_blow_scale_runs_from_0_6_to_1_4);
    RUN_TEST(test_default_strength_keeps_the_old_2_6_seconds);
    RUN_TEST(test_gentle_puff_hold_scales_with_strength);
    RUN_TEST(test_hard_blow_hold_scales_with_strength);
    RUN_TEST(test_blow_out_hold_scales_from_2_4_to_5_6);
    RUN_TEST(test_blow_out_relights_before_settling_to_content);
    RUN_TEST(test_relighting_follows_a_held_blow_out);
    RUN_TEST(test_relighting_time_does_not_depend_on_strength);
    RUN_TEST(test_gentle_puff_does_not_interrupt_relighting);
    RUN_TEST(test_hard_blow_interrupts_relighting);
    RUN_TEST(test_blow_out_during_relighting_puts_it_out_again);
    RUN_TEST(test_pet_and_notification_interrupt_relighting);
    RUN_TEST(test_sleep_countdown_starts_after_relighting);
    RUN_TEST(test_pet_and_notification_ignore_strength);
    RUN_TEST(test_non_blow_reactions_ignore_holding);
    RUN_TEST(test_a_tap_still_gets_its_full_duration);
    RUN_TEST(test_holding_inside_the_base_time_keeps_the_base);
    RUN_TEST(test_long_hold_stays_alive_then_0_6_second_tail);
    RUN_TEST(test_hold_is_capped_at_8_seconds);
    RUN_TEST(test_blow_out_can_be_held_too);
    RUN_TEST(test_higher_priority_still_interrupts_a_held_blow);
    RUN_TEST(test_lower_priority_cannot_interrupt_a_held_blow);
    RUN_TEST(test_pet_interrupts_a_held_puff_and_ignores_the_hold);
    RUN_TEST(test_waking_hard_blow_hold_is_scaled);
    RUN_TEST(test_stirring_gentle_puff_hold_is_scaled_then_sleeps);
    RUN_TEST(test_a_rejected_event_does_not_change_the_timer);
    return UNITY_END();
}
