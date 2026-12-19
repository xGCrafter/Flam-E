// Flam-E portable fire renderer.

#include "flam_e/render.h"

#include <cmath>

namespace flam_e {

namespace {

const Rgb kEyeBlue = {150, 225, 255};

// Small integer hash, so noise is cheap and repeatable from a seed.
uint32_t hash32(uint32_t x) {
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

// White noise in [0, 1]: a different random value for every (tick, x, y).
float noise(uint32_t seed, uint32_t tick, int x, int y) {
    uint32_t h = seed;
    h ^= tick * 0x9e3779b9u;
    h ^= (uint32_t)x * 73856093u;
    h ^= (uint32_t)y * 19349663u;
    return (float)(hash32(h) & 0xFFFFFFu) / (float)0xFFFFFF;
}

// A random value pinned to a whole-number grid point (no tick).
float lattice(uint32_t seed, int xi, int yi) {
    uint32_t h = seed;
    h ^= (uint32_t)xi * 73856093u;
    h ^= (uint32_t)yi * 19349663u;
    return (float)(hash32(h) & 0xFFFFFFu) / (float)0xFFFFFF;
}

float smoothstep01(float t) {
    return t * t * (3.0f - 2.0f * t);
}

// Smooth ("value") noise: blends the four nearest lattice points, so nearby
// positions get similar values. Python comparison: like a tiny Perlin noise.
// Sliding the y input by tick makes blobs of heat that drift upward, which
// is what makes the fire look alive instead of like TV static.
float smoothNoise(uint32_t seed, float x, float y) {
    const float fx = std::floor(x);
    const float fy = std::floor(y);
    const int xi = (int)fx;
    const int yi = (int)fy;
    const float tx = smoothstep01(x - fx);
    const float ty = smoothstep01(y - fy);
    const float a = lattice(seed, xi, yi);
    const float b = lattice(seed, xi + 1, yi);
    const float c = lattice(seed, xi, yi + 1);
    const float d = lattice(seed, xi + 1, yi + 1);
    const float top = a + (b - a) * tx;
    const float bottom = c + (d - c) * tx;
    return top + (bottom - top) * ty;
}

// The 12 flat color bands sampled straight from docs/preview/target.png.
// Level 0 is the darkest red, level 11 is the pale yellow of the fire bed.
// Using a few flat bands (instead of a smooth gradient) gives the chunky
// banded pixel-art look of the target.
const int kBandCount = 12;
const Rgb kBands[kBandCount] = {
    {46, 0, 4},      // 0  2e0004
    {83, 0, 8},      // 1  530008
    {125, 0, 11},    // 2  7d000b
    {168, 14, 16},   // 3  a80e10
    {211, 30, 21},   // 4  d31e15
    {240, 54, 26},   // 5  f0361a
    {255, 83, 32},   // 6  ff5320
    {255, 115, 39},  // 7  ff7327
    {255, 158, 51},  // 8  ff9e33
    {255, 198, 68},  // 9  ffc644
    {255, 218, 112}, // 10 ffda70
    {255, 238, 166}, // 11 ffeea6
};

// Turn a fractional band level into a color. Below about -0.5 the pixel is
// off (black). maxLevel caps how hot the color can get (sleepy stays deep
// red/orange, so it passes a lower cap).
Rgb bandColor(float level, int maxLevel = kBandCount - 1) {
    int i = (int)std::floor(level + 0.5f);
    if (i < 0) {
        return Rgb{};
    }
    if (i > maxLevel) {
        i = maxLevel;
    }
    return kBands[i];
}

void setPixel(Frame& frame, int x, int y, Rgb color) {
    if (x < 0 || x >= kGridWidth || y < 0 || y >= kGridHeight) {
        return;
    }
    frame.pixels[y * kGridWidth + x] = color;
}

const char* kContentEye[4] = {".X.", "X.X", "X.X", ".X."};
const char* kHappyEye[4] = {".X.", "X.X", "...", "..."};
const char* kCuriousEye[4] = {".X.", "XXX", "X.X", "..."};
const char* kScaredEye[4] = {"XXX", "X.X", "X.X", "XXX"};
const char* kFrustratedEye[4] = {"X.X", "XXX", "X.X", ".X."};
const char* kSleepyEye[4] = {"...", "...", "XXX", "..."};
const char* kBlownEye[4] = {"X.X", ".X.", "X.X", "..."};
const char* kRelightEye[4] = {".X.", "X.X", "X.X", ".X."};

const char* const* eyePatternFor(Mood mood) {
    switch (mood) {
        case Mood::Happy:
            return kHappyEye;
        case Mood::Curious:
            return kCuriousEye;
        case Mood::Scared:
            return kScaredEye;
        case Mood::Frustrated:
            return kFrustratedEye;
        case Mood::Sleepy:
            return kSleepyEye;
        case Mood::BlownOut:
            return kBlownEye;
        case Mood::Relighting:
            return kRelightEye;
        default:
            return kContentEye;
    }
}

// Draw the two eyes from a pose. Blinking and squinting are done by drawing
// less of the pattern: squint hides the top row, closed shows a flat line.
void drawEyes(Frame& frame, const Pose& pose) {
    const int eyeY = (int)std::floor(pose.eyeY + 0.5f);
    const int shift = (int)std::floor(pose.eyeShift + 0.5f);
    const char* const* pattern = eyePatternFor(pose.eyeMood);
    if (pose.eyeClosed >= 0.66f) {
        pattern = kSleepyEye;                       // a flat closed line
    }
    const int skipTop = (pose.eyeClosed >= 0.33f && pose.eyeClosed < 0.66f) ? 1 : 0;
    for (int ry = skipTop; ry < 4; ++ry) {
        for (int rx = 0; rx < 3; ++rx) {
            if (pattern[ry][rx] == 'X') {
                setPixel(frame, 4 + shift + rx, eyeY + ry, kEyeBlue);
                setPixel(frame, 9 + shift + rx, eyeY + ry, kEyeBlue);
            }
        }
    }
}

// A small "!" in the eye blue, top right, for notifications.
void drawExclaim(Frame& frame, float strength) {
    if (strength < 0.05f) {
        return;
    }
    const float k = strength > 1.0f ? 1.0f : strength;
    const Rgb c = {(uint8_t)(kEyeBlue.r * k), (uint8_t)(kEyeBlue.g * k),
                   (uint8_t)(kEyeBlue.b * k)};
    const int x = 14;
    setPixel(frame, x, 1, c);
    setPixel(frame, x, 2, c);
    setPixel(frame, x, 3, c);
    setPixel(frame, x, 5, c);
}

// ---------------------------------------------------------------------------
// Layers. Each layer fills an array of band LEVELS (not colors); -1 means
// "off". The three layers are blended by weight and only then turned into
// colors, so the picture can fade between layers pixel by pixel.
// ---------------------------------------------------------------------------

const float kOff = -1.0f;

struct Levels {
    float v[kLedCount];
};

void clearLevels(Levels& lv) {
    for (int i = 0; i < kLedCount; ++i) {
        lv.v[i] = kOff;
    }
}

bool inGrid(int x, int y) {
    return x >= 0 && x < kGridWidth && y >= 0 && y < kGridHeight;
}

void putLevel(Levels& lv, int x, int y, float level) {
    if (inGrid(x, y)) {
        lv.v[y * kGridWidth + x] = level;
    }
}

// Only paint if nothing lit is there yet (sparks, embers, tongues).
void putLevelIfOff(Levels& lv, int x, int y, float level) {
    if (inGrid(x, y) && lv.v[y * kGridWidth + x] < -0.5f) {
        lv.v[y * kGridWidth + x] = level;
    }
}

float capLevel(float level, float cap) {
    return level > cap ? cap : level;
}

// A tongue of flame licking up from the top of the body. 'offset' is in
// columns from the tip column. Each tongue has its own height and flicker
// speed so they never move in sync.
struct Tongue {
    int offset;
    float baseHeight;
    float amplitude;
    float speed;
    float phase;
    bool happyOnly;   // extra tongues that only show while Happy
};

const Tongue kTongues[] = {
    {0, 2.2f, 1.0f, 0.31f, 0.0f, false},    // the tip / spike from target.png
    {-2, 1.6f, 1.2f, 0.43f, 1.7f, false},
    {2, 1.6f, 1.2f, 0.37f, 3.1f, false},
    {-4, 1.0f, 1.0f, 0.51f, 2.3f, false},   // shoulder licks
    {4, 1.0f, 1.0f, 0.47f, 0.9f, false},
    {-3, 1.4f, 1.0f, 0.41f, 4.0f, true},    // extra tongues for Happy
    {3, 1.4f, 1.0f, 0.39f, 5.2f, true},
};
const int kTongueCount = (int)(sizeof(kTongues) / sizeof(kTongues[0]));

void layerAwake(const Pose& P, uint32_t tick, uint32_t seed, Levels& lv) {
    const int baseRow = 13;
    const float jitterSign = (((uint32_t)P.time / 2u) % 2u == 0u) ? 1.0f : -1.0f;
    const float sway = P.sway + jitterSign * P.jitter;
    const float bend = P.lean + sway * 1.2f;        // how far the tip is off center

    // Breathing: the body height pulses gently (about 4 s per breath).
    const float breath = 0.5f * std::sin(P.time * 0.09f);
    const float bodyHeight = 7.0f * P.height + breath;
    // The taper is measured against a body that is at most 7 rows tall, so a
    // taller mood (Happy) gets a longer, narrower tip instead of a fatter body.
    const float taperHeight = 7.0f * (P.height > 1.0f ? 1.0f : P.height) + breath;
    const float maxHalf = 7.0f * P.width;

    // Fire bed: the bottom two rows are solid pale-yellow fire, full width.
    float cool = (1.0f - P.heat) * 10.0f;
    if (cool < 0.0f) cool = 0.0f;
    if (cool > 1.0f) cool = 1.0f;
    for (int y = 14; y < kGridHeight; ++y) {
        for (int x = 0; x < kGridWidth; ++x) {
            float level = (y == 15) ? 11.0f : 10.0f;
            level -= cool;
            if (noise(seed, tick, x, y) < 0.10f) {
                level -= 1.0f;       // a little shimmer
            }
            putLevel(lv, x, y, level);
        }
    }

    // For each column, the first (highest) body row. Tongues start from it.
    int topLit[kGridWidth];
    for (int x = 0; x < kGridWidth; ++x) {
        topLit[x] = kGridHeight;
    }

    // Body: a wide squat pyramid like target.png (about 14 wide at the base,
    // 5 wide at the top row), hottest and yellowest at the bottom.
    for (int y = 0; y <= baseRow; ++y) {
        const int up = baseRow - y;
        const float t = (float)up / bodyHeight;
        if (t > 1.0f) {
            continue;
        }

        float half = maxHalf * (1.0f - 0.643f * std::pow((float)up / taperHeight, 1.25f));
        if (half < 0.8f) {
            half = 0.8f;                                      // never thinner than a tip
        }
        const float center = 8.0f + bend * t * t;

        for (int x = 0; x < kGridWidth; ++x) {
            const float dx = std::fabs((x + 0.5f) - center);
            if (dx > half) {
                continue;
            }

            const float edge = dx / (half + 0.001f);
            float level = 10.0f - 4.4f * t;                   // cooler going up
            level -= 5.0f * std::pow(edge, 2.8f);             // cooler at the edges
            // Heat blobs that drift upward over time, plus a touch of sparkle.
            level += (smoothNoise(seed, x * 0.55f, y * 0.5f + P.time * 0.22f) - 0.5f) * 3.0f;
            level += (noise(seed, tick, x, y) - 0.5f) * 0.8f;
            level *= P.heat;

            if (level < -0.5f) {
                continue;                                     // ragged dark edge
            }
            putLevel(lv, x, y, level);
            if (y < topLit[x]) {
                topLit[x] = y;
            }
        }
    }

    // Flame tongues on top of the body (and on the shoulders).
    const int tipCol = (int)std::floor(8.0f + bend);
    for (int i = 0; i < kTongueCount; ++i) {
        const Tongue& tg = kTongues[i];
        if (tg.happyOnly && P.extraTongues <= 0.01f) {
            continue;
        }
        const int x = tipCol + tg.offset;
        if (x < 0 || x >= kGridWidth || topLit[x] >= kGridHeight) {
            continue;
        }
        float h = tg.baseHeight * P.tongues + tg.amplitude * std::sin(P.time * tg.speed + tg.phase);
        h += (noise(seed, tick / 2u, x, 99) - 0.5f) * 0.6f;
        if (tg.happyOnly) {
            h *= P.extraTongues;
        }
        const int pixels = (int)std::floor(h + 0.5f);
        for (int k = 0; k < pixels; ++k) {
            // Warm at the root, fading to near-black at the tip. Under a
            // breath the tongue streams sideways.
            const int sx = x + (int)std::floor(P.stream * (float)k + 0.5f);
            putLevelIfOff(lv, sx, topLit[x] - 1 - k, 4.6f - 1.7f * (float)k);
        }
    }

    // Sparks: occasional warm pixels floating up.
    if (P.sparks > 0.01f) {
        const float skipBelow = (P.sparks >= 1.0f) ? 0.45f : 1.0f - 0.55f * P.sparks;
        for (int i = 0; i < 3; ++i) {
            const uint32_t t2 = tick + (uint32_t)i * 4u;
            const uint32_t cycle = t2 / 10u;
            const int age = (int)(t2 % 10u);
            if (noise(seed, cycle, i, 55) < skipBelow) {
                continue;            // not every cycle has a spark
            }
            int sx = 5 + (int)(noise(seed, cycle, i, 77) * 6.0f);
            if (age > 5) {
                sx += (noise(seed, cycle, i, 88) > 0.5f) ? 1 : -1;   // drift
            }
            const int sy = (int)std::floor((float)baseRow - bodyHeight) - 1 - age / 2;
            putLevelIfOff(lv, sx, sy, 8.0f - 0.7f * (float)age);
        }
    }
}

void layerSleepy(const Pose& P, uint32_t tick, uint32_t seed, Levels& lv) {
    const float kCap = 7.0f;            // deep red / orange only, no yellow
    const uint32_t seedB = seed ^ 0x5bd1e995u;

    // How hot a coal is, 0..7. Everything here changes smoothly with time, so
    // no pixel ever pops on or off: darker and brighter coals just fade slowly.
    auto coal = [&](int x, int y, float base, float edge) {
        float level = base
                    + 1.0f * std::sin(P.time * 0.05f + x * 0.6f)
                    + (smoothNoise(seed, x * 0.6f, y * 0.7f + P.time * 0.04f) - 0.5f) * 2.0f
                    - 1.5f * edge;
        const float spot = smoothNoise(seedB, x * 0.9f, y * 0.9f + P.time * 0.015f);
        if (spot > 0.78f) {
            level += 2.0f;              // a brighter coal
        } else if (spot < 0.22f) {
            level -= 1.5f;              // a darker gap (still lit, never off)
        }
        if (level < 0.0f) level = 0.0f;
        return capLevel(level, kCap);
    };

    // The dying campfire: bottom rows are banked, glowing coals. Every pixel lit.
    for (int y = 14; y < kGridHeight; ++y) {
        for (int x = 0; x < kGridWidth; ++x) {
            const float edge = std::fabs((x + 0.5f) - 8.0f) / 8.0f;
            putLevel(lv, x, y, coal(x, y, 4.8f, edge));
        }
    }

    // A low three-row mound of coals, narrower going up. Solid, no holes.
    for (int y = 11; y <= 13; ++y) {
        const float half = (y == 13) ? 7.0f : (y == 12) ? 5.5f : 4.0f;
        for (int x = 0; x < kGridWidth; ++x) {
            const float dx = std::fabs((x + 0.5f) - 8.0f);
            if (dx > half) {
                continue;
            }
            const float base = 5.6f - 0.7f * (float)(13 - y);
            putLevel(lv, x, y, coal(x, y, base, dx / half));
        }
    }

    // An occasional tiny flame lick above the mound, between the eyes.
    if (noise(seed, tick / 4u, 7, 9) > 0.70f) {
        putLevel(lv, 7, 10, capLevel(5.5f, kCap));
        if (noise(seed, tick / 4u, 8, 8) > 0.50f) {
            putLevel(lv, 8, 9, capLevel(4.5f, kCap));
        }
    }

    // A few slow embers drifting up and fading.
    for (int i = 0; i < 3; ++i) {
        const uint32_t t2 = tick / 4u + (uint32_t)i * 2u;
        const int age = (int)(t2 % 6u);
        const uint32_t cycle = t2 / 6u;
        const int ex = 5 + (int)(noise(seed, cycle, i, 1) * 6.0f);
        putLevelIfOff(lv, ex, 9 - age, capLevel(5.0f - 0.5f * (float)age, kCap));
    }
}

void layerCold(const Pose& P, uint32_t seed, Levels& lv) {
    const uint32_t seedB = seed ^ 0x5bd1e995u;

    // Cold dark coals, 0..3 (very dark reds). Always lit and very slow to
    // change, so the pile reads as solid ground, not floating specks.
    auto cold = [&](int x, int y, float edge) {
        float level = 0.3f + smoothNoise(seed, x * 0.6f, y * 0.8f + P.time * 0.01f) * 2.7f
                    - 0.8f * edge;
        if (smoothNoise(seedB, x * 0.8f, y * 0.8f + P.time * 0.01f) > 0.84f) {
            level = 4.5f;               // the rare brighter coal
        }
        if (level < 0.0f) level = 0.0f;
        return level;
    };

    // Continuous bed of dead coals across the bottom two rows.
    for (int y = 14; y < kGridHeight; ++y) {
        for (int x = 0; x < kGridWidth; ++x) {
            const float edge = std::fabs((x + 0.5f) - 8.0f) / 8.0f;
            putLevel(lv, x, y, cold(x, y, edge));
        }
    }

    // A mound sitting right on the bed: its bottom row is nearly as wide as
    // the bed, narrowing upward, and smaller than the sleepy one.
    for (int y = 11; y <= 13; ++y) {
        const float half = (y == 13) ? 6.0f : (y == 12) ? 4.5f : 3.5f;
        for (int x = 0; x < kGridWidth; ++x) {
            const float dx = std::fabs((x + 0.5f) - 8.0f);
            if (dx > half) {
                continue;
            }
            putLevel(lv, x, y, cold(x, y, dx / half));
        }
    }
}

// Gray smoke drifting up, drawn over the blended flame.
void drawSmoke(Frame& frame, float strength, uint32_t tick, uint32_t seed) {
    if (strength < 0.05f) {
        return;
    }
    for (int i = 0; i < 4; ++i) {
        const uint32_t phase = tick / 2u + (uint32_t)i * 3u;
        const int sx = 5 + (int)(noise(seed, phase, i, 7) * 6.0f);
        const int sy = 10 - (int)(phase % 7u);
        const uint8_t g = (uint8_t)(60.0f + noise(seed, tick + (uint32_t)i, i, 9) * 80.0f);
        const uint8_t gs = (uint8_t)((float)g * (strength > 1.0f ? 1.0f : strength));
        setPixel(frame, sx, sy, Rgb{gs, gs, gs});
    }
}

}  // namespace

int ledIndex(int x, int y) {
    if (y % 2 == 0) {
        return y * kGridWidth + x;
    }
    return y * kGridWidth + (kGridWidth - 1 - x);
}

Pose poseForMood(Mood mood, uint32_t tick) {
    Pose p;
    p.time = (float)tick;
    p.eyeMood = mood;
    p.eyeY = 8.0f;
    p.lean = -0.5f;
    float swayAmp = 0.6f;
    float swayFreq = 0.15f;

    switch (mood) {
        case Mood::Happy:
            p.height = 1.18f; p.width = 0.97f; p.extraTongues = 1.0f;
            swayAmp = 0.7f; swayFreq = 0.20f;
            break;
        case Mood::Curious:
            p.height = 1.06f; p.sparks = 0.0f;
            swayAmp = 0.4f;
            break;
        case Mood::Scared:
            p.height = 0.75f; p.width = 0.85f; p.sparks = 0.0f;
            p.jitter = 1.5f; swayAmp = 0.0f; p.eyeY = 9.0f;
            break;
        case Mood::Frustrated:
            p.height = 0.90f; p.width = 0.95f; p.sparks = 0.0f;
            p.lean = 1.0f; swayAmp = 0.7f;
            break;
        case Mood::Relighting:
            p.height = 0.90f; p.width = 0.95f; p.heat = 0.90f; p.sparks = 0.0f;
            p.eyeY = 9.0f;
            break;
        case Mood::Sleepy:
            p.sleepy = 1.0f; p.sparks = 0.0f; p.eyeY = 10.0f;
            break;
        case Mood::BlownOut:
            p.cold = 1.0f; p.smoke = 1.0f; p.sparks = 0.0f; p.eyeY = 11.0f;
            break;
        default:
            break;
    }

    p.sway = swayAmp * std::sin(p.time * swayFreq);
    p.eyeShift = (p.sway + (((tick / 2u) % 2u == 0u) ? 1.0f : -1.0f) * p.jitter) * 0.4f;
    return p;
}

Frame renderPose(const Pose& pose, uint32_t tick, uint32_t seed) {
    // Layer weights: awake is whatever is left after sleepy and cold.
    float wS = pose.sleepy < 0.0f ? 0.0f : pose.sleepy;
    float wC = pose.cold < 0.0f ? 0.0f : pose.cold;
    if (wS + wC > 1.0f) {
        const float sum = wS + wC;
        wS /= sum;
        wC /= sum;
    }
    const float wA = 1.0f - wS - wC;

    Levels awake, sleepy, cold;
    if (wA > 0.0f) { clearLevels(awake); layerAwake(pose, tick, seed, awake); }
    if (wS > 0.0f) { clearLevels(sleepy); layerSleepy(pose, tick, seed, sleepy); }
    if (wC > 0.0f) { clearLevels(cold); layerCold(pose, seed, cold); }

    Frame frame{};
    for (int i = 0; i < kLedCount; ++i) {
        float level = 0.0f;
        if (wA > 0.0f) level += wA * awake.v[i];
        if (wS > 0.0f) level += wS * sleepy.v[i];
        if (wC > 0.0f) level += wC * cold.v[i];
        frame.pixels[i] = bandColor(level);     // below -0.5 this is off
    }

    drawSmoke(frame, pose.smoke, tick, seed);
    drawEyes(frame, pose);
    drawExclaim(frame, pose.exclaim);
    return frame;
}

Frame renderFrame(Mood mood, uint32_t tick, uint32_t seed) {
    return renderPose(poseForMood(mood, tick), tick, seed);
}

}  // namespace flam_e
