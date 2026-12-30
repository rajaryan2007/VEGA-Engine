#pragma once

#include "UHE/Core/Core.h"
#include <utility>

namespace UHE {

class UHE_API Input {
public:
  static bool IsKeyPressed(int keycode);

  static bool IsMouseButtonPressed(int button);
  static std::pair<float, float> GetMousePosition();
  static float GetMouseX();
  static float GetMouseY();

  /// @brief Whether a window exists to read: false in a headless process (a
  /// server, a test), where every query above would dereference no window.
  static bool HasWindow();

  // ── game input: mouse look for a game running in the window ─────────────

  /// @brief How far the mouse moved between the last two frames, in pixels;
  /// zero while the game does not have the focus (HasGameFocus).
  static std::pair<float, float> GetMouseDelta();
  /// @brief The wheel's vertical travel during the last frame; zero without the focus.
  static float GetMouseWheelDelta();

  /**
   * @brief Hides the cursor and confines it to the window, for mouse look.
   *
   * A lock taken here is the game's: BeginFrame lets it go when Escape is
   * pressed, the window loses focus, or the host takes the focus away
   * (SetGameFocus), and a lock is refused while the game has no focus.
   */
  static void SetCursorLocked(bool locked);
  [[nodiscard]] static bool IsCursorLocked();

  /// @brief Whether the game owns the mouse. A host that shows the game in a
  /// panel (the editor's viewport in Play) says so every frame; true otherwise.
  static void SetGameFocus(bool focused);
  [[nodiscard]] static bool HasGameFocus();

  /// @brief Samples this frame's mouse motion. The Application calls it once a
  /// frame, after the window's events are polled.
  static void BeginFrame();
  /// @brief The window's scroll callback reports the wheel here.
  static void AddMouseWheel(float delta);
};

} // namespace UHE
