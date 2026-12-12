import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

try:
    import pygame
except ImportError:
    pygame = None  # type: ignore[assignment]

from pymunk.space_debug_draw_options import SpaceDebugColor


@unittest.skipIf(pygame is None, "pygame is not installed")
class UnitTestPygameUtil(unittest.TestCase):
    def _filled_pixels(self, a: tuple[int, int], b: tuple[int, int]) -> int:
        from pymunk import pygame_util

        surface = pygame.Surface((120, 120))
        surface.fill((0, 0, 0))
        options = pygame_util.DrawOptions(surface)
        color = SpaceDebugColor(255, 255, 255, 255)
        options.draw_fat_segment(a, b, 8, color, color)
        return sum(
            1
            for x in range(120)
            for y in range(120)
            if surface.get_at((x, y))[0] > 0
        )

    def test_fat_segment_has_same_width_for_every_diagonal(self) -> None:
        # Mirrored segments must cover the same area, the thickness must not
        # depend on the sign of the slope.
        down_right = self._filled_pixels((20, 20), (100, 100))
        up_right = self._filled_pixels((20, 100), (100, 20))
        self.assertAlmostEqual(down_right, up_right, delta=up_right * 0.02)


if __name__ == "__main__":
    unittest.main()
