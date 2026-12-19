// Flam-E PC demo: the real engine + renderer running in your terminal.
//
// Usage:
//   ./run.sh              interactive: press keys to fire events, q to quit
//   ./run.sh --script     built-in timeline of varied blows, real time (for recording)
//   ./run.sh --headless   same timeline, fixed-step, logs transitions (fast)
//   add --plain           draw plain colored cells (if your font lacks block glyphs)
//
// Controls:
//   1-9  blow strength (soft ... hard). Applies to the next g / h / b / space.
//   g gentle puff, h hard blow, b blow out   (hold the key to keep blowing)
//   space  just breathe on it (continuous only, no engine event)
//   p pet, n notification, l toggle locked-in, q quit.
//
// Strength and holding go to BOTH: the engine stretches/holds the reaction time,
// the animator makes it look bigger or smaller.
// Two layers on purpose: the Engine decides the discrete mood (what happened);
// the Animator turns that plus the live breath level into smooth motion, so a
// soft puff and a hard blow look different and nothing cuts abruptly.

#include <chrono>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <sys/select.h>
#include <termios.h>
#include <thread>
#include <unistd.h>

#include "flam_e/animator.h"
#include "flam_e/engine.h"
#include "flam_e/render.h"

using namespace flam_e;

namespace {

constexpr float kFrameSeconds = 1.0f / 14.0f;
constexpr float kScriptEndSeconds = 36.0f;
constexpr uint32_t kSeed = 12345u;

const char* moodName(Mood mood) {
    switch (mood) {
        case Mood::Content:
            return "Content";
        case Mood::Happy:
            return "Happy";
        case Mood::Curious:
            return "Curious";
        case Mood::Scared:
            return "Scared";
        case Mood::Frustrated:
            return "Frustrated";
        case Mood::Sleepy:
            return "Sleepy";
        case Mood::BlownOut:
            return "BlownOut";
        case Mood::Relighting:
            return "Relighting";
    }
    return "?";
}

const char* eventName(Event event) {
    switch (event) {
        case Event::GentlePuff:
            return "GentlePuff";
        case Event::HardBlow:
            return "HardBlow";
        case Event::BlowOut:
            return "BlowOut";
        case Event::Pet:
            return "Pet";
        case Event::Notification:
            return "Notification";
    }
    return "?";
}

termios g_savedTermios;
bool g_rawMode = false;

void restoreTerminal() {
    if (!g_rawMode) {
        return;
    }
    tcsetattr(STDIN_FILENO, TCSANOW, &g_savedTermios);
    g_rawMode = false;
    std::fputs("\x1b[?25h", stdout);
    std::fflush(stdout);
}

void handleSignal(int) {
    restoreTerminal();
    std::_Exit(0);
}

void enableRawMode() {
    if (g_rawMode) {
        return;
    }
    tcgetattr(STDIN_FILENO, &g_savedTermios);
    termios raw = g_savedTermios;
    raw.c_lflag &= ~(ICANON | ECHO);
    raw.c_cc[VMIN] = 0;
    raw.c_cc[VTIME] = 0;
    tcsetattr(STDIN_FILENO, TCSANOW, &raw);
    g_rawMode = true;
    std::fputs("\x1b[?25l", stdout);
    std::fflush(stdout);
}

// Returns a pending key, or 0 if none is available. Non-blocking even when
// stdin is a pipe (no TTY), so tests can feed keys in.
int readKey() {
    fd_set fds;
    FD_ZERO(&fds);
    FD_SET(STDIN_FILENO, &fds);
    timeval timeout{0, 0};
    if (select(STDIN_FILENO + 1, &fds, nullptr, nullptr, &timeout) <= 0) {
        return 0;
    }
    unsigned char c = 0;
    const ssize_t n = read(STDIN_FILENO, &c, 1);
    return (n == 1) ? (int)c : 0;
}

bool g_plain = false;

// One LED = two terminal columns. Lit LEDs are drawn with a 7/8-height block
// so a thin dark line separates the rows, like a real matrix behind a
// diffuser. Unlit LEDs show a faint dot instead of a black hole.
void drawFrame(const Frame& frame, Mood mood, bool locked, const char* lastEvent,
               float strength, float breath) {
    std::string out;
    out.reserve(kGridHeight * kGridWidth * 40 + 512);
    out += "\x1b[H";

    for (int y = 0; y < kGridHeight; ++y) {
        out += "  ";
        for (int x = 0; x < kGridWidth; ++x) {
            const Rgb c = frame.pixels[y * kGridWidth + x];
            const bool lit = (c.r | c.g | c.b) != 0;
            char buf[96];
            if (g_plain) {
                std::snprintf(buf, sizeof(buf), "\x1b[48;2;%u;%u;%um  ",
                              (unsigned)c.r, (unsigned)c.g, (unsigned)c.b);
            } else if (lit) {
                std::snprintf(buf, sizeof(buf), "\x1b[48;2;10;10;12m\x1b[38;2;%u;%u;%um\xe2\x96\x87\xe2\x96\x87",
                              (unsigned)c.r, (unsigned)c.g, (unsigned)c.b);
            } else {
                std::snprintf(buf, sizeof(buf), "\x1b[48;2;10;10;12m\x1b[38;2;44;44;50m\xc2\xb7 ");
            }
            out += buf;
        }
        out += "\x1b[0m\n";
    }

    auto bar = [](float v) {
        std::string b = "[";
        const int filled = (int)(v * 12.0f + 0.5f);
        for (int i = 0; i < 12; ++i) b += (i < filled) ? '#' : '.';
        return b + "]";
    };

    char line[320];
    std::snprintf(line, sizeof(line),
                  "\x1b[0m  Mood: %-11s %s  last: %-22s\x1b[K\n",
                  moodName(mood), locked ? "[LOCKED IN]" : "           ", lastEvent);
    out += line;
    std::snprintf(line, sizeof(line),
                  "\x1b[0m  strength %s %.2f    breath %s\x1b[K\n",
                  bar(strength).c_str(), strength, bar(breath).c_str());
    out += line;
    out += "\x1b[0m  1-9 strength | g puff h hard b blowout (hold = keep blowing) | space breathe\x1b[K\n";
    out += "\x1b[0m  p pet | n notify | l lock | q quit\x1b[K\n";

    std::fwrite(out.data(), 1, out.size(), stdout);
    std::fflush(stdout);
}

struct ScheduledEvent {
    float atSeconds;
    Event event;
    float strength;     // 0..1, how hard
    float blowSeconds;  // how long the breath lasts (0 = no breath, e.g. a notification)
};

// How long a single key press of each blow lasts if you do not keep holding it.
float blowSecondsFor(Event event) {
    switch (event) {
        case Event::GentlePuff: return 0.5f;
        case Event::HardBlow:   return 0.7f;
        case Event::BlowOut:    return 0.4f;
        default:                return 0.0f;
    }
}

}  // namespace

