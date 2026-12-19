// Flam-E replay tool: feeds a scripted event stream to the REAL Engine and
// prints the mood timeline. The Python simulator (/sim) runs this and plots it.
//
// Usage:  replay [--dt 0.01] [--end SECONDS] [events.tsv]     (stdin if no file)
//
// Input: one event per line, separated by tabs or spaces. '#' starts a comment.
//   at_seconds  event  [strength = 0.5]  [hold_seconds = 0]
// event is GentlePuff, HardBlow, BlowOut, Pet or Notification.
// hold_seconds > 0 means the blow is held (breath on) for that long, starting
// at at_seconds; the tool calls setBlowHeld(true) every step meanwhile.
//
// Output (CSV): t,mood. A row at the start, at every mood change, and at the end.
//
// Build:  c++ -std=c++17 -Iengine/include engine/src/engine.cpp engine/tools/replay.cpp -o replay

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <istream>
#include <sstream>
#include <string>
#include <vector>

#include "flam_e/engine.h"

using namespace flam_e;

namespace {

struct Step {
    double at;
    Event event;
    float strength;
    double hold;
};

const char* moodName(Mood m) {
    switch (m) {
        case Mood::Content: return "Content";
        case Mood::Happy: return "Happy";
        case Mood::Curious: return "Curious";
        case Mood::Scared: return "Scared";
        case Mood::Frustrated: return "Frustrated";
        case Mood::Sleepy: return "Sleepy";
        case Mood::BlownOut: return "BlownOut";
        case Mood::Relighting: return "Relighting";
    }
    return "?";
}

bool parseEvent(const std::string& name, Event* out) {
    if (name == "GentlePuff") { *out = Event::GentlePuff; return true; }
    if (name == "HardBlow") { *out = Event::HardBlow; return true; }
    if (name == "BlowOut") { *out = Event::BlowOut; return true; }
    if (name == "Pet") { *out = Event::Pet; return true; }
    if (name == "Notification") { *out = Event::Notification; return true; }
    return false;
}

bool readSteps(std::istream& in, std::vector<Step>* steps) {
    std::string line;
    int lineNumber = 0;
    while (std::getline(in, line)) {
        ++lineNumber;
        const size_t hash = line.find('#');
        if (hash != std::string::npos) line.erase(hash);
        std::istringstream words(line);
        double at;
        std::string name;
        if (!(words >> at)) continue;          // blank line or a header row
        if (!(words >> name)) {
            std::fprintf(stderr, "line %d: missing event name\n", lineNumber);
            return false;
        }
        Step s{at, Event::GentlePuff, 0.5f, 0.0};
        if (!parseEvent(name, &s.event)) {
            std::fprintf(stderr, "line %d: unknown event '%s'\n", lineNumber, name.c_str());
            return false;
        }
        double strength = 0.5;
        if (words >> strength) words >> s.hold;
        s.strength = static_cast<float>(strength);
        steps->push_back(s);
    }
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    double dt = 0.01;
    double end = -1.0;
    const char* path = nullptr;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--dt") == 0 && i + 1 < argc) {
            dt = std::atof(argv[++i]);
        } else if (std::strcmp(argv[i], "--end") == 0 && i + 1 < argc) {
            end = std::atof(argv[++i]);
        } else {
            path = argv[i];
        }
    }
    if (dt <= 0.0) {
        std::fprintf(stderr, "--dt must be positive\n");
        return 2;
    }

    std::vector<Step> steps;
    bool ok = false;
    if (path) {
        std::ifstream file(path);
        if (!file) {
            std::fprintf(stderr, "cannot open %s\n", path);
            return 2;
        }
        ok = readSteps(file, &steps);
    } else {
        ok = readSteps(std::cin, &steps);
    }
    if (!ok) return 2;
    std::stable_sort(steps.begin(), steps.end(),
                     [](const Step& a, const Step& b) { return a.at < b.at; });

    if (end < 0.0) {
        double last = 0.0;
        for (const Step& s : steps) last = std::max(last, s.at + s.hold);
        end = last + 20.0;
    }

    Engine engine;
    std::printf("t,mood\n");
    std::printf("0.000,%s\n", moodName(engine.mood()));
    Mood printed = engine.mood();

    size_t next = 0;
    double heldUntil = 0.0;     // the blow is held until this time (latest hold end so far)
    const long total = static_cast<long>(end / dt + 0.5);
    for (long i = 0; i <= total; ++i) {
        const double t = static_cast<double>(i) * dt;
        while (next < steps.size() && steps[next].at <= t + 1e-9) {
            engine.handleEvent(steps[next].event, steps[next].strength);
            if (steps[next].hold > 0.0) {
                heldUntil = std::max(heldUntil, steps[next].at + steps[next].hold);
            }
            ++next;
        }
        engine.setBlowHeld(t < heldUntil - 1e-9);
        engine.update(static_cast<float>(dt));

        if (engine.mood() != printed) {
            printed = engine.mood();
            std::printf("%.3f,%s\n", t + dt, moodName(printed));
        }
    }
    std::printf("%.3f,%s\n", end, moodName(engine.mood()));
    return 0;
}
