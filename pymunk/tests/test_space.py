import copy
import functools
import gc
import io
import pickle
import sys
import unittest
from collections.abc import Sequence
from typing import Any, Callable, Optional, cast

import pymunk as p
from pymunk import *
from pymunk.constraints import *
from pymunk.vec2d import Vec2d


class UnitTestSpace(unittest.TestCase):
    def _setUp(self) -> None:
        self.s = p.Space()

        self.b1, self.b2 = p.Body(1, 3), p.Body(10, 100)
        self.s.add(self.b1, self.b2)
        self.b1.position = 10, 0
        self.b2.position = 20, 0

        self.s1, self.s2 = p.Circle(self.b1, 5), p.Circle(self.b2, 10)
        self.s.add(self.s1, self.s2)

    def _tearDown(self) -> None:
        del self.s
        del self.b1, self.b2
        del self.s1, self.s2

    def testProperties(self) -> None:
        s = p.Space()

        self.assertEqual(s.iterations, 10)
        s.iterations = 15
        self.assertEqual(s.iterations, 15)

        self.assertEqual(s.gravity, (0, 0))
        s.gravity = Vec2d(10, 2)
        self.assertEqual(s.gravity, (10, 2))
        self.assertEqual(s.gravity.x, 10)

        self.assertEqual(s.damping, 1)
        s.damping = 3
        self.assertEqual(s.damping, 3)

        self.assertEqual(s.idle_speed_threshold, 0)
        s.idle_speed_threshold = 4
        self.assertEqual(s.idle_speed_threshold, 4)

        self.assertEqual(str(s.sleep_time_threshold), "inf")
        s.sleep_time_threshold = 5
        self.assertEqual(s.sleep_time_threshold, 5)

        self.assertAlmostEqual(s.collision_slop, 0.1)
        s.collision_slop = 6
        self.assertEqual(s.collision_slop, 6)

        self.assertAlmostEqual(s.collision_bias, 0.0017970074436)
        s.collision_bias = 0.2
        self.assertEqual(s.collision_bias, 0.2)

        self.assertEqual(s.collision_persistence, 3)
        s.collision_persistence = 9
        self.assertEqual(s.collision_persistence, 9)

        self.assertEqual(s.current_time_step, 0)
        s.step(0.1)
        self.assertEqual(s.current_time_step, 0.1)

        self.assertTrue(s.static_body is not None)
        self.assertEqual(s.static_body.body_type, p.Body.STATIC)

        self.assertEqual(s.threads, 1)
        s.threads = 2
        self.assertEqual(s.threads, 1)

    def testThreaded(self) -> None:
        s = p.Space(threaded=True)
        s.step(1)
        s.threads = 2
        import platform

        if platform.system() == "Windows":
            self.assertEqual(s.threads, 1)
        else:
            self.assertEqual(s.threads, 2)
        s.step(1)

    def test_solver_mode_asserts(self) -> None:
        s = p.Space(threaded=True)
        if s.threaded:
            with self.assertRaises(AssertionError):
                s.solver_mode = SolverMode.AUTO

        s = p.Space()
        b1, b2 = p.Body(1, 3), p.Body(10, 100)
        s1, s2 = p.Circle(b1, 5), p.Circle(b2, 10)
        s.add(b1, b2, s1, s2)

        def pre_solve(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            with self.assertRaises(AssertionError):
                s.solver_mode = SolverMode.AUTO
            data[1] = 1

        d = {}
        s.on_collision(0, 0, pre_solve=pre_solve, data=d)
        s.step(1)
        self.assertEqual(d[1], 1)

    def test_solver_mode(self) -> None:
        s = p.Space()
        self.assertEqual(s.solver_mode, SolverMode.BASELINE)
        s.solver_mode = SolverMode.AUTO
        self.assertEqual(s.solver_mode, SolverMode.AUTO)
        from pymunk._chipmunk_cffi import lib

        expected = lib.CP_CONTACT_SOLVER_BASELINE
        for backend in (lib.CP_CONTACT_SOLVER_AVX2, lib.CP_CONTACT_SOLVER_WASM_SIMD, lib.CP_CONTACT_SOLVER_NEON):
            if lib.cpContactSolverIsAvailable(backend):
                expected = backend
                break
        self.assertEqual(lib.cpSpaceGetContactSolver(s._space), expected)
        s.solver_mode = SolverMode.BASELINE
        self.assertEqual(lib.cpSpaceGetContactSolver(s._space), lib.CP_CONTACT_SOLVER_BASELINE)

    def test_solver_mode_copy_pickle(self) -> None:
        from pymunk._chipmunk_cffi import lib

        for mode in (SolverMode.BASELINE, SolverMode.AUTO):
            with self.subTest(mode=mode):
                s = p.Space()
                s.solver_mode = mode
                expected = lib.cpSpaceGetContactSolver(s._space)
                for clone in (s.copy(), pickle.loads(pickle.dumps(s))):
                    self.assertEqual(clone.solver_mode, mode)
                    self.assertEqual(lib.cpSpaceGetContactSolver(clone._space), expected)

    def testSpatialHash(self) -> None:
        s = p.Space()
        s.use_spatial_hash(10, 100)
        s.step(1)
        s.add(p.Body(1, 2))
        s.step(1)

    def testAddRemove(self) -> None:
        s = p.Space()

        self.assertTrue(len(s.bodies) == 0)
        self.assertTrue(len(s.shapes) == 0)

        b = p.Body(1, 2)
        s.add(b)
        self.assertEqual(list(s.bodies), [b])
        self.assertTrue(len(s.shapes) == 0)

        c1 = p.Circle(b, 10)
        s.add(c1)
        self.assertEqual(list(s.bodies), [b])
        self.assertEqual(list(s.shapes), [c1])

        c2 = p.Circle(b, 15)
        s.add(c2)
        self.assertEqual(len(s.shapes), 2)
        self.assertTrue(c1 in s.shapes)
        self.assertTrue(c2 in s.shapes)

        s.remove(c1)
        self.assertEqual(list(s.shapes), [c2])

        s.remove(c2, b)
        self.assertEqual(len(s.bodies), 0)
        self.assertEqual(len(s.shapes), 0)

        # note that shape is before the body, which is something to test
        s.add(c2, b)
        self.assertEqual(list(s.bodies), [b])
        self.assertEqual(list(s.shapes), [c2])

    def testAddShapeAsserts(self) -> None:
        s1 = p.Space()
        s2 = p.Space()
        c1 = p.Circle(s1.static_body, 10)
        s1.add(c1)

        self.assertRaises(AssertionError, s1.add, c1)
        self.assertRaises(AssertionError, s2.add, c1)

        c2 = p.Circle(None, 10)

        self.assertRaises(AssertionError, s1.add, c2)

        b = p.Body(1, 2)
        c3 = p.Circle(b, 10)

        self.assertRaises(AssertionError, s1.add, c3)

    def testAddBodyAsserts(self) -> None:
        s1 = p.Space()
        s2 = p.Space()
        c1 = p.Circle(s1.static_body, 10)

        s1.add(c1)

        self.assertRaises(AssertionError, s1.add, c1)
        self.assertRaises(AssertionError, s2.add, c1)

    def testAddConstraintAsserts(self) -> None:
        s1 = p.Space()
        b1 = p.Body(1, 2)
        b2 = p.Body(1, 2)
        c1 = p.PinJoint(b1, b2, (20, 0), (-20, 0))

        s1.add(c1)

        self.assertRaises(AssertionError, s1.add, c1)

    def test_add_constraint_to_another_space(self) -> None:
        s1 = p.Space()
        s2 = p.Space()
        b1 = p.Body(1, 2)
        b2 = p.Body(1, 2)
        b2.position = (10, 0)
        joint = p.PinJoint(b1, b2)
        s1.add(b1, b2, joint)

        with self.assertRaisesRegex(
            AssertionError, "Constraint already added to another space"
        ):
            s2.add(joint)

        self.assertEqual(list(s1.constraints), [joint])
        self.assertEqual(list(s2.constraints), [])
        s1.step(0.01)

        # Moving the joint to another space is valid after removing it first.
        s1.remove(joint, b1, b2)
        s2.add(b1, b2, joint)
        self.assertEqual(list(s1.constraints), [])
        self.assertEqual(list(s2.constraints), [joint])
        s2.step(0.01)

    def testPointQueryNearestWithShapeFilter(self) -> None:
        s = p.Space()
        b1 = p.Body(1, 1)
        s1 = p.Circle(b1, 10)
        s.add(b1, s1)

        tests = [
            {"c1": 0b00, "m1": 0b00, "c2": 0b00, "m2": 0b00, "hit": 0},
            {"c1": 0b01, "m1": 0b01, "c2": 0b01, "m2": 0b01, "hit": 1},
            {"c1": 0b10, "m1": 0b01, "c2": 0b01, "m2": 0b10, "hit": 1},
            {"c1": 0b01, "m1": 0b01, "c2": 0b11, "m2": 0b11, "hit": 1},
            {"c1": 0b11, "m1": 0b00, "c2": 0b11, "m2": 0b00, "hit": 0},
            {"c1": 0b00, "m1": 0b11, "c2": 0b00, "m2": 0b11, "hit": 0},
            {"c1": 0b01, "m1": 0b10, "c2": 0b10, "m2": 0b00, "hit": 0},
            {"c1": 0b01, "m1": 0b10, "c2": 0b10, "m2": 0b10, "hit": 0},
            {"c1": 0b01, "m1": 0b10, "c2": 0b10, "m2": 0b01, "hit": 1},
            {"c1": 0b01, "m1": 0b11, "c2": 0b00, "m2": 0b10, "hit": 0},
        ]

        for test in tests:
            f1 = p.ShapeFilter(categories=test["c1"], mask=test["m1"])
            f2 = p.ShapeFilter(categories=test["c2"], mask=test["m2"])
            s1.filter = f1
            hit = s.point_query_nearest((0, 0), 0, f2)
            self.assertEqual(
                hit is not None,
                test["hit"],
                "Got {} is not None, expected {} for test: {}".format(hit, test["hit"], test),
            )

    def testPointQuery(self) -> None:
        s = p.Space()
        b1 = p.Body(1, 1)
        b1.position = 19, 0
        s1 = p.Circle(b1, 10)
        s.add(b1, s1)

        b2 = p.Body(1, 1)
        b2.position = 0, 0
        s2 = p.Circle(b2, 10)
        s.add(b2, s2)
        s1.filter = p.ShapeFilter(categories=0b10, mask=0b01)
        hits = s.point_query((23, 0), 0, p.ShapeFilter(categories=0b01, mask=0b10))

        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].shape, s1)
        self.assertEqual(hits[0].point, (29, 0))
        self.assertEqual(hits[0].distance, -6)
        self.assertEqual(hits[0].gradient, (1, 0))

        hits = s.point_query((30, 0), 0, p.ShapeFilter())
        self.assertEqual(len(hits), 0)

        hits = s.point_query((30, 0), 30, p.ShapeFilter())
        self.assertEqual(len(hits), 2)
        self.assertEqual(hits[0].shape, s2)
        self.assertEqual(hits[0].point, (10, 0))
        self.assertEqual(hits[0].distance, 20)
        self.assertEqual(hits[0].gradient, (1, 0))

        self.assertEqual(hits[1].shape, s1)
        self.assertEqual(hits[1].point, (29, 0))
        self.assertEqual(hits[1].distance, 1)
        self.assertEqual(hits[1].gradient, (1, 0))

    def testPointQuerySensor(self) -> None:
        s = p.Space()
        c = p.Circle(s.static_body, 10)
        c.sensor = True
        s.add(c)
        hits = s.point_query((0, 0), 100, p.ShapeFilter())
        self.assertEqual(len(hits), 1)

    def testPointQueryNearest(self) -> None:
        s = p.Space()
        b1 = p.Body(1, 1)
        b1.position = 19, 0
        s1 = p.Circle(b1, 10)
        s.add(b1, s1)

        hit = s.point_query_nearest((23, 0), 0, p.ShapeFilter())
        assert hit is not None
        self.assertEqual(hit.shape, s1)
        self.assertEqual(hit.point, (29, 0))
        self.assertEqual(hit.distance, -6)
        self.assertEqual(hit.gradient, (1, 0))

        hit = s.point_query_nearest((30, 0), 0, p.ShapeFilter())
        self.assertEqual(hit, None)

        hit = s.point_query_nearest((30, 0), 10, p.ShapeFilter())
        assert hit is not None
        self.assertEqual(hit.shape, s1)
        self.assertEqual(hit.point, (29, 0))
        self.assertEqual(hit.distance, 1)
        self.assertEqual(hit.gradient, (1, 0))

    def testBBQuery(self) -> None:
        s = p.Space()

        b1 = p.Body(1, 1)
        b1.position = 19, 0
        s1 = p.Circle(b1, 10)
        s.add(b1, s1)

        b2 = p.Body(1, 1)
        b2.position = 0, 0
        s2 = p.Circle(b2, 10)
        s.add(b2, s2)

        bb = p.BB(-7, -7, 7, 7)
        hits = s.bb_query(bb, p.ShapeFilter())
        self.assertEqual(len(hits), 1)
        self.assertTrue(s2 in hits)
        self.assertTrue(s1 not in hits)

    def testBBQuerySensor(self) -> None:
        s = p.Space()
        c = p.Circle(s.static_body, 10)
        c.sensor = True
        s.add(c)
        hits = s.bb_query(p.BB(0, 0, 10, 10), p.ShapeFilter())
        self.assertEqual(len(hits), 1)

    def testShapeQuery(self) -> None:
        self._setUp()
        b = p.Body(body_type=p.Body.KINEMATIC)
        s = p.Circle(b, 2)
        b.position = 20, 1

        hits = self.s.shape_query(s)

        self.assertEqual(len(hits), 1)
        self.assertEqual(self.s2, hits[0].shape)
        self._tearDown()

    def testShapeQuerySensor(self) -> None:
        s = p.Space()
        c = p.Circle(s.static_body, 10)
        c.sensor = True
        s.add(c)
        hits = s.shape_query(p.Circle(None, 200))
        self.assertEqual(len(hits), 1)

    def testStaticPointQueries(self) -> None:
        self._setUp()
        b = p.Body(body_type=p.Body.KINEMATIC)
        c = p.Circle(b, 10)
        b.position = -50, -50

        self.s.add(b, c)

        hit = self.s.point_query_nearest((-50, -55), 0, p.ShapeFilter())
        assert hit is not None
        self.assertEqual(hit.shape, c)

        hits = self.s.point_query((-50, -55), 0, p.ShapeFilter())
        self.assertEqual(hits[0].shape, c)
        self._tearDown()

    def testSensorQueries(self) -> None:
        s = p.Space()

        b1 = p.Body(1, 1)
        b1.position = 3, 0
        s1 = p.Circle(b1, 1)
        s1.sensor = True
        s.add(b1, s1)

        b2 = p.Body(1, 1)
        b2.position = 6, 0
        s2 = p.Circle(b2, 1)
        s.add(b2, s2)

        r1 = s.bb_query(p.BB(0, 0, 10, 10), p.ShapeFilter())
        assert len(r1), 2

        r2 = s.point_query((0, 0), 10, p.ShapeFilter())
        assert len(r2), 2

        r3 = s.point_query_nearest((0, 0), 10, p.ShapeFilter())
        assert r3 is not None
        self.assertEqual(r3.shape, s1)

        r4 = s.shape_query(p.Circle(p.Body(body_type=p.Body.KINEMATIC), 10))
        assert len(r4), 2

        r5 = s.segment_query((0, 0), (10, 0), 1, p.ShapeFilter())
        assert len(r5), 2

        r6 = s.segment_query_first((0, 0), (10, 0), 1, p.ShapeFilter())
        assert r6 is not None
        self.assertEqual(r6.shape, s1)

    def testReindexShape(self) -> None:
        s = p.Space()

        b = p.Body(body_type=p.Body.KINEMATIC)
        c = p.Circle(b, 10)

        s.add(b, c)

        b.position = -50, -50
        hit = s.point_query_nearest((-50, -55), 0, p.ShapeFilter())
        self.assertEqual(hit, None)
        s.reindex_shape(c)
        hit = s.point_query_nearest((-50, -55), 0, p.ShapeFilter())
        assert hit is not None
        self.assertEqual(hit.shape, c)

    def testReindexShapesForBody(self) -> None:
        s = p.Space()
        b = p.Body(body_type=p.Body.STATIC)
        c = p.Circle(b, 10)

        s.add(b, c)

        b.position = -50, -50
        hit = s.point_query_nearest((-50, -55), 0, p.ShapeFilter())
        self.assertEqual(hit, None)
        s.reindex_shapes_for_body(b)

        hit = s.point_query_nearest((-50, -55), 0, p.ShapeFilter())
        assert hit is not None
        self.assertEqual(hit.shape, c)

    def testReindexStatic(self) -> None:
        s = p.Space()
        b = p.Body(body_type=p.Body.STATIC)
        c = p.Circle(b, 10)

        s.add(b, c)

        b.position = -50, -50
        hit = s.point_query_nearest((-50, -55), 0, p.ShapeFilter())
        self.assertEqual(hit, None)
        s.reindex_static()
        hit = s.point_query_nearest((-50, -55), 0, p.ShapeFilter())
        assert hit is not None
        self.assertEqual(hit.shape, c)

    def testReindexStaticCollision(self) -> None:
        s = p.Space()
        b1 = p.Body(10, 1000)
        c1 = p.Circle(b1, 10)
        b1.position = Vec2d(20, 20)

        b2 = p.Body(body_type=p.Body.STATIC)
        s2 = p.Segment(b2, (-10, 0), (10, 0), 1)

        s.add(b1, c1)
        s.add(b2, s2)

        s2.unsafe_set_endpoints((-10, 0), (100, 0))
        s.gravity = 0, -100

        for _ in range(10):
            s.step(0.1)

        self.assertTrue(b1.position.y < 0)

        b1.position = Vec2d(20, 20)
        b1.velocity = 0, 0
        s.reindex_static()

        for _ in range(10):
            s.step(0.1)

        self.assertTrue(b1.position.y > 10)

    def testSegmentQuery(self) -> None:
        s = p.Space()

        b1 = p.Body(1, 1)
        b1.position = 19, 0
        s1 = p.Circle(b1, 10)
        s.add(b1, s1)

        b2 = p.Body(1, 1)
        b2.position = 0, 0
        s2 = p.Circle(b2, 10)
        s.add(b2, s2)

        hits = s.segment_query((-13, 0), (131, 0), 0, p.ShapeFilter())

        self.assertEqual(len(hits), 2)
        self.assertEqual(hits[0].shape, s2)
        self.assertEqual(hits[0].point, (-10, 0))
        self.assertEqual(hits[0].normal, (-1, 0))
        self.assertAlmostEqual(hits[0].alpha, 0.0208333333333)

        self.assertEqual(hits[1].shape, s1)
        self.assertEqual(hits[1].point, (9, 0))
        self.assertEqual(hits[1].normal, (-1, 0))
        self.assertAlmostEqual(hits[1].alpha, 0.1527777777777)

        hits = s.segment_query((-13, 50), (131, 50), 0, p.ShapeFilter())
        self.assertEqual(len(hits), 0)

    def testSegmentQuerySensor(self) -> None:
        s = p.Space()
        c = p.Circle(s.static_body, 10)
        c.sensor = True
        s.add(c)
        hits = s.segment_query((-20, 0), (20, 0), 1, p.ShapeFilter())
        self.assertEqual(len(hits), 1)

    def testSegmentQueryFirst(self) -> None:
        s = p.Space()

        b1 = p.Body(1, 1)
        b1.position = 19, 0
        s1 = p.Circle(b1, 10)
        s.add(b1, s1)

        b2 = p.Body(1, 1)
        b2.position = 0, 0
        s2 = p.Circle(b2, 10)
        s.add(b2, s2)

        hit = s.segment_query_first((-13, 0), (131, 0), 0, p.ShapeFilter())

        assert hit is not None
        self.assertEqual(hit.shape, s2)
        self.assertEqual(hit.point, (-10, 0))
        self.assertEqual(hit.normal, (-1, 0))
        self.assertAlmostEqual(hit.alpha, 0.0208333333333)

        hit = s.segment_query_first((-13, 50), (131, 50), 0, p.ShapeFilter())
        self.assertEqual(hit, None)

    def testStaticSegmentQueries(self) -> None:
        self._setUp()
        b = p.Body(body_type=p.Body.KINEMATIC)
        c = p.Circle(b, 10)
        b.position = -50, -50

        self.s.add(b, c)

        hit = self.s.segment_query_first((-70, -50), (-30, -50), 0, p.ShapeFilter())
        assert hit is not None
        self.assertEqual(hit.shape, c)
        hits = self.s.segment_query((-70, -50), (-30, -50), 0, p.ShapeFilter())
        self.assertEqual(hits[0].shape, c)
        self._tearDown()

    def testCollisionHandlerBegin(self) -> None:
        s = p.Space()
        b1 = p.Body(1, 1)
        c1 = p.Circle(b1, 10)
        b2 = p.Body(1, 1)
        c2 = p.Circle(b2, 10)
        s.add(b1, c1, b2, c2)

        self.hits = 0

        def begin(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            self.hits += 1

        s.on_collision(0, 0, begin=begin)

        for x in range(10):
            s.step(0.1)

        self.assertEqual(self.hits, 1)

    def testCollisionHandlerPreSolve(self) -> None:
        s = p.Space()
        b1 = p.Body(1, 1)
        c1 = p.Circle(b1, 10)
        c1.collision_type = 1
        b2 = p.Body(1, 1)
        c2 = p.Circle(b2, 10)
        s.add(b1, c1, b2, c2)

        d = {}

        def pre_solve(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            d["shapes"] = arb.shapes
            d["space"] = space  # type: ignore
            d["test"] = data["test"]

        data = {"test": 1}
        s.on_collision(0, 1, pre_solve=pre_solve, data=data)

        s.step(0.1)
        self.assertEqual(c1, d["shapes"][1])
        self.assertEqual(c2, d["shapes"][0])
        self.assertEqual(s, d["space"])
        self.assertEqual(1, d["test"])

    def testCollisionHandlerPostSolve(self) -> None:
        self._setUp()
        self.hit = 0

        def post_solve(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            self.hit += 1

        self.s.on_collision(0, 0, post_solve=post_solve)
        self.s.step(0.1)
        self.assertEqual(self.hit, 1)
        self._tearDown()

    def testCollisionHandlerSeparate(self) -> None:
        s = p.Space()

        b1 = p.Body(1, 1)
        c1 = p.Circle(b1, 10)
        b1.position = 9, 11

        b2 = p.Body(body_type=p.Body.STATIC)
        c2 = p.Circle(b2, 10)
        b2.position = 0, 0

        s.add(b1, c1, b2, c2)
        s.gravity = 0, -100

        self.separated = False

        def separate(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            self.separated = True

        s.on_collision(0, 0, separate=separate)

        for x in range(10):
            s.step(0.1)

        self.assertTrue(self.separated)

    def testCollisionHandlerDefaultCallbacks(self) -> None:
        s = p.Space()

        b1 = p.Body(1, 1)
        c1 = p.Circle(b1, 10)
        b1.position = 9, 11

        b2 = p.Body(body_type=p.Body.STATIC)
        c2 = p.Circle(b2, 10)
        b2.position = 0, 0

        s.add(b1, c1, b2, c2)
        s.gravity = 0, -100

        s.on_collision(
            None,
            None,
            begin=p.empty_callback,
            pre_solve=p.empty_callback,
            post_solve=p.empty_callback,
            separate=p.empty_callback,
        )

        for _ in range(10):
            s.step(0.1)

    def testRemoveInSeparateWithinStep(self) -> None:
        s = p.Space()

        shape1 = p.Circle(s.static_body, 1)
        shape1.collision_type = 1

        body2 = p.Body(1, 1)
        shape2 = p.Circle(body2, 1)

        body3 = p.Body(1, 1)
        shape3 = p.Circle(body3, 1)

        s.add(shape1, shape2, body2, shape3, body3)

        def remove1(*_: Any) -> None:
            s.remove(shape1)

        def remove2(*_: Any) -> None:
            s.remove(shape2)

        def remove3(*_: Any) -> None:
            s.remove(shape3)

        s.on_collision(separate=remove1)
        s.on_collision(1, separate=remove2)
        s.on_collision(0, 1, separate=remove3)

        for _ in range(10):
            s.step(1)

        self.assertEqual(len(s.shapes), 0)

    def testRemoveInSeparateWithoutStep(self) -> None:
        s = p.Space()

        shape1 = p.Circle(s.static_body, 1)
        shape1.collision_type = 1

        body2 = p.Body(1, 1)
        shape2 = p.Circle(body2, 1)

        body3 = p.Body(1, 1)
        shape3 = p.Circle(body3, 1)

        s.add(shape1, shape2, body2, shape3, body3)

        def remove2(*_: Any) -> None:
            s.remove(shape2, body2)

        def remove3(*_: Any) -> None:
            s.remove(shape3, body3)

        s.on_collision(0, separate=remove2)
        s.on_collision(1, separate=remove3)

        s.step(0.1)

        self.assertEqual(len(s.shapes), 3)
        s.remove(shape1)
        self.assertEqual(len(s.shapes), 0)

    def testCollisionHandlerRemoveAfterSeparate(self) -> None:
        # In this test the separate must happen before post_solve in the same step()
        print()
        space = p.Space()

        shape1 = p.Circle(space.static_body, 1)
        shape1.collision_type = 1

        body2 = p.Body()
        shape2 = p.Circle(body2, 1)
        shape2.density = 1
        shape2.collision_type = 2

        body3 = p.Body(body_type=p.Body.KINEMATIC)
        shape3 = p.Circle(body3, 1)
        shape3.collision_type = 3

        space.add(shape1, body2, shape2, shape3, body3)

        def separate(arbiter: p.Arbiter, space: p.Space, data: Any) -> None:
            self.separate_occurred = True

        def post_solve(arbiter: p.Arbiter, space: p.Space, data: Any) -> None:
            if self.separate_occurred:
                space.remove(*arbiter.shapes)

        space.on_collision(1, 2, post_solve=post_solve)
        space.on_collision(3, 2, separate=separate)

        self.separate_occurred = False
        space.step(1)
        body3.position = 10, 0

        self.separate_occurred = False
        space.step(1)
        space.remove(shape3)

    def testCollisionHandlerAddRemoveInStep(self) -> None:
        s = p.Space()

        b1 = p.Body(1, 2)
        c1 = p.Circle(b1, 2)

        b2 = p.Body(1, 2)
        c2 = p.Circle(b2, 2)

        s.add(b1, b2, c1, c2)

        b = p.Body(1, 2)
        c = p.Circle(b, 2)

        def pre_solve_add(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            space.add(b, c)
            space.add(c, b)
            self.assertTrue(b not in s.bodies)
            self.assertTrue(c not in s.shapes)

        def pre_solve_remove(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            space.remove(b, c)
            space.remove(c, b)
            self.assertTrue(b in s.bodies)
            self.assertTrue(c in s.shapes)

        s.on_collision(pre_solve=pre_solve_add)

        s.step(0.1)
        self.assertTrue(b in s.bodies)
        self.assertTrue(c in s.shapes)

        s.on_collision(pre_solve=pre_solve_remove)

        s.step(0.1)

        self.assertTrue(b not in s.bodies)
        self.assertTrue(c not in s.shapes)

    def testAddInCallbackKeepsOrder(self) -> None:
        bodies = [p.Body(1, 1) for _ in range(20)]
        for objs in (bodies, bodies[::-1]):
            s = p.Space()
            b = p.Body(1, 1)
            s.add(b, p.Circle(b, 1), p.Circle(s.static_body, 1))
            s.on_collision(begin=lambda arb, space, data: space.add(*data), data=objs)
            s.step(0.1)
            self.assertEqual(list(s.bodies), [b, *objs])
            s.remove(*objs)

    def testCollisionHandlerRemoveInStep(self) -> None:
        self._setUp()
        s = self.s

        def pre_solve(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            space.remove(*arb.shapes)

        s.on_collision(0, 0, pre_solve=pre_solve)

        s.step(0.1)

        self.assertTrue(self.s1 not in s.shapes)
        self.assertTrue(self.s2 not in s.shapes)
        self._tearDown()

    def testCollisionHandlerOrder(self) -> None:
        s = p.Space()

        callback_calls = []

        def callback(
            name: str,
            types: tuple[Optional[int], Optional[int]],
            arb: p.Arbiter,
            space: p.Space,
            data: dict[Any, Any],
        ) -> None:
            callback_calls.append(
                (
                    name,
                    types,
                    (arb.shapes[0].collision_type, arb.shapes[1].collision_type),
                )
            )

        handler_order = [
            (1, 2),
            (2, 1),
            (1, None),
            (2, None),
            (None, None),
        ]

        for t1, t2 in handler_order:
            s.on_collision(
                t1,
                t2,
                begin=functools.partial(callback, "begin", (t1, t2)),
                pre_solve=functools.partial(callback, "pre_solve", (t1, t2)),
                post_solve=functools.partial(callback, "post_solve", (t1, t2)),
                separate=functools.partial(callback, "separate", (t1, t2)),
            )

        b1 = p.Body(1, 30)
        c1 = p.Circle(b1, 10)
        b1.position = 5, 3
        c1.collision_type = 2
        c1.friction = 0.5

        b2 = p.Body(body_type=p.Body.STATIC)
        c2 = p.Circle(b2, 10)
        c2.collision_type = 1
        c2.friction = 0.8

        s.add(b1, c1, b2, c2)

        s.step(0.1)
        b1.position = 100, 100
        s.step(0.1)

        expected_calls = [
            ("begin", (1, 2), (1, 2)),
            ("begin", (2, 1), (2, 1)),
            ("begin", (1, None), (1, 2)),
            ("begin", (2, None), (2, 1)),
            ("begin", (None, None), (1, 2)),
            ("pre_solve", (1, 2), (1, 2)),
            ("pre_solve", (2, 1), (2, 1)),
            ("pre_solve", (1, None), (1, 2)),
            ("pre_solve", (2, None), (2, 1)),
            ("pre_solve", (None, None), (1, 2)),
            ("post_solve", (1, 2), (1, 2)),
            ("post_solve", (2, 1), (2, 1)),
            ("post_solve", (1, None), (1, 2)),
            ("post_solve", (2, None), (2, 1)),
            ("post_solve", (None, None), (1, 2)),
            ("separate", (1, 2), (1, 2)),
            ("separate", (2, 1), (2, 1)),
            ("separate", (1, None), (1, 2)),
            ("separate", (2, None), (2, 1)),
            ("separate", (None, None), (1, 2)),
        ]
        self.assertListEqual(callback_calls, expected_calls)

    def testSameTypeCollisionHandler(self) -> None:
        s = p.Space()

        callback_calls = []

        def callback(
            name: str,
            types: tuple[Optional[int], Optional[int]],
            arb: p.Arbiter,
            space: p.Space,
            data: dict[Any, Any],
        ) -> None:
            callback_calls.append(
                (
                    name,
                    types,
                    (arb.shapes[0].friction, arb.shapes[1].friction),
                )
            )

        handler_order = [
            (1, 1),
            (1, None),
            (None, None),
        ]

        for t1, t2 in handler_order:
            s.on_collision(
                t1,
                t2,
                begin=functools.partial(callback, "begin", (t1, t2)),
                pre_solve=functools.partial(callback, "pre_solve", (t1, t2)),
                post_solve=functools.partial(callback, "post_solve", (t1, t2)),
                separate=functools.partial(callback, "separate", (t1, t2)),
            )

        b1 = p.Body(1, 30)
        c1 = p.Circle(b1, 10)
        b1.position = 5, 3
        c1.collision_type = 1
        c1.friction = 1

        b2 = p.Body(body_type=p.Body.STATIC)
        c2 = p.Circle(b2, 10)
        c2.collision_type = 1
        c2.friction = 2

        s.add(b1, c1, b2, c2)

        s.step(0.1)
        b1.position = 100, 100
        s.step(0.1)

        expected_calls = [
            ("begin", (1, 1), (2, 1)),
            ("begin", (1, None), (2, 1)),
            ("begin", (1, None), (1, 2)),
            ("begin", (None, None), (2, 1)),
            ("pre_solve", (1, 1), (2, 1)),
            ("pre_solve", (1, None), (2, 1)),
            ("pre_solve", (1, None), (1, 2)),
            ("pre_solve", (None, None), (2, 1)),
            ("post_solve", (1, 1), (2, 1)),
            ("post_solve", (1, None), (2, 1)),
            ("post_solve", (1, None), (1, 2)),
            ("post_solve", (None, None), (2, 1)),
            ("separate", (1, 1), (2, 1)),
            ("separate", (1, None), (2, 1)),
            ("separate", (1, None), (1, 2)),
            ("separate", (None, None), (2, 1)),
        ]
        self.assertListEqual(callback_calls, expected_calls)

    def testWildcardCollisionHandler(self) -> None:
        s = p.Space()
        b1 = p.Body(1, 1)
        c1 = p.Circle(b1, 10)
        b2 = p.Body(1, 1)
        c2 = p.Circle(b2, 10)
        s.add(b1, c1, b2, c2)

        d = {}

        def pre_solve(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            d["shapes"] = arb.shapes
            d["space"] = space  # type: ignore

        s.on_collision(1, None, pre_solve=pre_solve)
        with self.assertRaises(AssertionError):
            s.on_collision(None, 1, pre_solve=pre_solve)

        s.step(0.1)

        self.assertEqual({}, d)

        c1.collision_type = 1
        s.step(0.1)

        self.assertEqual(c1, d["shapes"][0])
        self.assertEqual(c2, d["shapes"][1])
        self.assertEqual(s, d["space"])

    def testDefaultCollisionHandler(self) -> None:
        s = p.Space()
        b1 = p.Body(1, 1)
        c1 = p.Circle(b1, 10)
        c1.collision_type = 1
        b2 = p.Body(1, 1)
        c2 = p.Circle(b2, 10)
        c2.collision_type = 2
        s.add(b1, c1, b2, c2)

        d = {}

        def pre_solve(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            d["shapes"] = arb.shapes
            d["space"] = space  # type: ignore

        s.on_collision(pre_solve=pre_solve)
        s.step(0.1)

        self.assertEqual(c1, d["shapes"][1])
        self.assertEqual(c2, d["shapes"][0])
        self.assertEqual(s, d["space"])

    def testPostStepCallback(self) -> None:
        s = p.Space()
        b1, b2 = p.Body(1, 3), p.Body(10, 100)
        s.add(b1, b2)
        b1.position = 10, 0
        b2.position = 20, 0
        s1, s2 = p.Circle(b1, 5), p.Circle(b2, 10)
        s.add(s1, s2)

        self.calls = 0

        def callback(
            space: p.Space,
            key: Any,
            shapes: Sequence[Shape],
            test_self: "UnitTestSpace",
        ) -> None:
            for shape in shapes:
                s.remove(shape)
            test_self.calls += 1

        def pre_solve(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            # note that we dont pass on the whole arbiters object, instead
            # we take only the shapes.
            space.add_post_step_callback(callback, 0, arb.shapes, test_self=self)

        s.on_collision(0, 0, pre_solve=pre_solve)

        s.step(0.1)
        self.assertEqual(len(s.shapes), 0)
        self.assertEqual(self.calls, 1)

        s.step(0.1)

        self.assertEqual(self.calls, 1)

    def testPostStepCallbackAddsCallback(self) -> None:
        s = p.Space()
        calls = []

        def inner(space: p.Space, key: str) -> None:
            calls.append(key)

        def outer(space: p.Space, key: str) -> None:
            calls.append(key)
            self.assertTrue(space.add_post_step_callback(inner, "inner"))
            self.assertFalse(space.add_post_step_callback(outer, "outer"))

        s.add_post_step_callback(outer, "outer")
        s.step(0.1)
        self.assertEqual(calls, ["outer"])
        s.step(0.1)
        s.step(0.1)
        self.assertEqual(calls, ["outer", "inner"])

    def testPostStepCallbackAddedBySeparate(self) -> None:
        s = p.Space()
        b = p.Body(1, 1)
        c = p.Circle(b, 1)
        s.add(b, c, p.Circle(s.static_body, 1))
        calls = []

        def separate(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            space.add_post_step_callback(lambda _, key: calls.append(key), "separated")

        s.on_collision(separate=separate)
        s.step(0.1)
        s.add_post_step_callback(lambda space, _: space.remove(c), "remove")
        s.step(0.1)
        s.step(0.1)
        self.assertEqual(calls, ["separated"])

    def testPostStepCallbackKeyIsUsedOncePerStep(self) -> None:
        s = p.Space()
        a = p.Circle(s.static_body, 1, (10, 0))
        body = p.Body(1, 1)
        b = p.Circle(body, 1)
        s.add(a, body, b, p.Circle(s.static_body, 1))
        s.step(0.1)
        added = []

        def remove(space: p.Space, shape: p.Shape) -> None:
            space.remove(shape)

        def separate(arb: p.Arbiter, space: p.Space, data: Any) -> None:
            added.append(space.add_post_step_callback(remove, a))

        s.on_collision(separate=separate)
        s.add_post_step_callback(remove, a)
        s.add_post_step_callback(remove, b)  # Calls separate after a is removed
        s.step(0.1)
        s.step(0.1)
        self.assertEqual(added, [False])

    def testDebugDraw(self) -> None:
        s = p.Space()

        b1 = p.Body(1, 3)
        s1 = p.Circle(b1, 5)
        s.add(b1, s1)
        s.step(1)
        o = p.SpaceDebugDrawOptions()

        new_out = io.StringIO()
        sys.stdout = new_out
        try:
            s.debug_draw(o)
        finally:
            sys.stdout = sys.__stdout__

        msg = (
            "draw_circle (Vec2d(0.0, 0.0), 0.0, 5.0, "
            "SpaceDebugColor(r=44.0, g=62.0, b=80.0, a=255.0), "
            "SpaceDebugColor(r=52.0, g=152.0, b=219.0, a=255.0))\n"
        )
        self.assertEqual(msg, new_out.getvalue())

    @unittest.skip(
        "Different behavior on windows sometimes. Expect it to be fixed in next major python version"
    )
    def testDebugDrawZeroLengthSpring(self) -> None:
        if sys.version_info < (3, 0):
            return
        s = p.Space()

        b1 = p.Body(1, 3)
        c = DampedSpring(b1, s.static_body, (0, 0), (0, 0), 0, 10, 1)
        s.add(b1, c)

        s.step(1)
        o = p.SpaceDebugDrawOptions()

        new_out = io.StringIO()
        sys.stdout = new_out
        try:
            s.debug_draw(o)
        finally:
            sys.stdout = sys.__stdout__

        expected = (
            "draw_dot (5.0, Vec2d(0.0, 0.0), SpaceDebugColor(r=142.0, g=68.0, b=173.0, a=255.0))\n"
            "draw_dot (5.0, Vec2d(0.0, 0.0), SpaceDebugColor(r=142.0, g=68.0, b=173.0, a=255.0)) \n"
            "draw_segment (Vec2d(0.0, 0.0), Vec2d(0.0, 0.0), SpaceDebugColor(r=142.0, g=68.0, b=173.0, a=255.0))\n"
            "draw_segment (Vec2d(0.0, 0.0), Vec2d(0.0, 0.0), SpaceDebugColor(r=142.0, g=68.0, b=173.0, a=255.0))\n"
        )

        actual = new_out.getvalue()
        try:
            self.assertEqual(expected, actual)
        except:
            print("\nExpected", expected)
            print("\nActual", actual)
            raise

    def testPicklePymunkVersionCheck(self) -> None:
        pickle_string = b"\x80\x04\x95\xc5\x01\x00\x00\x00\x00\x00\x00\x8c\x0cpymunk.space\x94\x8c\x05Space\x94\x93\x94)\x81\x94}\x94(\x8c\x04init\x94]\x94\x8c\x08threaded\x94\x89\x86\x94a\x8c\x07general\x94]\x94(\x8c\niterations\x94K\n\x86\x94\x8c\x07gravity\x94\x8c\x0cpymunk.vec2d\x94\x8c\x05Vec2d\x94\x93\x94G\x00\x00\x00\x00\x00\x00\x00\x00G\x00\x00\x00\x00\x00\x00\x00\x00\x86\x94R\x94\x86\x94\x8c\x07damping\x94G?\xf0\x00\x00\x00\x00\x00\x00\x86\x94\x8c\x14idle_speed_threshold\x94G\x00\x00\x00\x00\x00\x00\x00\x00\x86\x94\x8c\x14sleep_time_threshold\x94G\x7f\xf0\x00\x00\x00\x00\x00\x00\x86\x94\x8c\x0ecollision_slop\x94G?\xb9\x99\x99\xa0\x00\x00\x00\x86\x94\x8c\x0ecollision_bias\x94G?]q2\x0c\xdfCc\x86\x94\x8c\x15collision_persistence\x94K\x03\x86\x94\x8c\x07threads\x94K\x01\x86\x94e\x8c\x06custom\x94]\x94h\x07\x89\x86\x94a\x8c\x07special\x94]\x94(\x8c\x0epymunk_version\x94\x8c\x050.0.1\x94\x86\x94\x8c\x06bodies\x94]\x94\x86\x94\x8c\x06shapes\x94]\x94\x86\x94\x8c\x0bconstraints\x94]\x94\x86\x94\x8c\t_handlers\x94]\x94\x86\x94eub."

        with self.assertRaisesRegex(
            AssertionError,
            r"Pymunk version [0-9.]+ of pickled object does not match current Pymunk version [0-9.]+",
        ):
            pickle.loads(pickle_string)

    def testCopyMethods(self) -> None:
        self._testCopyMethod(lambda x: cast(Space, pickle.loads(pickle.dumps(x))))
        self._testCopyMethod(lambda x: copy.deepcopy(x))
        self._testCopyMethod(lambda x: x.copy())

    def _testCopyMethod(self, copy_func: Callable[[Space], Space]) -> None:
        s = p.Space(threaded=True)
        s.iterations = 2
        s.gravity = 3, 4
        s.damping = 5
        s.idle_speed_threshold = 6
        s.sleep_time_threshold = 7
        s.collision_slop = 8
        s.collision_bias = 9
        s.collision_persistence = 10
        s.threads = 2

        b1 = p.Body(1, 2)
        b2 = p.Body(3, 4)
        b3 = p.Body(5, 6)
        c1 = p.Circle(b1, 7)
        c2 = p.Circle(b1, 8)
        c3 = p.Circle(b2, 9)
        c4 = p.Circle(s.static_body, 10)
        s.add(b1, b2, b3, c1, c2, c3, c4)
        s.static_body.custom = "x"

        j1 = PinJoint(b1, b2)
        j2 = PinJoint(s.static_body, b2)
        s.add(j1, j2)

        s.on_collision(begin=f1)

        s.on_collision(1, pre_solve=f1)

        s.on_collision(1, 2, post_solve=f1)

        s.on_collision(3, 4, separate=f1)

        s2 = copy_func(s)

        # Assert properties
        self.assertEqual(s.threaded, s2.threaded)
        self.assertEqual(s.iterations, s2.iterations)
        self.assertEqual(s.gravity, s2.gravity)
        self.assertEqual(s.damping, s2.damping)
        self.assertEqual(s.idle_speed_threshold, s2.idle_speed_threshold)
        self.assertEqual(s.sleep_time_threshold, s2.sleep_time_threshold)
        self.assertEqual(s.collision_slop, s2.collision_slop)
        self.assertEqual(s.collision_bias, s2.collision_bias)
        self.assertEqual(s.collision_persistence, s2.collision_persistence)
        self.assertEqual(s.threads, s2.threads)

        # Assert shapes, bodies and constriants
        self.assertEqual([c.radius for c in s2.shapes], [7, 8, 9, 10])
        self.assertEqual([b.mass for b in s2.bodies], [1, 3, 5])
        self.assertEqual(s.static_body.custom, s2.static_body.custom)
        ja = [j.a for j in s2.constraints]
        self.assertIn(s2.static_body, ja)

        # Assert collision handlers
        h2 = s2._handlers[(None, None)]
        self.assertIsNotNone(h2.begin)
        self.assertEqual(h2.pre_solve, None)
        self.assertEqual(h2.post_solve, None)
        self.assertEqual(h2.separate, None)

        h2 = s2._handlers[(1, None)]
        self.assertEqual(h2.begin, None)
        self.assertIsNotNone(h2.pre_solve)
        self.assertEqual(h2.post_solve, None)
        self.assertEqual(h2.separate, None)

        h2 = s2._handlers[(1, 2)]
        self.assertEqual(h2.begin, None)
        self.assertEqual(h2.pre_solve, None)
        self.assertIsNotNone(h2.post_solve)
        self.assertEqual(h2.separate, None)

        h2 = s2._handlers[(3, 4)]
        self.assertEqual(h2.begin, None)
        self.assertEqual(h2.pre_solve, None)
        self.assertEqual(h2.post_solve, None)
        self.assertIsNotNone(h2.separate)

    def test_each_phase_keeps_its_data(self) -> None:
        for method in ["copy", "deepcopy", "pickle"]:
            for types in [(None, None), (1, None), (1, 2)]:
                with self.subTest(method=method, types=types):
                    space = make_space()
                    space.on_collision(
                        *types, begin=record_data, data={"phase": "begin"}
                    )
                    space.on_collision(
                        *types, pre_solve=record_data, data={"phase": "pre"}
                    )
                    space.on_collision(
                        *types, post_solve=record_data, data={"phase": "post"}
                    )
                    space.on_collision(
                        *types, separate=record_data, data={"phase": "separate"}
                    )
                    restored = clone(space, method)
                    restored.step(0.01)
                    restored.remove(next(iter(restored.shapes)))
                    self.assertEqual(
                        getattr(restored, "observed"),
                        [
                            {"phase": "begin"},
                            {"phase": "pre"},
                            {"phase": "post"},
                            {"phase": "separate"},
                        ],
                    )
                    self.assertEqual(getattr(space, "observed"), [])

    def test_shared_data_references_are_copied_together(self) -> None:
        for method in ["copy", "deepcopy", "pickle"]:
            with self.subTest(method=method):
                space = make_space()
                data = {"body": next(iter(space.bodies)), "values": [1]}
                setattr(space, "game_data", data)
                space.on_collision(begin=record_data, pre_solve=record_data, data=data)
                restored = clone(space, method)
                restored.step(0.01)
                seen = getattr(restored, "observed")
                self.assertEqual(len(seen), 2)
                self.assertIs(seen[0], seen[1])
                self.assertIs(seen[0], getattr(restored, "game_data"))
                self.assertIs(seen[0]["body"], next(iter(restored.bodies)))
                self.assertIsNot(seen[0], data)
                seen[0]["values"].append(2)
                self.assertEqual(data["values"], [1])

    def test_state_without_handler_data(self) -> None:
        space = make_space()
        space.on_collision(begin=record_data)
        state = copy.deepcopy(space.__getstate__())
        for name, handlers in state["special"]:
            if name == "_handlers":
                for _, handler in handlers:
                    handler.pop("_data", None)
        restored = p.Space.__new__(p.Space)
        restored.__setstate__(state)
        restored.step(0.01)
        self.assertEqual(getattr(restored, "observed"), [None])

    def testPickleCachedArbiters(self) -> None:
        s = p.Space()

        b1 = p.Body()
        b2 = p.Body()

        c1 = p.Circle(b1, 10)
        c2 = p.Circle(b2, 10)

        c1.mass = 1
        c2.mass = 1

        b2.position = 1, 2
        s.add(c1, c2, b1, b2)

        s.step(0.1)
        # print("\nOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOO")
        s_copy = s.copy()

        # a1 = [p.arbiter._arbiter_to_dict(_arb, s) for _arb in s._get_arbiters()]
        # a2 = [p.arbiter._arbiter_to_dict(_arb, s_copy) for _arb in s_copy._get_arbiters()]

        # print("a1", a1)
        # print("a2", a2)
        # print("XXXX")

        # print("s.bodies.position:")
        # print([b.position for b in s.bodies])
        # print("s_copy.bodies.position:")
        # print([b.position for b in s_copy.bodies])

        s.step(0.1)
        s_copy.step(0.1)

        # a1 = [p.arbiter._arbiter_to_dict(_arb, s) for _arb in s._get_arbiters()]
        # a2 = [p.arbiter._arbiter_to_dict(_arb, s_copy) for _arb in s_copy._get_arbiters()]

        # print("a1", a1)
        # print("a2", a2)
        # print("XXXX")

        # print("s.bodies.position:")
        # print([b.position for b in s.bodies])
        # print("s_copy.bodies.position:")
        # print([b.position for b in s_copy.bodies])

        s_copy.step(0.1)

        # a1 = [p.arbiter._arbiter_to_dict(_arb, s) for _arb in s._get_arbiters()]
        # a2 = [p.arbiter._arbiter_to_dict(_arb, s_copy) for _arb in s_copy._get_arbiters()]

        # print("a1", a1)
        # print("a2", a2)
        # print("XXXX")

        # print("s.bodies.position:")
        # print([b.position for b in s.bodies])
        # print("s_copy.bodies.position:")
        # print([b.position for b in s_copy.bodies])

        # TODO: to assert that everything is working as it should all
        # properties on the cached the arbiters should be asserted.
        bodies = list(s.bodies)
        copy_bodies = list(s_copy.bodies)
        self.assertAlmostEqual(bodies[0].position.x, copy_bodies[0].position.x)
        self.assertAlmostEqual(bodies[0].position.y, copy_bodies[0].position.y)

    def testDeleteSpaceWithObjects(self) -> None:
        s = p.Space()
        b = p.Body(1)
        c = p.Circle(b, 10)
        static_body = s.static_body  # to stop it from GC
        j = p.PinJoint(b, static_body)

        s.add(b, c, j)

        del s

        # needed for pypy
        import gc

        gc.collect()

        self.assertIsNone(b.space)
        self.assertIsNone(c.space)
        self.assertEqual(j.a, b)
        self.assertEqual(j.b.body_type, p.Body.STATIC)

    def test_every_arbiter_survives_a_copy(self) -> None:
        space = settled_pile()
        saved = arbiters(space)
        self.assertGreater(len(saved), 60)
        for method in ["copy", "deepcopy", "pickle"]:
            with self.subTest(method=method):
                self.assertEqual(arbiters(clone(space, method)), saved)

    def test_copied_arbiter_keeps_its_collision_handlers(self) -> None:
        space = make_space()
        handler_types = [(1, 2), (2, 1), (1, None), (2, None)]
        for types in handler_types:
            space.on_collision(*types, separate=record_data, data=types)
        space.step(0.01)

        for method in ["copy", "deepcopy", "pickle"]:
            with self.subTest(method=method):
                restored = clone(space, method)
                # Stepping would refresh the handlers and mask a restore bug.
                restored.remove(next(iter(restored.shapes)))
                self.assertCountEqual(getattr(restored, "observed"), handler_types)

    def test_copied_arbiter_keeps_its_swapped_flag(self) -> None:
        space = settled_pile()
        saved = [arb.swapped for arb in space._get_arbiters()]
        self.assertGreater(len(saved), 60)
        for method in ["copy", "deepcopy", "pickle"]:
            with self.subTest(method=method):
                space_copy = clone(space, method)
                copied = [arb.swapped for arb in space_copy._get_arbiters()]
                self.assertEqual(sorted(copied), sorted(saved))


    def test_separate_when_space_is_collected(self) -> None:

        calls: list[Any] = []

        def separate(arbiter: p.Arbiter, space: p.Space, data: Any) -> None:
            calls.append(data)

        # The number of spaces with a contact that each method creates.

        for _ in range(20):
            space = make_space()
            space.on_collision(1, 2, separate=separate)
            space.step(0.01)
            del space
        # PyPy can need more than one collection to run all finalizers.
        for _ in range(3):
            gc.collect()
        self.assertEqual(len(calls), 0)

    def test_separate_when_copied_space_is_collected(self) -> None:
        calls: list[Any] = []

        def separate(arbiter: p.Arbiter, space: p.Space, data: Any) -> None:
            calls.append(data)

        # The bodies of a copied space can be finalized before its shapes.
        for _ in range(20):
            space = p.Space()
            for x in range(4):
                body = p.Body(1, 1)
                body.position = x * 0.5, 0
                space.add(body, p.Circle(body, 1))
            space.on_collision(0, 0, separate=separate)
            space.step(0.001)
            space = space.copy()
            del space, body
        # PyPy can need more than one collection to run all finalizers.
        for _ in range(3):
            gc.collect()
        self.assertEqual(len(calls), 0)


def f1(*args: Any, **kwargs: Any) -> None:
    pass


def record_data(arbiter: p.Arbiter, space: p.Space, data: Any) -> None:
    getattr(space, "observed").append(data)


def clone(space: p.Space, method: str) -> p.Space:
    if method == "pickle":
        return pickle.loads(pickle.dumps(space))
    if method == "deepcopy":
        return copy.deepcopy(space)
    return space.copy()


def make_space() -> p.Space:
    space = p.Space()
    setattr(space, "observed", [])
    body = p.Body(1, 1)
    shape = p.Circle(body, 1)
    shape.collision_type = 1
    floor = p.Circle(space.static_body, 1)
    floor.collision_type = 2
    space.add(body, shape, floor)
    return space


def settled_pile() -> p.Space:
    """60 boxes settled on a floor: more than 60 cached arbiters."""
    space = p.Space()
    space.gravity = 0, -100
    space.add(p.Segment(space.static_body, (-50, 0), (50, 0), 1))
    for i in range(60):
        body = p.Body(1, p.moment_for_box(1, (4, 4)))
        body.position = -30 + (i % 15) * 4.5, 2 + (i // 15) * 4.2
        space.add(body, p.Poly.create_box(body, (4, 4)))
    for _ in range(60):
        space.step(1 / 60)
    return space


def arbiters(space: p.Space) -> list[dict[str, Any]]:
    """Every cached arbiter as saved, its shapes named by their index in the space."""
    shapes = {shape._shape: shape for shape in space.shapes}
    index = {shape: i for i, shape in enumerate(space.shapes)}
    saved = []
    for _arb in space._get_arbiters():
        d = p.arbiter._arbiter_to_dict(_arb, shapes)
        d["a"], d["b"] = index[d["a"]], index[d["b"]]
        # swapped is set again when the arbiter is re-added to a space, so it
        # is not compared here.
        del d["swapped"]
        saved.append(d)
    return sorted(saved, key=lambda d: (d["a"], d["b"]))
