#pragma once

// Flam-E animator: turns the engine's discrete Mood (plus a live breath level)
// into a smooth, continuous Pose for the renderer.
//
// Why it exists: the engine says "you are Happy now", which is an instant
// switch. A flame that only switches looks like a slideshow. The Animator
// keeps a little state (a Pose) and eases it toward what the mood wants, so
// the flame cools, leans, springs back, blinks and breathes instead of cutting.
//
// Portable C++17 like the rest: no clock (dt is passed in), no heap, no global
// random (a seed is passed in), so the same inputs give the same frames.
//
// Two inputs, two layers:
//   1. Continuous: setBreath(level) every frame. The flame reacts live and
//      proportionally (lean, shrink, flicker speed, streaming tongues) for as
//      long as the breath lasts, then springs back with a small wobble.
//   2. Discrete: update(dt, mood) with the engine's mood, and onEvent() for
//      visual accents (kick, flare, the "!" for a notification).
// Python comparison: like a small class holding current values and calling
// "current += (target - current) * rate" every frame, plus one spring.

#include <cstdint>

#include "flam_e/engine.h"
#include "flam_e/render.h"

namespace flam_e {

class Animator {
public:
    explicit Animator(uint32_t seed = 1u);

    // Live breath strength 0..1. Call every frame; use 0 when not blowing.
    // (On the real device this comes from the mic envelope.)
    void setBreath(float level);

    // A visual accent for an event. strength 0..1 scales how big the reaction
    // looks. Call it alongside engine.handleEvent(event). It does NOT change
    // the mood; the engine still decides that.
    void onEvent(Event event, float strength = 0.6f);

    // Advance by dtSeconds, easing toward the look of the engine's mood.
    void update(float dtSeconds, Mood mood);

    const Pose& pose() const { return pose_; }
    Frame render(uint32_t tick, uint32_t seed) const;

private:
    float rand01(uint32_t n) const;
    void startBlink(float atSeconds);

    uint32_t seed_;
    bool started_ = false;
    Mood lastMood_ = Mood::Content;
    Mood pendingEye_ = Mood::Content;
    float clock_ = 0.0f;            // real seconds since start
    float time_ = 0.0f;             // animation time in ticks (speeds up under breath)
    float swayPhase_ = 0.0f;

    float breathIn_ = 0.0f;         // raw input
    float breath_ = 0.0f;           // smoothed (fast attack, slower release)
    float amp_ = 1.0f;              // how strongly the current reaction mood shows
    float pendingAmp_ = 1.0f;       // from the latest event; adopted only if the mood changes

    // Eased values
    float height_ = 1.0f, width_ = 1.0f, heat_ = 1.0f, tongues_ = 1.0f;
    float swayAmp_ = 0.6f, jitter_ = 0.0f, extra_ = 0.0f, sparks_ = 1.0f;
    float sleepy_ = 0.0f, cold_ = 0.0f, smoke_ = 0.0f, eyeY_ = 8.0f;
    float lean_ = -0.5f, leanVel_ = 0.0f;   // the lean is a spring

    // Accents and idle life
    float flare_ = 0.0f;
    float exclaimLeft_ = 0.0f;
    float blinkAge_ = -1.0f;        // seconds into a blink, or -1 for none
    float nextBlink_ = 3.0f;
    float glance_ = 0.0f, glanceLeft_ = 0.0f, nextGlance_ = 5.0f;
    float nextFlare_ = 8.0f;
    uint32_t idleCount_ = 0;

    Pose pose_;
};

}  // namespace flam_e