int main(int argc, char** argv) {
    bool scripted = false;
    bool headless = false;

    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--script") == 0) {
            scripted = true;
        } else if (std::strcmp(argv[i], "--headless") == 0) {
            scripted = true;
            headless = true;
        } else if (std::strcmp(argv[i], "--plain") == 0) {
            g_plain = true;
        } else if (std::strcmp(argv[i], "--help") == 0) {
            std::printf("Usage: run.sh [--script | --headless] [--plain]\n");
            return 0;
        }
    }

    Engine engine;
    Animator animator(kSeed);
    uint32_t tick = 0;
    bool locked = false;
    char lastEvent[48] = "-";
    float strength = 0.5f;          // chosen with keys 1-9

    // The live breath: a level that lasts while a blow is going on.
    float breathLeft = 0.0f;
    float breathLevel = 0.0f;
    int lastEventKey = 0;
    float lastEventAt = -10.0f;

    // A timeline of deliberately different blows, so a recording shows that
    // the response depends on how hard and how long you blow.
    const ScheduledEvent timeline[] = {
        {1.0f, Event::GentlePuff, 0.25f, 0.4f},     // soft puff
        {4.5f, Event::GentlePuff, 0.90f, 0.5f},     // strong puff
        {8.5f, Event::GentlePuff, 0.40f, 2.0f},     // long gentle blow
        {13.0f, Event::HardBlow, 1.00f, 0.7f},
        {18.0f, Event::Notification, 1.0f, 0.0f},
        {21.0f, Event::Pet, 1.0f, 0.0f},
        {24.0f, Event::BlowOut, 1.0f, 0.4f},
        {31.0f, Event::GentlePuff, 0.50f, 0.5f},
    };
    const int timelineCount = (int)(sizeof(timeline) / sizeof(timeline[0]));
    int nextScheduled = 0;

    std::signal(SIGINT, handleSignal);
    std::signal(SIGTERM, handleSignal);
    std::atexit(restoreTerminal);

    if (!headless) {
        if (isatty(STDIN_FILENO)) {
            enableRawMode();
        }
        std::fputs("\x1b[2J\x1b[H", stdout);
        std::fflush(stdout);
    }

    auto last = std::chrono::steady_clock::now();
    float elapsed = 0.0f;
    Mood previousMood = engine.mood();
    float peakLean = 0.0f;          // headless log: biggest lean since the last event

    // Fire one event: the engine decides the mood, the animator adds the motion.
    auto fire = [&](Event event, float eventStrength, float blowSeconds) {
        engine.handleEvent(event, eventStrength);
        animator.onEvent(event, eventStrength);
        std::snprintf(lastEvent, sizeof(lastEvent), "%s (%.2f)", eventName(event), eventStrength);
        if (blowSeconds > 0.0f) {
            breathLevel = eventStrength;
            breathLeft = blowSeconds;
        }
    };

    for (;;) {
        float dt = kFrameSeconds;
        if (!headless) {
            const auto now = std::chrono::steady_clock::now();
            dt = std::chrono::duration<float>(now - last).count();
            last = now;
            if (dt <= 0.0f) {
                dt = kFrameSeconds;
            }
            if (dt > 0.10f) {
                dt = 0.10f;  // ignore long stalls (debugger, sleep)
            }
        }
        elapsed += dt;

        bool quit = false;
        if (!headless) {
            for (int key = readKey(); key != 0; key = readKey()) {
                if (key == 'q' || key == 'Q') {
                    quit = true;
                    break;
                }
                if (scripted) {
                    continue;  // --script ignores gameplay keys
                }
                if (key >= '1' && key <= '9') {
                    strength = (float)(key - '0') / 9.0f;
                    continue;
                }
                if (key == ' ') {
                    // Breath only: no engine event, just the continuous layer.
                    breathLevel = strength;
                    breathLeft = 0.25f;
                    continue;
                }
                if (key == 'l' || key == 'L') {
                    locked = !locked;
                    engine.setLockedIn(locked);
                    continue;
                }
                Event event = Event::GentlePuff;
                switch (key) {
                    case 'g': case 'G': event = Event::GentlePuff; break;
                    case 'h': case 'H': event = Event::HardBlow; break;
                    case 'b': case 'B': event = Event::BlowOut; break;
                    case 'p': case 'P': event = Event::Pet; break;
                    case 'n': case 'N': event = Event::Notification; break;
                    default: continue;
                }
                // Holding a key makes the terminal repeat it. A repeat keeps the
                // breath going (a longer blow) instead of firing a new event.
                const bool repeat = (key == lastEventKey) && (elapsed - lastEventAt < 0.30f);
                lastEventKey = key;
                lastEventAt = elapsed;
                if (repeat) {
                    const float more = blowSecondsFor(event);
                    if (more > 0.0f && breathLeft < more) {
                        breathLeft = more;
                    }
                } else {
                    fire(event, strength, blowSecondsFor(event));
                }
            }
        }
        if (quit) {
            break;
        }

        if (scripted) {
            while (nextScheduled < timelineCount &&
                   elapsed >= timeline[nextScheduled].atSeconds) {
                const ScheduledEvent& s = timeline[nextScheduled];
                if (headless) {
                    std::printf("[%6.2fs] peak lean of the previous reaction: %.2f px\n", elapsed, peakLean);
                    peakLean = 0.0f;
                    std::printf("[%6.2fs] event %s strength %.2f, blow %.1fs\n",
                                elapsed, eventName(s.event), s.strength, s.blowSeconds);
                }
                fire(s.event, s.strength, s.blowSeconds);
                ++nextScheduled;
            }
        }

        // The breath level for this frame.
        float breathNow = 0.0f;
        if (breathLeft > 0.0f) {
            breathNow = breathLevel;
            breathLeft -= dt;
        }
        animator.setBreath(breathNow);
        engine.setBlowHeld(breathNow > 0.0f);   // still blowing? keeps a blow mood alive

        engine.update(dt);
        animator.update(dt, engine.mood());

        if (headless) {
            const float lean = animator.pose().lean + 0.5f;
            const float mag = lean < 0.0f ? -lean : lean;
            if (mag > peakLean) {
                peakLean = mag;
            }
            if (engine.mood() != previousMood) {
                std::printf("[%6.2fs] mood -> %s\n", elapsed, moodName(engine.mood()));
                previousMood = engine.mood();
            }
        }

        if (!headless) {
            const Frame frame = animator.render(tick, kSeed);
            drawFrame(frame, engine.mood(), locked, lastEvent, strength, breathNow);
        }
        ++tick;

        if (scripted && elapsed >= kScriptEndSeconds) {
            break;
        }

        if (!headless) {
            std::this_thread::sleep_for(std::chrono::milliseconds(70));
        }
    }

    if (headless) {
        std::printf("[%6.2fs] peak lean of the previous reaction: %.2f px\n", elapsed, peakLean);
        std::printf("[%6.2fs] final mood: %s\n", elapsed, moodName(engine.mood()));
    }

    restoreTerminal();
    return 0;
}
