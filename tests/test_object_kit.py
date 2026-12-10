import hashlib
import unittest

import pytest
import numpy as np

from atelier.checks import object_kit_room as R
from atelier.checks.objects import highlight as HL
from atelier.checks.objects.bottle import pill_bottle
from atelier.checks.objects.camera import Camera, Mesh
from atelier.checks.objects.chair import chair
from atelier.checks.objects.coat_stand import coat_stand
from atelier.checks.objects.geometry import unit
from atelier.checks.objects.highlight import HighlightPath
from atelier.checks.objects.kit import LIGHT, Item, render_items
from atelier.checks.objects.label import wrapped_label
from atelier.checks.objects.radiator import radiator
from atelier.checks.objects.shoe import shoe
from atelier.checks.objects.table import small_table


def digest(scene):
    h = hashlib.md5(scene.ids.tobytes())
    h.update(np.round(scene.want, 5).tobytes())
    h.update(scene.form.tobytes())
    return h.hexdigest()


def part(scene, name):
    return scene.ids == scene.parts[name] if name in scene.parts else np.zeros(scene.ids.shape, bool)


def ymin(item, *names):
    return min(float(m.vertices[:, 1].min()) for m in item.meshes if not names or m.name in names)


def ymax(item, *names):
    return max(float(m.vertices[:, 1].max()) for m in item.meshes if not names or m.name in names)


class EachObject(unittest.TestCase):
    """Every object alone in the neutral room, through the perspective camera."""

    @pytest.mark.slow
    def test_every_object_reproduces_shows_its_parts_and_uses_no_dabs(self):
        for name in R.NAMES:
            with self.subTest(name):
                a = R.object_scene(name, 120, 120)
                b = R.object_scene(name, 120, 120)
                self.assertEqual(digest(a), digest(b))
                self.assertEqual(a.dabs, [])
                items, _, _ = R.single(name)
                meshes = [m.name for it in items for m in it.meshes]
                for mesh in meshes:
                    self.assertTrue(part(a, mesh).any() or mesh.endswith(("_lining", "_buttons", "_pills")), mesh)
                # every solid stands in front of the wall in the depth buffer (painted rims and lights
                # are drawn after the depth pass and keep the depth of what is behind them)
                obj = np.isin(a.ids, [a.parts[m] for m in meshes])
                cam = a.projection.camera
                rays = cam.rays(120, 120)
                wall_depth = (1.6 - cam.eye[2]) / rays[..., 2]       # where each ray would meet the wall
                self.assertTrue((a.projection.depth[obj] < wall_depth[obj]).all())

    def test_coat_hides_the_pole_behind_it_and_stand_stands_on_the_floor(self):
        _, cam, room = R.single("coat_stand")
        bare = render_items(cam, [coat_stand((0, 0, .95), coat=False)], 160, 160, extra=room)
        dressed = render_items(cam, [coat_stand((0, 0, .95))], 160, 160, extra=room)
        hidden = part(bare, "coat_stand") & ~part(dressed, "coat_stand")
        self.assertGreater(hidden.sum(), 20)
        coat = part(dressed, "coat") | part(dressed, "coat_lining") | part(dressed, "coat_buttons")
        self.assertTrue(coat[hidden].all())
        self.assertTrue((dressed.projection.depth[hidden] < bare.projection.depth[hidden]).all())
        item = coat_stand((0, 0, .95))
        self.assertLess(abs(ymin(item, "coat_stand")), .003)
        self.assertLess(ymax(item, "coat", "coat_lining"), item.info["hook"][1] + .03)
        self.assertGreater(ymin(item, "coat", "coat_lining"), .3)

    def test_cloth_lies_over_the_rail_and_hangs_in_front_of_the_back(self):
        _, cam, room = R.single("chair")
        alone = render_items(cam, [chair((0, 0, .9), -16.0, back_h=1.0)], 160, 160, extra=room)
        both = render_items(cam, [R.chair_with_drape()], 160, 160, extra=room)
        hidden = part(alone, "chair") & ~part(both, "chair")
        self.assertGreater(hidden.sum(), 30)
        self.assertTrue((part(both, "drape") | part(both, "strap"))[hidden].all())
        item = R.chair_with_drape()
        rail_y = item.info["rail"][:, 1].max()
        cloth = next(m for m in item.meshes if m.name == "drape").vertices
        self.assertLess(abs(cloth[:, 1].max() - rail_y), .01)
        self.assertGreater(cloth[:, 1].min(), item.info["seat"][:, 1].max())
        self.assertLess(abs(ymin(item, "chair")), .002)

    def test_small_table_top_is_level_at_its_height_and_hides_the_floor(self):
        item = small_table((0, .9), size=(.42, .62, .36))
        self.assertAlmostEqual(ymax(item), .62)
        self.assertAlmostEqual(ymin(item), 0.0)
        cam = Camera((0, 2.0, .3), (0, 0, .9), vfov=40)
        scene = render_items(cam, [item], 120, 120, extra=R.neutral_room())
        xy, depth = cam.project(item.info["top"].mean(0), 120, 120)
        x, y = np.round(xy).astype(int)
        self.assertEqual(scene.ids[y, x], scene.parts["small_table"])
        self.assertAlmostEqual(scene.projection.depth[y, x], depth, places=2)

    def test_radiator_sections_read_as_separate_columns(self):
        item = radiator((-.42, 0, 1.6), .84, (1, 0, 0), (0, 0, -1), n=7, alt=0.0, feet=False, pipe=False)
        cam = Camera((0, .45, .2), (0, .45, 1.6), vfov=50)
        scene = render_items(cam, [item], 200, 160, extra=R.neutral_room(1.6))
        row = scene.want[80, :, 0]
        on = part(scene, "radiator")[80]
        xs = np.flatnonzero(on)
        bright = row[xs] > (row[xs].min() + row[xs].max()) / 2
        runs = np.count_nonzero(np.diff(bright.astype(int)) == 1) + int(bright[0])
        self.assertEqual(runs, 7)

    def test_shoes_rest_on_the_floor_one_upright_one_on_its_side(self):
        up = shoe((0, .9), 38.0)
        tip = shoe((.2, .9), 160.0, tipped=True, flip=True)
        for item in (up, tip):
            self.assertLess(abs(ymin(item)), 1e-3)
        self.assertGreater(ymax(up), .1)
        self.assertLess(ymax(tip), .1)
        self.assertLess(abs(tip.info["axis"][1]), .02)
        heel, toe = up.info["points"][-4:].mean(0), up.info["toe"]
        self.assertGreater(np.linalg.norm(heel - toe), .2)
        scene = R.object_scene("shoes", 160, 160)
        self.assertTrue(part(scene, "shoe_upright_lining").any())


