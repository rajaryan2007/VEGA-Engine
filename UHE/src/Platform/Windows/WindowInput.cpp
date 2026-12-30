#include "uhepch.h"
#include "GLFW/glfw3.h"
#include "UHE/Core/Application.h"
#include "UHE/Core/input.h"
#include "UHE/Core/keyCodes.h"

namespace UHE {

namespace
{
GLFWwindow* NativeWindow()
{
    return static_cast<GLFWwindow*>(Application::Get().GetWindow().GetNativeWindow());
}

struct GameInput
{
    bool Focus = true;
    bool LockedByGame = false; ///< the lock is the game's to drop (SetCursorLocked)
    bool HasLastCursor = false;
    bool WasLocked = false;
    double LastX = 0.0;
    double LastY = 0.0;
    float DeltaX = 0.0f;
    float DeltaY = 0.0f;
    float WheelPending = 0.0f;
    float Wheel = 0.0f;
};
GameInput s_Game;
} // namespace

bool Input::IsKeyPressed(int keycode)
{
    auto state = glfwGetKey(NativeWindow(), keycode);
    return state == GLFW_PRESS || state == GLFW_REPEAT;
}
bool Input::IsMouseButtonPressed(int button) {
    auto state = glfwGetMouseButton(NativeWindow(), button);
    return state == GLFW_PRESS;
}
std::pair<float, float> Input::GetMousePosition()
{
    double xpos, ypos;
    glfwGetCursorPos(NativeWindow(), &xpos, &ypos);
    return {(float)xpos, (float)ypos};
}
float Input::GetMouseX() {
  auto [x, y] = GetMousePosition();
  return x;
}
float Input::GetMouseY() {
  auto [x, y] = GetMousePosition();
  return y;
}

bool Input::HasWindow()
{
    return Application::Exists();
}

std::pair<float, float> Input::GetMouseDelta()
{
    if (!HasGameFocus())
        return {0.0f, 0.0f};
    return {s_Game.DeltaX, s_Game.DeltaY};
}

float Input::GetMouseWheelDelta()
{
    return HasGameFocus() ? s_Game.Wheel : 0.0f;
}

void Input::SetCursorLocked(bool locked)
{
    if (!HasWindow() || (locked && !HasGameFocus()))
        return;
    s_Game.LockedByGame = locked;
    Application::Get().GetWindow().SetCursorLocked(locked);
}

bool Input::IsCursorLocked()
{
    return HasWindow() && Application::Get().GetWindow().IsCursorLocked();
}

void Input::SetGameFocus(bool focused)
{
    s_Game.Focus = focused;
}

bool Input::HasGameFocus()
{
    return HasWindow() && s_Game.Focus && glfwGetWindowAttrib(NativeWindow(), GLFW_FOCUSED) == GLFW_TRUE;
}

void Input::BeginFrame()
{
    if (s_Game.LockedByGame && (!HasGameFocus() || IsKeyPressed(Key::Escape)))
    {
        s_Game.LockedByGame = false;
        Application::Get().GetWindow().SetCursorLocked(false);
    }

    double x = 0.0;
    double y = 0.0;
    glfwGetCursorPos(NativeWindow(), &x, &y);
    // Locking and unlocking move the cursor GLFW reports (to the centre, or back
    // to where it was): that jump is not motion the player made.
    const bool locked = IsCursorLocked();
    if (s_Game.HasLastCursor && locked == s_Game.WasLocked)
    {
        s_Game.DeltaX = static_cast<float>(x - s_Game.LastX);
        s_Game.DeltaY = static_cast<float>(y - s_Game.LastY);
    }
    else
    {
        s_Game.DeltaX = 0.0f;
        s_Game.DeltaY = 0.0f;
    }
    s_Game.LastX = x;
    s_Game.LastY = y;
    s_Game.HasLastCursor = true;
    s_Game.WasLocked = locked;

    s_Game.Wheel = s_Game.WheelPending;
    s_Game.WheelPending = 0.0f;
}

void Input::AddMouseWheel(float delta)
{
    s_Game.WheelPending += delta;
}
} // namespace UHE
