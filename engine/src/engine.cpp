// Flam-E engine — implementation.

#include "flam_e/engine.h"

namespace flam_e {

// After this many seconds with no events, Flam-E drifts off to sleep.
constexpr float kSleepAfterSeconds = 15.0f;

// Blow strength changes the reaction time between these two multipliers.
constexpr float kBlowScaleMin = 0.6f;
constexpr float kBlowScaleMax = 1.4f;

// A held blow keeps its mood alive for at most this long (seconds of holding).
constexpr float kMaxHeldSeconds = 8.0f;

// After a long hold ends, the mood lingers this long before settling.
constexpr float kRecoverySeconds = 0.6f;

// After a blow-out the flame relights for this long before it is Content again.
// Relighting is protected at the lowest priority: a gentle puff cannot interrupt
// it, but anything stronger (including another BlowOut) can.
constexpr float kRelightSeconds = 1.5f;
constexpr int kRelightPriority = 0;

float blowScale(float strength) {
    float s = strength;
    if (s < 0.0f) s = 0.0f;
    if (s > 1.0f) s = 1.0f;
    return kBlowScaleMin + (kBlowScaleMax - kBlowScaleMin) * s;
}

namespace {

// Only the three blows are affected by strength and holding.
bool isBlow(Event event) {
    return event == Event::GentlePuff || event == Event::HardBlow ||
           event == Event::BlowOut;
}

}  // namespace

Reaction reactionFor(Event event, Mood current) {
    const bool asleep = (current == Mood::Sleepy);

    switch (event) {
        case Event::GentlePuff:
            if (asleep) {
                // A light stir, then back to sleep.
                return {Mood::Content, Mood::Sleepy, 2.6f};
            }
            // Playful "blown back" flicker, then idle.
            return {Mood::Happy, Mood::Content, 2.6f};

        case Event::HardBlow:
            if (asleep) {
                // Wakes with a start, then is properly awake.
                return {Mood::Scared, Mood::Content, 2.6f};
            }
            // Blown back really hard and a bit annoyed, then idle.
            return {Mood::Frustrated, Mood::Content, 2.6f};

        case Event::BlowOut:
            // The extinguished look, then it relights (Relighting), then awake.
            return {Mood::BlownOut, Mood::Relighting, 4.0f};

        case Event::Pet:
            // Happy with extra flame tongues, then back to normal.
            return {Mood::Happy, Mood::Content, 3.0f};

        case Event::Notification:
            // A curious little perk-up.
            return {Mood::Curious, Mood::Content, 1.3f};
    }

    // Should never get here, but returns a safe fallback.
    return {Mood::Content, Mood::Content, 0.0f};
}

int priorityFor(Event event) {
    switch (event) {
        case Event::BlowOut:
            return 3;
        case Event::HardBlow:
            return 2;
        case Event::Pet:
            return 1;
        case Event::Notification:
            return 1;
        case Event::GentlePuff:
            return 0;
    }

    return 0;
}

Mood Engine::mood() const {
    return mood_;
}

bool Engine::lockedIn() const {
    return lockedIn_;
}

void Engine::setLockedIn(bool locked) {
    lockedIn_ = locked;
}

void Engine::setBlowHeld(bool held) {
    held_ = held;
}

void Engine::handleEvent(Event event, float strength) {
    idleSeconds_ = 0.0f;  // any event counts as activity

    const int incoming = priorityFor(event);
    const bool busy = (timeLeft_ > 0.0f);

    // Locked in means nothing is protected, so any event can interrupt.
    const bool canOverride = !busy || lockedIn_ || (incoming > activePriority_);

    if (!canOverride) {
        return;
    }

    const Reaction reaction = reactionFor(event, mood_);
    const bool blow = isBlow(event);

    // Only blows stretch with strength; everything else keeps its fixed time.
    const float hold = blow ? reaction.holdSeconds * blowScale(strength)
                            : reaction.holdSeconds;

    mood_ = reaction.mood;
    after_ = reaction.after;
    timeLeft_ = hold;
    activePriority_ = incoming;

    activeIsBlow_ = blow;
    scaledBase_ = hold;
    heldSeconds_ = 0.0f;
}

void Engine::update(float dtSeconds) {
    if (timeLeft_ > 0.0f) {
        const bool holding = activeIsBlow_ && held_ && heldSeconds_ < kMaxHeldSeconds;

        if (holding) {
            // Someone is still blowing: the mood stays alive.
            heldSeconds_ += dtSeconds;
            if (heldSeconds_ < scaledBase_) {
                // Still inside the normal time: the held time counts toward it,
                // so a quick tap still gets its full scaled duration.
                timeLeft_ = scaledBase_ - heldSeconds_;
            } else {
                // Held past the normal time: hover here; after the blow ends
                // (or the cap is hit) a short recovery tail plays.
                timeLeft_ = kRecoverySeconds;
            }
        } else {
            timeLeft_ -= dtSeconds;
        }

        if (timeLeft_ <= 0.0f) {
            activeIsBlow_ = false;
            if (after_ == Mood::Relighting) {
                // A blow-out does not jump straight to Content: it relights first.
                mood_ = Mood::Relighting;
                after_ = Mood::Content;
                timeLeft_ = kRelightSeconds;
                activePriority_ = kRelightPriority;
            } else {
                timeLeft_ = 0.0f;
                mood_ = after_;
                activePriority_ = -1;
            }
        }
        idleSeconds_ = 0.0f;  // an active reaction counts as activity
        return;
    }

    // Idle: count up and fall asleep after a while.
    idleSeconds_ += dtSeconds;
    if (idleSeconds_ >= kSleepAfterSeconds && mood_ != Mood::Sleepy) {
        mood_ = Mood::Sleepy;
    }
}

}  // namespace flam_e
