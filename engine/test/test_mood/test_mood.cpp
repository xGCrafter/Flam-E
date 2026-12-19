#include <unity.h>

#include "flam_e/engine.h"

using namespace flam_e;

void setUp(void) {}
void tearDown(void) {}

void test_gentle_puff_awake_is_happy_then_idle(void) {
    Reaction r = reactionFor(Event::GentlePuff, Mood::Content);
    TEST_ASSERT_TRUE(r.mood == Mood::Happy);
    TEST_ASSERT_TRUE(r.after == Mood::Content);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 2.6f, r.holdSeconds);
}

void test_gentle_puff_asleep_stirs_then_sleeps(void) {
    Reaction r = reactionFor(Event::GentlePuff, Mood::Sleepy);
    TEST_ASSERT_TRUE(r.mood == Mood::Content);
    TEST_ASSERT_TRUE(r.after == Mood::Sleepy);
}

void test_hard_blow_scared_then_awake(void) {
    Reaction r = reactionFor(Event::HardBlow, Mood::Sleepy);
    TEST_ASSERT_TRUE(r.mood == Mood::Scared);
    TEST_ASSERT_TRUE(r.after == Mood::Content);
}

void test_hard_blow_awake_is_frustrated(void) {
    Reaction r = reactionFor(Event::HardBlow, Mood::Content);
    TEST_ASSERT_TRUE(r.mood == Mood::Frustrated);
    TEST_ASSERT_TRUE(r.after == Mood::Content);
}

void test_blow_out_extinguished_for_four_seconds(void) {
    Reaction r = reactionFor(Event::BlowOut, Mood::Content);
    TEST_ASSERT_TRUE(r.mood == Mood::BlownOut);
    TEST_ASSERT_TRUE(r.after == Mood::Relighting);   // relights before settling to Content
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 4.0f, r.holdSeconds);
}

void test_pet_is_happy(void) {
    Reaction r = reactionFor(Event::Pet, Mood::Content);
    TEST_ASSERT_TRUE(r.mood == Mood::Happy);
    TEST_ASSERT_TRUE(r.after == Mood::Content);
}

void test_notification_is_curious_for_1_3_seconds(void) {
    Reaction r = reactionFor(Event::Notification, Mood::Content);
    TEST_ASSERT_TRUE(r.mood == Mood::Curious);
    TEST_ASSERT_TRUE(r.after == Mood::Content);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 1.3f, r.holdSeconds);
}

void test_blow_out_outranks_gentle_puff(void) {
    TEST_ASSERT_TRUE(priorityFor(Event::BlowOut) > priorityFor(Event::GentlePuff));
    TEST_ASSERT_TRUE(priorityFor(Event::HardBlow) > priorityFor(Event::GentlePuff));
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_gentle_puff_awake_is_happy_then_idle);
    RUN_TEST(test_gentle_puff_asleep_stirs_then_sleeps);
    RUN_TEST(test_hard_blow_scared_then_awake);
    RUN_TEST(test_hard_blow_awake_is_frustrated);
    RUN_TEST(test_blow_out_extinguished_for_four_seconds);
    RUN_TEST(test_pet_is_happy);
    RUN_TEST(test_notification_is_curious_for_1_3_seconds);
    RUN_TEST(test_blow_out_outranks_gentle_puff);
    return UNITY_END();
}
