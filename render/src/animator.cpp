// Flam-E animator: smooth, continuous motion on top of the discrete engine.

#include "flam_e/animator.h"

#include <cmath>

namespace flam_e {

namespace {

// ---- Tuning knobs (all the "feel" lives here) ------------------------------
const float kTicksPerSecond = 14.0f;

// How the breath changes the flame (at full breath = 1.0).
const float kBreathLean = 4.2f;       // tip pushed this many pixels
const float kBreathShrink = 0.30f;    // body gets this much shorter
const float kBreathCool = 0.18f;      // and this much cooler
const float kBreathTongues = 0.9f;    // tongues lick this much more
const float kBreathStream = 0.7f;     // tongue pixels streaming sideways
const float kBreathFlicker = 2.2f;    // flicker runs this much faster
const float kBreathAttack = 14.0f;    // per second: rises fast
const float kBreathRelease = 4.5f;    // per second: falls slower

// The lean is a spring: stiffness and damping. damping/(2*sqrt(stiffness)) is
// about 0.57, so it overshoots a little and wobbles back, like a real flame.
const float kSpringStiffness = 70.0f;
const float kSpringDamping = 9.5f;

// Idle life: how often a blink / glance / flare happens (seconds).
const float kBlinkMin = 2.2f, kBlinkSpan = 4.5f, kBlinkLength = 0.30f;
const float kGlanceMin = 3.5f, kGlanceSpan = 5.0f, kGlanceLength = 0.9f;
const float kFlareMin = 6.0f, kFlareSpan = 8.0f;

const float kExclaimSeconds = 1.8f;

uint32_t hash32(uint32_t x) {
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

float clamp01(float v) {
    return v < 0.0f ? 0.0f : (v > 1.0f ? 1.0f : v);
}

float lerp(float a, float b, float t) {
    return a + (b - a) * t;
}

// Move 'cur' toward 'target'. Exponential approach: the same result for any
// frame time, and it never overshoots. rate is "per second".
float ease(float cur, float target, float rate, float dt) {
    return cur + (target - cur) * (1.0f - std::exp(-rate * dt));
}

// Different speeds for rising and falling.
float easeUpDown(float cur, float target, float up, float down, float dt) {
    return ease(cur, target, target > cur ? up : down, dt);
}

// What each mood wants the flame to look like (resting values).
struct Target {
    float height, width, heat, lean, swayAmp, swayFreq, jitter;
    float tongues, extra, sparks, sleepy, cold, smoke, eyeY;
};

Target targetFor(Mood mood) {
    switch (mood) {
        case Mood::Happy:
            return {1.18f, 0.97f, 1.0f, -0.5f, 0.7f, 0.20f, 0.0f, 1.0f, 1.0f, 1.0f, 0, 0, 0, 8.0f};
        case Mood::Curious:
            return {1.06f, 1.00f, 1.0f, -0.5f, 0.4f, 0.15f, 0.0f, 1.0f, 0.0f, 0.0f, 0, 0, 0, 8.0f};
        case Mood::Scared:
            return {0.75f, 0.85f, 1.0f, -0.5f, 0.0f, 0.15f, 1.5f, 1.0f, 0.0f, 0.0f, 0, 0, 0, 9.0f};
        case Mood::Frustrated:
            return {0.90f, 0.95f, 1.0f, 1.0f, 0.7f, 0.15f, 0.0f, 1.0f, 0.0f, 0.0f, 0, 0, 0, 8.0f};
        case Mood::Relighting:
            return {0.90f, 0.95f, 0.9f, -0.5f, 0.6f, 0.15f, 0.0f, 1.0f, 0.0f, 0.0f, 0, 0, 0, 9.0f};
        // Sleepy and BlownOut: the awake body shrinks away while the coals layer fades in.
        case Mood::Sleepy:
            return {0.55f, 0.90f, 0.6f, -0.5f, 0.25f, 0.15f, 0.0f, 0.3f, 0.0f, 0.0f, 1, 0, 0, 10.0f};
        case Mood::BlownOut:
            return {0.30f, 0.80f, 0.25f, -0.5f, 0.0f, 0.15f, 0.0f, 0.0f, 0.0f, 0.0f, 0, 1, 1, 11.0f};
        default:
            return {1.00f, 1.00f, 1.0f, -0.5f, 0.6f, 0.15f, 0.0f, 1.0f, 0.0f, 1.0f, 0, 0, 0, 8.0f};
    }
}

bool isReactionMood(Mood m) {
    return m == Mood::Happy || m == Mood::Curious || m == Mood::Scared ||
           m == Mood::Frustrated;
}

// A reaction mood shows more or less strongly depending on the event strength:
// strength 0 stays close to Content, strength 1 is the full mood.
Target blended(Mood mood, float amp) {
    const Target base = targetFor(Mood::Content);
    Target t = targetFor(mood);
    if (isReactionMood(mood)) {
        t.height = lerp(base.height, t.height, amp);
        t.width = lerp(base.width, t.width, amp);
        t.heat = lerp(base.heat, t.heat, amp);
        t.lean = lerp(base.lean, t.lean, amp);
        t.swayAmp = lerp(base.swayAmp, t.swayAmp, amp);
        t.jitter = lerp(base.jitter, t.jitter, amp);
        t.tongues = lerp(base.tongues, t.tongues, amp);
        t.extra = lerp(base.extra, t.extra, amp);
        t.sparks = lerp(base.sparks, t.sparks, amp);
    }
    return t;
}

}  // namespace

Animator::Animator(uint32_t seed) : seed_(seed) {}

float Animator::rand01(uint32_t n) const {
    return (float)(hash32(seed_ ^ (n * 0x9e3779b9u)) & 0xFFFFFFu) / (float)0xFFFFFF;
}

void Animator::setBreath(float level) {
    breathIn_ = clamp01(level);
}

void Animator::startBlink(float atSeconds) {
    if (blinkAge_ < 0.0f) {
        blinkAge_ = 0.0f;
    }
    (void)atSeconds;
}

void Animator::onEvent(Event event, float strength) {
    const float s = clamp01(strength);
    switch (event) {
        case Event::GentlePuff:
            pendingAmp_ = 0.30f + 0.70f * s;
            leanVel_ += 16.0f * s;
            if (flare_ < 0.5f * s) flare_ = 0.5f * s;
            break;
        case Event::HardBlow:
            pendingAmp_ = 0.55f + 0.45f * s;
            leanVel_ += 26.0f * (0.5f + 0.5f * s);
            startBlink(clock_);                 // a flinch
            break;
        case Event::BlowOut:
            pendingAmp_ = 1.0f;
            leanVel_ += 30.0f;
            break;
        case Event::Pet:
            pendingAmp_ = 1.0f;
            flare_ = 0.9f;
            break;
        case Event::Notification:
            pendingAmp_ = 1.0f;
            exclaimLeft_ = kExclaimSeconds;
            if (flare_ < 0.5f) flare_ = 0.5f;
            break;
    }
}

void Animator::update(float dtSeconds, Mood mood) {
    float dt = dtSeconds;
    if (dt <= 0.0f) {
        dt = 1.0f / kTicksPerSecond;
    }
    if (dt > 0.10f) {
        dt = 0.10f;                              // ignore long stalls
    }
    clock_ += dt;

    // ---- Breath: fast attack, slower release --------------------------------
    breath_ = easeUpDown(breath_, breathIn_, kBreathAttack, kBreathRelease, dt);
    const float b = breath_;

    // A new mood adopts the strength of the event that caused it. (An event the
    // engine ignored never changes the mood, so it never changes the strength.)
    if (started_ && mood != lastMood_) {
        amp_ = pendingAmp_;
    }

    // ---- What the mood wants, then what the breath and accents add ----------
    Target t = blended(mood, amp_);
    t.height *= 1.0f - kBreathShrink * b;
    t.heat = t.heat * (1.0f - kBreathCool * b) + 0.12f * flare_;
    t.tongues *= (1.0f + kBreathTongues * b) * (1.0f + 0.5f * flare_);
    if (t.sparks < 0.85f * b) t.sparks = 0.85f * b;

    // First call: start exactly at the mood's look (no fade-in at boot).
    if (!started_) {
        started_ = true;
        height_ = t.height; width_ = t.width; heat_ = t.heat; tongues_ = t.tongues;
        swayAmp_ = t.swayAmp; jitter_ = t.jitter; extra_ = t.extra; sparks_ = t.sparks;
        sleepy_ = t.sleepy; cold_ = t.cold; smoke_ = t.smoke; eyeY_ = t.eyeY;
        lean_ = t.lean;
        lastMood_ = mood;
        pendingEye_ = mood;
        pose_.eyeMood = mood;
    }

    // ---- Ease the shape values ---------------------------------------------
    // Coming back from cold coals is slow, so a blown-out flame relights
    // gradually instead of popping back.
    // The rate blends smoothly with how cold it still is (a hard switch here
    // would make the flame pop at the moment the cold layer fades out).
    const float slow = clamp01(cold_ * 3.0f);
    // Falling asleep shrinks and cools slowly; a blow-out or a puff drops fast.
    const float shrink = lerp(8.0f, 1.2f, t.sleepy);
    height_ = easeUpDown(height_, t.height, lerp(7.0f, 1.8f, slow), shrink, dt);
    heat_ = easeUpDown(heat_, t.heat, lerp(7.0f, 2.2f, slow), shrink, dt);
    width_ = ease(width_, t.width, 6.0f, dt);
    tongues_ = ease(tongues_, t.tongues, 6.0f, dt);
    extra_ = ease(extra_, t.extra, 4.0f, dt);
    sparks_ = ease(sparks_, t.sparks, 4.0f, dt);
    swayAmp_ = ease(swayAmp_, t.swayAmp, 3.0f, dt);
    jitter_ = easeUpDown(jitter_, t.jitter, 12.0f, 5.0f, dt);
    sleepy_ = easeUpDown(sleepy_, t.sleepy, 1.4f, 3.5f, dt);   // drifts off slowly, wakes faster
    cold_ = easeUpDown(cold_, t.cold, 5.0f, 1.3f, dt);         // dies fast, relights slowly
    smoke_ = easeUpDown(smoke_, t.smoke, 2.0f, 1.0f, dt);
    eyeY_ = ease(eyeY_, t.eyeY, 6.0f, dt);

    // ---- The lean is a spring (sub-stepped so a slow frame stays stable) ----
    const float leanTarget = t.lean + kBreathLean * b;
    int steps = (int)std::ceil(dt / (1.0f / 60.0f));
    if (steps < 1) steps = 1;
    const float h = dt / (float)steps;
    for (int i = 0; i < steps; ++i) {
        const float accel = kSpringStiffness * (leanTarget - lean_) - kSpringDamping * leanVel_;
        leanVel_ += accel * h;
        lean_ += leanVel_ * h;
    }

    // ---- Time and sway ------------------------------------------------------
    flare_ *= std::exp(-3.2f * dt);
    const float flicker = 1.0f + kBreathFlicker * b + 0.7f * flare_;
    time_ += dt * kTicksPerSecond * flicker;
    swayPhase_ += dt * kTicksPerSecond * targetFor(mood).swayFreq;

    // ---- Idle life: blink, glance, flare (calm awake moods only) -------------
    const bool calm = (mood != Mood::Sleepy && mood != Mood::BlownOut && mood != Mood::Scared);
    if (calm && clock_ >= nextBlink_) {
        startBlink(clock_);
        nextBlink_ = clock_ + kBlinkMin + kBlinkSpan * rand01(++idleCount_);
    }
    if (calm && clock_ >= nextGlance_ && exclaimLeft_ <= 0.0f) {
        glance_ = (rand01(++idleCount_) > 0.5f) ? 1.0f : -1.0f;
        glanceLeft_ = kGlanceLength;
        nextGlance_ = clock_ + kGlanceMin + kGlanceSpan * rand01(++idleCount_);
    }
    if (calm && clock_ >= nextFlare_) {
        if (flare_ < 0.6f) flare_ = 0.6f;
        nextFlare_ = clock_ + kFlareMin + kFlareSpan * rand01(++idleCount_);
    }
    if (glanceLeft_ > 0.0f) {
        glanceLeft_ -= dt;
        if (glanceLeft_ <= 0.0f) glance_ = 0.0f;
    }

    // A mood change blinks, and the eye shape swaps while the eyes are shut.
    if (mood != lastMood_) {
        lastMood_ = mood;
        pendingEye_ = mood;
        startBlink(clock_);
    }
    float blink = 0.0f;
    if (blinkAge_ >= 0.0f) {
        blinkAge_ += dt;
        const float p = blinkAge_ / kBlinkLength;
        if (p >= 0.5f && pose_.eyeMood != pendingEye_) {
            pose_.eyeMood = pendingEye_;
        }
        if (p >= 1.0f) {
            blinkAge_ = -1.0f;
            pose_.eyeMood = pendingEye_;
        } else {
            blink = 1.0f - std::fabs(2.0f * p - 1.0f);
        }
    }

    // ---- Notification mark ---------------------------------------------------
    float exclaim = 0.0f;
    float look = glance_;
    if (exclaimLeft_ > 0.0f) {
        exclaimLeft_ -= dt;
        const float age = kExclaimSeconds - exclaimLeft_;
        exclaim = (age < 0.08f) ? age / 0.08f
                                : 0.78f + 0.22f * std::sin(age * 6.2832f * 3.5f);
        if (exclaimLeft_ < 0.35f) exclaim *= clamp01(exclaimLeft_ / 0.35f);
        look = 1.0f;                             // glance toward the "!"
    }

    // A strong breath squints the eyes.
    float squint = 0.0f;
    if (b > 0.55f) squint = 0.5f * clamp01((b - 0.55f) / 0.35f);

    // ---- Compose the pose ----------------------------------------------------
    const float sway = swayAmp_ * std::sin(swayPhase_);
    const float jitterSign = (((uint32_t)time_ / 2u) % 2u == 0u) ? 1.0f : -1.0f;
    pose_.time = time_;
    pose_.height = height_;
    pose_.width = width_;
    pose_.heat = heat_;
    pose_.lean = lean_;
    pose_.sway = sway;
    pose_.jitter = jitter_;
    pose_.stream = kBreathStream * b;
    pose_.tongues = tongues_;
    pose_.extraTongues = extra_;
    pose_.sparks = sparks_;
    pose_.sleepy = sleepy_;
    pose_.cold = cold_;
    pose_.smoke = smoke_;
    pose_.eyeY = eyeY_;
    pose_.eyeShift = look + (sway + jitterSign * jitter_) * 0.4f;
    pose_.eyeClosed = (blink > squint) ? blink : squint;
    pose_.exclaim = exclaim;
}

Frame Animator::render(uint32_t tick, uint32_t seed) const {
    return renderPose(pose_, tick, seed);
}

}  // namespace flam_e