class GlassAndBottle(unittest.TestCase):

    def test_glass_rim_is_one_lit_edge_on_the_light_side(self):
        scene = R.object_scene("glass", 320, 320)
        items, cam, _ = R.single("glass")
        glass = items[1]
        self.assertTrue(scene.projection.pane.any())
        self.assertTrue(part(scene, "glass_drink").any() and part(scene, "glass_rim").any())
        streaks = scene.highlights["glass_rim_light"]
        self.assertTrue(1 <= len(streaks) <= 4)
        centre, _ = cam.project(glass.info["top"], 320, 320)
        lit = np.concatenate([s.xy for s in streaks])
        self.assertLess(lit[:, 0].mean(), centre[0])          # the light comes from -x
        span = lit[:, 0].max() - lit[:, 0].min()
        rim = part(scene, "glass_rim")
        rim_x = np.flatnonzero(rim.any(0))
        self.assertLess(span, .6 * (rim_x.max() - rim_x.min()))   # one edge, not a ring of marks

    def test_bottle_has_base_shoulder_neck_cap_and_pills_as_solids(self):
        item = pill_bottle((0, .3, .95), 8.0)
        names = {m.name for m in item.meshes}
        self.assertEqual(names, {"bottle", "bottle_cap", "bottle_label", "bottle_pills"})
        info = item.info
        body = next(m for m in item.meshes if m.name == "bottle").vertices
        along = (body - info["base"]) @ info["axis"]
        across = np.linalg.norm((body - info["base"]) - along[:, None] * info["axis"], axis=1)
        self.assertGreater(np.sum(np.abs(along) < 1e-9), 10)                 # a flat base
        self.assertLess(across[along > info["neck"]].max(), .7 * info["r"])                # the neck
        cap = next(m for m in item.meshes if m.name == "bottle_cap").vertices
        cap_across = np.linalg.norm((cap - info["base"]) - ((cap - info["base"]) @ info["axis"])[:, None] * info["axis"], axis=1)
        self.assertLess(cap_across.max(), info["r"])
        self.assertGreater(cap_across.max() - np.percentile(cap_across, 30), .0003)  # fluted, not a plain tube
        pills = next(m for m in item.meshes if m.name == "bottle_pills").vertices
        self.assertAlmostEqual(pills[:, 1].min(), .3)
        self.assertLess(np.ptp(pills[:, 1]), .015)
        self.assertAlmostEqual(body[:, 1].min(), .3, places=3)
        scene = R.object_scene("bottle", 200, 200)
        for name in ("bottle", "bottle_cap", "bottle_label", "bottle_pills", "bottle_light"):
            self.assertTrue(part(scene, name).any(), name)


