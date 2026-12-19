#include <unity.h>

// Dummy smoke test only — proves the native Unity build runs on the laptop.
// Real engine tests are written by the owner.

void setUp(void) {}

void tearDown(void) {}

void test_dummy_passes(void) {
    TEST_ASSERT_EQUAL_INT(2, 1 + 1);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_dummy_passes);
    return UNITY_END();
}
