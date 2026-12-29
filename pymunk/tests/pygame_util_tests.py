"""Pygame tests, loaded explicitly by the test runner with -d pygame."""

import unittest

import pygame

from pymunk import pygame_util
from pymunk.space_debug_draw_options import SpaceDebugColor


class UnitTestPygameUtil(unittest.TestCase):
    def _filled_pixels(self, a: tuple[int, int], b: tuple[int, int]) -> int:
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

    def test_fat_segment_endpoints_round_to_same_pixel(self) -> None:
        surface = pygame.Surface((32, 32), pygame.SRCALPHA)
        options = pygame_util.DrawOptions(surface)
        color = SpaceDebugColor(255, 255, 255, 255)
        options.draw_fat_segment((15.8, 16), (16.2, 16), 8, color, color)

        # The two round caps coincide, leaving a disk with the full diameter.
        self.assertEqual(surface.get_bounding_rect(), pygame.Rect(8, 8, 16, 16))

    def test_fat_segment_has_same_width_for_every_diagonal(self) -> None:
        # Mirrored segments must cover the same area, the thickness must not
        # depend on the sign of the slope.
        down_right = self._filled_pixels((20, 20), (100, 100))
        up_right = self._filled_pixels((20, 100), (100, 20))
        self.assertAlmostEqual(down_right, up_right, delta=up_right * 0.02)


class UnitTestBreakout(unittest.TestCase):
    def test_reset_during_brick_contact(self) -> None:
        import pymunk
        from pymunk.examples.breakout import collision_types, setup_level

        space = pymunk.Space()
        player = pymunk.Body(500, float("inf"))
        player.position = (300, 100)
        space.add(player)
        setup_level(space, player)
        shapes = set(space.shapes)
        ball = next(s for s in shapes if s.collision_type == collision_types["ball"])
        assert ball.body is not None
        # Start in contact with a brick in the lowest row.
        bricks = (b for b in space.bodies if b.body_type == pymunk.Body.KINEMATIC)
        brick = min(bricks, key=lambda b: b.position.y)
        ball.body.position = brick.position - (0, 9)
        ball.body.velocity = (0, 400)
        space.step(1 / 60)
        self.assertLess(ball.body.velocity.y, 0)

        setup_level(space, player)
        self.assertTrue(shapes.isdisjoint(space.shapes))
        self.assertEqual(len(space.shapes), len(shapes))
        self.assertEqual(len(space.bodies), len(shapes) + 1)
        self.assertIn(player, space.bodies)


if __name__ == "__main__":
    unittest.main()
