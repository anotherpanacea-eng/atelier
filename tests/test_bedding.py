import hashlib
import unittest

import pytest
import numpy as np

from atelier.checks.objects.bedding import Body, Crease, Pillow, _crease_field, bed
from atelier.checks.objects.camera import Camera, Mesh
from atelier.checks.objects.kit import render_items
from atelier.checks.objects.lighting import Lamp
from atelier.checks.objects.room import floor, wall
from atelier.checks.objects.softshade import soft_render, vertex_normals

RES = .04


def mesh(item, suffix, name="bed"):
    return next(m for m in item.meshes if m.name == f"{name}_{suffix}")


def height_at(m, x, z, r=.03):
    """Highest vertex of a mesh within r of bed point (x, z) (bed at the origin, yaw 0)."""
    v = m.vertices
    near = np.hypot(v[:, 0] - x, v[:, 2] - z) < r
    return float(v[near, 1].max())


def digest(scene):
    h = hashlib.md5(scene.ids.tobytes())
    h.update(np.round(scene.want, 5).tobytes())
    return h.hexdigest()


class Shape(unittest.TestCase):
    def test_deterministic(self):
        a = bed(res=RES, use=(1, .3), turn=(.5, 0), hollows=[Body(x=-.35)], seed=9)
        b = bed(res=RES, use=(1, .3), turn=(.5, 0), hollows=[Body(x=-.35)], seed=9)
        for m, n in zip(a.meshes, b.meshes):
            self.assertEqual(m.name, n.name)
            np.testing.assert_array_equal(m.vertices, n.vertices)

    def test_meshes_and_normals(self):
        item = bed(res=RES, sleepers=[Body(x=.35)])
        names = [m.name for m in item.meshes]
        for want in ("bed_mattress", "bed_cover", "bed_cover_hem", "bed_frame", "bed_pillow_0",
                     "bed_pillow_1", "bed_head_0"):
            self.assertIn(want, names)
        for m in item.meshes:
            vn = getattr(m, "vertex_normals", None)
            if vn is None:
                continue
            self.assertEqual(vn.shape, m.vertices.shape)
            face = m.normals
            corner = vn[m.triangles].mean(1)
            # interpolated normals keep to the side of their faces
            self.assertGreater(np.mean(np.einsum("ij,ij->i", face, corner) > 0), .97, m.name)

    def test_tucked_covers_stop_under_the_mattress_and_loose_ones_hang(self):
        tucked = mesh(bed(res=RES, tuck=(True, True)), "cover")
        loose = mesh(bed(res=RES, tuck=(False, False), drop=.3), "cover")
        top = .56
        self.assertGreater(tucked.vertices[:, 1].min(), top - .22 - .03)
        self.assertLess(loose.vertices[:, 1].min(), top - .28)
        # a loose cover stands off the mattress side further than a tucked one
        self.assertGreater(np.abs(loose.vertices[:, 0]).max(), np.abs(tucked.vertices[:, 0]).max() + .01)

    def test_a_hollow_lowers_the_mattress_under_the_body_only(self):
        plain = mesh(bed(res=RES, cover="blanket"), "mattress")
        dented = mesh(bed(res=RES, cover="blanket", hollows=[Body(x=-.36)]), "mattress")
        under = (-.36, .24 + .71)              # the hip bowl, the deepest part
        away = (.4, .24 + .5)
        self.assertLess(height_at(dented, *under), height_at(plain, *under) - .02)
        self.assertAlmostEqual(height_at(dented, *away), height_at(plain, *away), delta=.004)

    def test_a_hollow_has_shoulder_and_hip_bowls_joined_by_a_shallower_plane(self):
        plain = mesh(bed(res=.02, cover="blanket"), "mattress")
        dented = mesh(bed(res=.02, cover="blanket", hollows=[Body(x=-.36, head_z=.24)]), "mattress")

        def sink(z):
            return height_at(plain, -.36, z, .025) - height_at(dented, -.36, z, .025)

        shoulder, waist, hip = sink(.24 + .19 + .25 * .3), sink(.24 + .56), sink(.24 + .62 + .2 * .45)
        self.assertGreater(hip, shoulder + .002)
        self.assertGreater(shoulder, waist * 1.6)
        self.assertGreater(waist, .004)

    def test_a_sleeper_raises_the_cover(self):
        plain = mesh(bed(res=RES), "cover")
        sleeping = mesh(bed(res=RES, sleepers=[Body(x=.35, pose="side")]), "cover")
        self.assertGreater(height_at(sleeping, .35, .24 + .7), height_at(plain, .35, .24 + .7) + .15)

    def test_turning_back_bares_the_sheet_on_that_half_only(self):
        turned = mesh(bed(res=RES, turn=(.7, 0), diagonal=0), "cover")
        v = turned.vertices
        left_head = (v[:, 0] < -.2) & (v[:, 0] > -.6) & (v[:, 2] > .55) & (v[:, 2] < .9)
        right_head = (v[:, 0] > .2) & (v[:, 0] < .6) & (v[:, 2] > .55) & (v[:, 2] < .9)
        self.assertFalse(left_head.any())
        self.assertTrue(right_head.any())
        # the flap lies on top, doubled: higher than the made half's cover
        left_flap = (v[:, 0] < -.2) & (v[:, 0] > -.6) & (v[:, 2] > 1.3) & (v[:, 2] < 1.6)
        right_same = (v[:, 0] > .2) & (v[:, 0] < .6) & (v[:, 2] > 1.3) & (v[:, 2] < 1.6)
        self.assertGreater(v[left_flap, 1].mean(), v[right_same, 1].mean() + .025)

    def test_zero_turn_is_the_made_cover(self):
        a = mesh(bed(res=RES, turn=(0, 0)), "cover")
        b = mesh(bed(res=RES), "cover")
        np.testing.assert_array_equal(a.vertices, b.vertices)

    def test_a_dented_pillow_is_lower_at_the_dent(self):
        plump = bed(res=RES, pillows=[Pillow(0.0)], width=1.0)
        dented = bed(res=RES, pillows=[Pillow(0.0, dent=(0, 0, .07, .12))], width=1.0)
        p0, p1 = mesh(plump, "pillow_0"), mesh(dented, "pillow_0")
        self.assertLess(height_at(p1, 0, .25), height_at(p0, 0, .25) - .05)

    def test_a_body_dents_the_pillow_under_its_head(self):
        item = bed(res=RES, hollows=[Body(x=-.375, head_z=.25)])
        plain = bed(res=RES)
        self.assertLess(height_at(mesh(item, "pillow_0"), -.375, .25),
                        height_at(mesh(plain, "pillow_0"), -.375, .25) - .03)
        self.assertAlmostEqual(height_at(mesh(item, "pillow_1"), .375, .25),
                               height_at(mesh(plain, "pillow_1"), .375, .25), delta=1e-9)

    def test_crease_ridge_has_soft_valleys(self):
        x = np.linspace(-.1, .1, 201)
        z = np.full_like(x, .5)
        f = _crease_field(x, z, [Crease((0, 0), (0, 1), width=.02, height=.01, fade="both")])
        self.assertAlmostEqual(f.max(), .01, delta=1e-3)
        self.assertLess(f.min(), -.001)

    def test_pillow_top_and_bottom_meet_at_the_seam(self):
        p = mesh(bed(res=RES, pillows=[Pillow(0.0)], width=1.0), "pillow_0")
        v = p.vertices
        half = len(v) // 2
        top, bottom = v[:half], v[half:]
        # the highest point of the bottom surface's rim is level with the top surface's rim
        ring_t = top[np.abs(top[:, 0]) > .3]
        ring_b = bottom[np.abs(bottom[:, 0]) > .3]
        self.assertLess(abs(ring_t[:, 1].min() - ring_b[:, 1].max()), .01)

    def test_two_beds_keep_their_own_names(self):
        a = bed(res=RES, name="left")
        self.assertTrue(all(m.name.startswith("left_") for m in a.meshes))

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            bed(cover="quilt")
        with self.assertRaises(ValueError):
            Body(pose="front")
        with self.assertRaises(ValueError):
            bed(width=-1)
        with self.assertRaises(ValueError):
            bed(top=0)

    def test_equal_turns_fold_straight_across(self):
        v = mesh(bed(res=RES, turn=(.7, .7), diagonal=0, pillows=[]), "cover").vertices
        for x in (-.4, 0.0, .4):
            near = (np.abs(v[:, 0] - x) < .03) & (v[:, 2] < 1.0)
            self.assertFalse(near.any(), x)

    def test_corner_normals_never_point_through_their_faces(self):
        m = mesh(bed(res=RES, turn=(.7, .7), diagonal=0), "cover")
        corner = m.vertex_normals[m.triangles]
        dots = np.einsum("tkj,tj->tk", corner, m.normals)
        self.assertGreaterEqual(dots.min(), .19)


