#include <unity.h>

#include "flam_e/engine.h"

using namespace flam_e;

void setUp(void) {}
void tearDown(void) {}

void test_event_when_idle_is_applied(void) {
    Engine engine;
    engine.handleEvent(Event::Pet);
    TEST_ASSERT_TRUE(engine.mood() == Mood::Happy);
}

void test_higher_priority_interrupts(void) {
    Engine engine;
    engine.handleEvent(Event::GentlePuff);  // priority 0
    engine.handleEvent(Event::HardBlow);    // priority 2, should win
    TEST_ASSERT_TRUE(engine.mood() == Mood::Frustrated);
}

void test_lower_priority_does_not_interrupt(void) {
    Engine engine;
    engine.handleEvent(Event::HardBlow);    // priority 2
    engine.handleEvent(Event::GentlePuff);  // priority 0, should be ignored
    TEST_ASSERT_TRUE(engine.mood() == Mood::Frustrated);
}

void test_reaction_settles_after_timer(void) {
    Engine engine;
    engine.handleEvent(Event::Notification);  // Curious for 1.3s
    TEST_ASSERT_TRUE(engine.mood() == Mood::Curious);

    engine.update(1.0f);
    TEST_ASSERT_TRUE(engine.mood() == Mood::Curious);

    engine.update(0.4f);  // 1.4s total, past 1.3s
    TEST_ASSERT_TRUE(engine.mood() == Mood::Content);
}

void test_locked_in_lets_low_priority_override(void) {
    Engine engine;
    engine.handleEvent(Event::HardBlow);  // priority 2
    TEST_ASSERT_TRUE(engine.mood() == Mood::Frustrated);

    engine.setLockedIn(true);
    engine.handleEvent(Event::GentlePuff);  // priority 0, but locked in
    TEST_ASSERT_TRUE(engine.mood() == Mood::Happy);
}

void test_falls_asleep_after_idle(void) {
    Engine engine;
    engine.update(15.0f);
    TEST_ASSERT_TRUE(engine.mood() == Mood::Sleepy);
}

void test_activity_resets_idle_timer(void) {
    Engine engine;
    engine.update(10.0f);              // not asleep yet
    engine.handleEvent(Event::Pet);    // resets the idle timer
    engine.update(4.0f);               // finish the 3s reaction
    engine.update(10.0f);              // only 10s idle since the event
    TEST_ASSERT_TRUE(engine.mood() == Mood::Content);
}

void test_hard_blow_wakes_from_sleep(void) {
    Engine engine;
    engine.update(15.0f);
    TEST_ASSERT_TRUE(engine.mood() == Mood::Sleepy);

    engine.handleEvent(Event::HardBlow);
    TEST_ASSERT_TRUE(engine.mood() == Mood::Scared);

    engine.update(2.7f);
    TEST_ASSERT_TRUE(engine.mood() == Mood::Content);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_event_when_idle_is_applied);
    RUN_TEST(test_higher_priority_interrupts);
    RUN_TEST(test_lower_priority_does_not_interrupt);
    RUN_TEST(test_reaction_settles_after_timer);
    RUN_TEST(test_locked_in_lets_low_priority_override);
    RUN_TEST(test_falls_asleep_after_idle);
    RUN_TEST(test_activity_resets_idle_timer);
    RUN_TEST(test_hard_blow_wakes_from_sleep);
    return UNITY_END();
}
