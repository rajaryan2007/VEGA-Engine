#pragma once

#include <utility>

namespace UHE
{
// All scripts in a tick see the same sample. Consuming it in a getter instead
// would make camera and weapon behaviour depend on script order.
struct MouseMotion
{
    struct Sample
    {
        float X = 0;
        float Y = 0;
        float Wheel = 0;
    };

    void BeginFrame(Sample motion, bool focused, bool locked)
    {
        if (!focused || locked != Locked)
            Pending = {};
        Locked = locked;
        Frame = focused ? motion : Sample{};
        Pending.X += Frame.X;
        Pending.Y += Frame.Y;
        Pending.Wheel += Frame.Wheel;
    }

    void BeginTick() { Tick = std::exchange(Pending, {}); }

    Sample Frame;
    Sample Tick;

  private:
    Sample Pending;
    bool Locked = false;
};
} // namespace UHE