class SoftShade(unittest.TestCase):
    def setUp(self):
        self.cam = Camera((.6, 1.4, -1.2), (0, .5, 1.0), vfov=48)
        self.room = [floor(), wall(z=2.4)]
        self.lamp = Lamp((-1.0, .9, .4), power=.5, samples=2)

    def test_nothing_soft_is_render_items(self):
        a = render_items(self.cam, [], 64, 48, extra=self.room, lamps=[self.lamp], ambient=.1, key=0)
        b = soft_render(self.cam, [], 64, 48, extra=self.room, lamps=[self.lamp], ambient=.1, key=0)
        self.assertEqual(digest(a), digest(b))

    @pytest.mark.slow
    def test_soft_cloth_is_smoother_and_leaves_the_rest(self):
        item = bed((0, 0, 2.6), 180, res=.03, use=(1, 1), hollows=[Body(x=-.36)])
        kw = dict(extra=self.room, lamps=[self.lamp], ambient=.1, key=0)
        hard = render_items(self.cam, [item], 120, 90, **kw)
        soft = soft_render(self.cam, [item], 120, 90, **kw)
        np.testing.assert_array_equal(hard.ids, soft.ids)
        cloth = np.isin(soft.ids, [soft.parts["bed_cover"]])
        rest = ~np.isin(soft.ids, [soft.parts[m.name] for m in item.meshes
                                   if getattr(m, "vertex_normals", None) is not None])
        np.testing.assert_array_equal(hard.want[rest], soft.want[rest])

        def rough(s):
            L = s.want[..., 0]
            inner = cloth[1:-1, 1:-1] & cloth[:-2, 1:-1] & cloth[2:, 1:-1] & cloth[1:-1, :-2] & cloth[1:-1, 2:]
            d2 = np.abs(L[:-2, 1:-1] + L[2:, 1:-1] + L[1:-1, :-2] + L[1:-1, 2:] - 4 * L[1:-1, 1:-1])
            return d2[inner].mean()

        self.assertLess(rough(soft), rough(hard))

    @pytest.mark.slow
    def test_soft_render_matches_a_full_shadow_test(self):
        # read-back of the lamp's visibility (one shadowed lamp, no key) equals a fresh shadow test
        item = bed((0, 0, 2.6), 180, res=.05, hollows=[Body(x=-.36)])
        kw = dict(extra=self.room, ambient=.1, key=0)
        one = soft_render(self.cam, [item], 60, 45, lamps=[self.lamp], soften=0, **kw)
        from atelier.checks.objects import softshade
        scene = render_items(self.cam, [item], 60, 45, lamps=[self.lamp], **kw)
        softshade.reshade(scene, self.cam, list(self.room) + item.meshes, lamps=[self.lamp], ambient=.1,
                          key=0, soften=0, readback=False)
        np.testing.assert_allclose(one.want, scene.want, atol=.5)

    @pytest.mark.slow
    def test_generators_and_lamps_that_ignore_everything(self):
        item = bed((0, 0, 2.6), 180, res=.06)
        lamp = Lamp((-1.0, .9, .4), power=.5, samples=1, ignore=tuple(m.name for m in item.meshes) + ("floor", "wall"))
        a = soft_render(self.cam, iter([item]), 40, 30, extra=iter(self.room), lamps=[lamp], ambient=.1, key=.2)
        b = soft_render(self.cam, [item], 40, 30, extra=self.room, lamps=[lamp], ambient=.1, key=.2)
        self.assertEqual(digest(a), digest(b))

    def test_vertex_normals_weld_a_smooth_tube(self):
        from atelier.checks.objects.geometry import Parts, tube
        parts = Parts()
        tube(parts, [(0, 0, 0), (0, 1, 0)], .1, (.5, .5, .5), n=12)
        m = parts.mesh("t")
        vn = vertex_normals(m.vertices, m.triangles, None)
        radial = m.vertices.copy()
        radial[:, 1] = 0
        radial /= np.linalg.norm(radial, axis=1, keepdims=True)
        self.assertGreater(np.einsum("ij,ij->i", vn, radial).min(), .99)


if __name__ == "__main__":
    unittest.main()
