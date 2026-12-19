// Small preview tool: prints a rendered frame as ANSI truecolor blocks so you
// can see each mood in the terminal. Build/run with tools/preview.sh.

#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "flam_e/render.h"

using namespace flam_e;

Mood moodFromName(const char* name) {
    if (std::strcmp(name, "happy") == 0) return Mood::Happy;
    if (std::strcmp(name, "curious") == 0) return Mood::Curious;
    if (std::strcmp(name, "scared") == 0) return Mood::Scared;
    if (std::strcmp(name, "frustrated") == 0) return Mood::Frustrated;
    if (std::strcmp(name, "sleepy") == 0) return Mood::Sleepy;
    if (std::strcmp(name, "blownout") == 0) return Mood::BlownOut;
    if (std::strcmp(name, "relighting") == 0) return Mood::Relighting;
    return Mood::Content;
}

int main(int argc, char** argv) {
    Mood mood = Mood::Content;
    uint32_t tick = 0;

    if (argc > 1) {
        mood = moodFromName(argv[1]);
    }
    if (argc > 2) {
        tick = (uint32_t)std::atoi(argv[2]);
    }

    Frame frame = renderFrame(mood, tick, 12345u);

    // Optional 3rd arg: save a PPM image instead of printing to the terminal.
    if (argc > 3) {
        FILE* out = std::fopen(argv[3], "wb");
        if (out == nullptr) {
            std::printf("could not open %s\n", argv[3]);
            return 1;
        }
        std::fprintf(out, "P6\n%d %d\n255\n", kGridWidth, kGridHeight);
        for (int i = 0; i < kLedCount; ++i) {
            Rgb c = frame.pixels[i];
            std::fputc(c.r, out);
            std::fputc(c.g, out);
            std::fputc(c.b, out);
        }
        std::fclose(out);
        std::printf("wrote %s\n", argv[3]);
        return 0;
    }

    for (int y = 0; y < kGridHeight; ++y) {
        std::printf(" ");
        for (int x = 0; x < kGridWidth; ++x) {
            Rgb c = frame.pixels[y * kGridWidth + x];
            std::printf("\x1b[48;2;%d;%d;%dm  ", c.r, c.g, c.b);
        }
        std::printf("\x1b[0m\n");
    }

    return 0;
}