class HighlightPaths(unittest.TestCase):

    def rim(self, n=360):
        th = np.linspace(0, 2 * np.pi, n)
        radial = np.stack([np.cos(th), 0 * th, np.sin(th)], -1)
        return HighlightPath("rim", (0, .1, 1) + .04 * radial, unit(radial + .45 * np.array([0, 1.0, 0])), shine=8)

    def test_strength_fades_to_zero_on_the_shadow_side(self):
        path = self.rim()
        eye = np.array([0, .4, .5])
        s = HL.strength(path, eye, LIGHT)
        facing = path.normals @ unit(np.array(LIGHT))
        self.assertGreater(s.max(), .3)
        self.assertTrue(np.all(s[facing <= 0] == 0))
        self.assertTrue(np.all(s[(facing > 0) & (facing < .05)] < .05 * s.max()))
        self.assertGreater(np.mean(s == 0), .3)

    def test_streaks_are_broken_tapered_and_never_even(self):
        xy = np.stack([np.linspace(10, 330, 400), np.linspace(40, 60, 400)], -1)
        counts, uneven = set(), 0
        for seed in range(12):
            streaks = HL.layout(xy, np.full(400, .8), np.full(400, 2.5), np.random.default_rng(seed))
            counts.add(len(streaks))
            lengths = [np.sum(np.linalg.norm(np.diff(s.xy, axis=0), axis=1)) for s in streaks]
            starts = [s.xy[0, 0] for s in streaks]
            gaps = np.diff(starts) - np.array(lengths[:-1]) if len(streaks) > 1 else []
            if len(streaks) > 1 and max(lengths) / min(lengths) > 1.15:
                uneven += 1
            if len(gaps) > 1:
                self.assertGreater(np.ptp(gaps), .1 * np.mean(gaps))
            for s in streaks:
                crisp, lost = (0, -1) if s.crisp_first else (-1, 0)
                self.assertGreater(s.half.max() / s.half.min(), 2.5)
                self.assertGreater(s.half[crisp], .3 * s.half.max())
                self.assertLess(s.half[lost], .2 * s.half.max())
                self.assertLess(s.alpha[lost], .35 * s.alpha[crisp])
        self.assertGreater(len(counts), 1)
        self.assertGreater(uneven, 3)

    def test_streak_ends_are_cut_across_not_rounded(self):
        xy = np.stack([np.linspace(20, 80, 100), np.full(100, 30.0)], -1)
        st = HL.Streak(xy, np.full(100, 4.0), np.full(100, .9), True)
        win, cov, _ = HL.coverage(st, (60, 100))
        full = np.zeros((60, 100))
        full[win] = cov
        self.assertGreater(full[30, 21], .8)
        self.assertEqual(full[30, 18], 0)          # a capsule would still cover 2 px past its end
        self.assertEqual(full[32, 18], 0)

    def test_hidden_points_give_no_light(self):
        cam = Camera((0, .3, -.6), (0, .1, 1), vfov=40)
        path = self.rim()
        wall = Mesh("screen", [(-.3, 0, .5), (-.3, .4, .5), (.3, .4, .5), (.3, 0, .5)], [(0, 1, 2), (0, 2, 3)], (.5, .5, .5))
        open_ = render_items(cam, [Item(highlights=[path])], 120, 90, extra=R.neutral_room(2.0))
        shut = render_items(cam, [Item(highlights=[self.rim()])], 120, 90, extra=R.neutral_room(2.0) + [wall])
        self.assertTrue(open_.highlights["rim"])
        self.assertEqual(shut.highlights["rim"], [])
        self.assertNotIn("rim", shut.parts)


class WrappedLabel(unittest.TestCase):

    def test_label_follows_the_cylinder(self):
        base, axis, r = np.array([.1, .3, 1.0]), unit(np.array([1.0, 0, .2])), .02
        mesh = wrapped_label("label", base, axis, r, .01, .05, -2.0, 2.2, (.9, .9, .85), ref=(0, 1, 0), lift=0)
        rel = mesh.vertices - base
        along = rel @ axis
        across = np.linalg.norm(rel - along[:, None] * axis, axis=1)
        np.testing.assert_allclose(across, r, atol=1e-12)
        self.assertAlmostEqual(along.min(), .01)
        self.assertAlmostEqual(along.max(), .05)
        normals_out = np.einsum("ij,ij->i", mesh.normals, (mesh.vertices[mesh.triangles].mean(1) - base)
                                - ((mesh.vertices[mesh.triangles].mean(1) - base) @ axis)[:, None] * axis)
        self.assertTrue((normals_out > 0).all())

    @pytest.mark.slow
    def test_label_has_square_ends_and_takes_the_light(self):
        scene = R.object_scene("bottle", 320, 320)
        items, cam, _ = R.single("bottle")
        info = items[1].info["label"]
        label = part(scene, "bottle_label")
        ys, xs = np.nonzero(label)
        p0, _ = cam.project(info["base"] + info["axis"] * info["h"][0], 320, 320)
        p1, _ = cam.project(info["base"] + info["axis"] * info["h"][1], 320, 320)
        d = (p1 - p0) / np.linalg.norm(p1 - p0)
        u = (np.stack([xs, ys], -1) - p0) @ d
        v = (np.stack([xs, ys], -1) - p0) @ np.array([-d[1], d[0]])
        lo, hi = u.min(), u.max()

        def width(f):
            sel = np.abs(u - (lo + f * (hi - lo))) < 1.0
            return np.ptp(v[sel])
        mid = width(.5)
        self.assertGreater(width(.04), .9 * mid)
        self.assertGreater(width(.96), .9 * mid)
        L = scene.want[..., 0][label]
        top = v < np.percentile(v, 25)
        bottom = v > np.percentile(v, 75)
        self.assertGreater(abs(L[top].mean() - L[bottom].mean()), 4)


if __name__ == "__main__":
    unittest.main()
