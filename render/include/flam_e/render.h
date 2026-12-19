#pragma once

#include <cstdint>

#include "flam_e/engine.h"

namespace flam_e {

constexpr int kGridWidth = 16;
constexpr int kGridHeight = 16;
constexpr int kLedCount = kGridWidth * kGridHeight;

struct Rgb {
    uint8_t r = 0;
    uint8_t g = 0;
    uint8_t b = 0;
};

// A 16x16 logical frame, stored row by row: index = y * 16 + x.
struct Frame {
    Rgb pixels[kLedCount];
};

// Physical LED order on a zigzag (serpentine) matrix. Even rows run left to
// right, odd rows run right to left. The driver uses this later.
int ledIndex(int x, int y);

// A Pose is the flame described by continuous numbers instead of a Mood
// label. The renderer draws any pose, so the flame can sit "between" moods
// (half cooled toward Sleepy, leaning in a breath, mid-blink...).
// The Animator (animator.h) moves a Pose smoothly over time.
// Python comparison: a Mood is an enum; a Pose is a dataclass of floats.
struct Pose {
    float time = 0.0f;          // animation time in ticks (14 per second)

    // Awake body
    float height = 1.0f;        // body height factor (1 = 7 rows)
    float width = 1.0f;         // body width factor
    float heat = 1.0f;          // overall heat factor
    float lean = -0.5f;         // resting tip lean in pixels (+ = right)
    float sway = 0.0f;          // smooth sway in pixels
    float jitter = 0.0f;        // shiver amplitude in pixels (flips every 2 ticks)
    float stream = 0.0f;        // tongues streaming sideways (pixels per tongue pixel)
    float tongues = 1.0f;       // tongue height scale
    float extraTongues = 0.0f;  // 0..1, the extra Happy tongues
    float sparks = 1.0f;        // 0..1 spark rate

    // Layer weights. Awake weight is 1 - sleepy - cold.
    float sleepy = 0.0f;        // 0..1 dying-campfire layer
    float cold = 0.0f;          // 0..1 blown-out cold-coals layer
    float smoke = 0.0f;         // 0..1 gray smoke strength

    // Eyes
    Mood eyeMood = Mood::Content;   // which eye shape
    float eyeY = 8.0f;              // top row of the eyes
    float eyeShift = 0.0f;          // sideways shift in pixels (glance, shake)
    float eyeClosed = 0.0f;         // 0 open, ~0.5 squint, 1 closed (blink)

    // Notification mark
    float exclaim = 0.0f;       // 0..1 brightness of the small "!"
};

// The resting pose of a mood at a given tick (no easing).
Pose poseForMood(Mood mood, uint32_t tick);

// Render any pose. The same pose + tick + seed gives the same frame.
Frame renderPose(const Pose& pose, uint32_t tick, uint32_t seed);

// Render one frame for the given mood. The same tick + seed gives the same
// frame, so tests and the real board behave identically. This is just
// renderPose(poseForMood(...)); use the Animator for smooth transitions.
Frame renderFrame(Mood mood, uint32_t tick, uint32_t seed);

}  // namespace flam_e
