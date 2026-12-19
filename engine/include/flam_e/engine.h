#pragma once

// Flam-E engine — public interface.
//
// Flam-E is a real-time desk companion: it reacts to breath/touch on the device
// and to PC status sent by a small desktop agent. Portable C++17: no Arduino,
// no clock, no global random. Time and seed are passed in by the caller.

namespace flam_e {

// Things Flam-E reacts to. Two sources: the device itself (breath/touch) and
// the PC (status updates pushed by a desktop agent).
enum class Event {
    // On-device input
    GentlePuff,
    HardBlow,
    BlowOut,
    Pet,          // capacitive touch

    // PC status
    Notification,
};

// Short-lived emotional state that drives the renderer.
enum class Mood {
    Content,
    Happy,
    Curious,
    Scared,
    Frustrated,
    Sleepy,
    BlownOut,
    Relighting,
};

// What Flam-E does after an event: which mood to show, how long to hold it,
// and which mood to settle back into afterwards.
struct Reaction {
    Mood mood;
    Mood after;
    float holdSeconds;
};

// Build the reaction for an event, given the mood Flam-E is in right now.
// Right now "asleep" just means the current mood is Sleepy.
Reaction reactionFor(Event event, Mood current);

// Higher number = more important. Used later to decide whether a new event can
// interrupt the current reaction (for example, a BlowOut beats a GentlePuff).
int priorityFor(Event event);

// How much a blow's strength (0..1) stretches or shrinks its reaction time.
// 0 gives 0.6x, 0.5 gives exactly 1.0x (the original timing), 1 gives 1.4x.
// Strength outside 0..1 is clamped.
float blowScale(float strength);

// Holds the current mood and runs the reaction timer. Feed it events and call
// update(dt) every tick. When locked in, nothing is protected: any event can
// interrupt anything.
class Engine {
public:
    Mood mood() const;
    bool lockedIn() const;
    void setLockedIn(bool locked);

    // Apply an event, respecting priority unless locked in.
    // strength (0..1, default 0.5 = normal) only matters for the blows
    // (GentlePuff, HardBlow, BlowOut): a harder blow holds its reaction longer.
    // Pet and Notification ignore it.
    void handleEvent(Event event, float strength = 0.5f);

    // Tell the engine whether someone is still blowing right now. The input
    // layer calls this every tick. While a blow reaction is playing, holding
    // keeps its mood alive (up to a cap); letting go lets it settle.
    void setBlowHeld(bool held);

    // Advance time; when the current reaction ends, settle into its "after" mood.
    // With no events for a while, Flam-E drifts off to sleep.
    void update(float dtSeconds);

private:
    Mood mood_ = Mood::Content;
    Mood after_ = Mood::Content;
    float timeLeft_ = 0.0f;
    float idleSeconds_ = 0.0f;
    int activePriority_ = -1;
    bool lockedIn_ = false;

    // Blow holding. Only blow reactions use these.
    bool activeIsBlow_ = false;   // is the current reaction a blow?
    bool held_ = false;           // is someone blowing right now?
    float heldSeconds_ = 0.0f;    // how long it has been held in this reaction
    float scaledBase_ = 0.0f;     // this reaction's hold time after strength scaling
};

}  // namespace flam_e
