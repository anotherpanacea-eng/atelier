import unittest

import pytest
import numpy as np

from atelier.checks.object_kit_room import neutral_room
from atelier.checks.objects import palette as P
from atelier.checks.objects.camera import Camera
from atelier.checks.objects.chair import chair
from atelier.checks.objects.cloth import PartNames, button, cloth, grid_normals
from atelier.checks.objects.geometry import Parts
from atelier.checks.objects.glove import glove
from atelier.checks.objects.kit import render_items
from atelier.checks.objects.shirt import _Frame, shirt_on_chair
from atelier.checks.objects.slip import slip

CHAIR = chair((0.0, 0.0, .9), -20.0, back_h=1.0)


def mesh(item, name):
    return next(m for m in item.meshes if m.name == name)


def covered(m, p):
    """Does any triangle of mesh m, seen from above, cover the floor point p?"""
    t = m.vertices[m.triangles][:, :, [0, 2]]
    q = np.asarray(p, dtype=float)[[0, 2]]

    def cross(o, a, b):
        return (a[:, 0] - o[:, 0]) * (b[1] - o[:, 1]) - (a[:, 1] - o[:, 1]) * (b[0] - o[:, 0])

    d1, d2, d3 = cross(t[:, 0], t[:, 1], q), cross(t[:, 1], t[:, 2], q), cross(t[:, 2], t[:, 0], q)
    return bool((((d1 >= 0) & (d2 >= 0) & (d3 >= 0)) | ((d1 <= 0) & (d2 <= 0) & (d3 <= 0))).any())


def visible(scene, name):
    return int((scene.ids == scene.parts[name]).sum()) if name in scene.parts else 0


class Cloth(unittest.TestCase):
    def test_part_names_are_never_prefixes_of_each_other(self):
        names = PartNames("shirt").all()
        self.assertEqual(len(set(names)), len(names))
        for a in names:
            for b in names:
                if a != b:
                    self.assertFalse(b.startswith(a), (a, b))

    def test_two_faces_go_to_two_parts_and_inside_out_swaps_them(self):
        u, v = np.meshgrid(np.linspace(0, .1, 5), np.linspace(0, .1, 5))
        grid = np.stack([u, v, np.zeros_like(u)], -1)            # right side faces +z
        for inside_out, sign in ((False, 1.0), (True, -1.0)):
            outer, inner = Parts(), Parts()
            cloth(outer, inner, grid, (.8, .2, .2), (.2, .2, .8), thickness=.001, inside_out=inside_out)
            a, b = outer.mesh("a"), inner.mesh("b")
            self.assertTrue(np.all(np.sign(a.normals[:, 2]) == sign))
            self.assertTrue(np.all(np.sign(b.normals[:, 2]) == -sign))
            self.assertAlmostEqual(float(b.vertices[:, 2].mean()), -sign * .001)

    def test_button_sits_in_the_cloth(self):
        parts = Parts()
        top = button(parts, (0, 0, 0), (0, 0, 1), (.9, .9, .9), sink=.0008)
        m = parts.mesh("b")
        self.assertLess(m.vertices[:, 2].min(), 0.0)           # its underside is below the surface
        self.assertGreater(top[2], 0.0)
        self.assertLess(np.linalg.norm(m.vertices[:, :2], axis=1).max(), .0056)

    def test_grid_normals_follow_the_grid(self):
        u, v = np.meshgrid(np.linspace(0, 1, 4), np.linspace(0, 1, 3))
        n = grid_normals(np.stack([u, v, 0 * u], -1))
        self.assertTrue(np.allclose(n, (0, 0, 1)))


class Shirt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shirt = shirt_on_chair(CHAIR, step=.02)

    def test_reproduces_and_has_every_part(self):
        again = shirt_on_chair(CHAIR, step=.02)
        names = [m.name for m in self.shirt.meshes]
        self.assertEqual(names, ["shirt_body", "shirt_lining", "shirt_collar", "shirt_cuff", "shirt_button"])
        for a, b in zip(self.shirt.meshes, again.meshes):
            self.assertTrue(np.array_equal(a.vertices, b.vertices))
        self.assertEqual(len(self.shirt.info["buttons"]), 6)
        self.assertEqual(len(self.shirt.info["cuffs"]), 2)

    def test_hangs_over_the_rail_without_entering_it_and_rests_above_the_seat(self):
        F = _Frame(CHAIR)
        for name in ("shirt_body", "shirt_lining", "shirt_collar"):
            m = mesh(self.shirt, name)
            tri = m.vertices[m.triangles]
            # vertices, edge midpoints and centres: the faces themselves must stay out of the rail
            pts = np.concatenate([m.vertices, (tri + np.roll(tri, 1, axis=1)).reshape(-1, 3) / 2, tri.mean(1)])
            p = F.local(pts)
            in_rail = (np.abs(p[:, 0]) < F.half_w) & (p[:, 1] < -.001) & (p[:, 1] > -.07) & (np.abs(p[:, 2]) < .0125)
            self.assertFalse(in_rail.any(), name)
            over_seat = (np.abs(p[:, 0]) < F.seat_half - .02) & (p[:, 2] < F.back_z(p[:, 1]))
            self.assertGreater(p[over_seat, 1].min(), F.seat_y, name)
        top = F.local(mesh(self.shirt, "shirt_body").vertices)[:, 1].max()
        self.assertLess(abs(top), .03)                           # the yoke lies on the rail

    def test_front_clears_the_leaning_back_and_buttons_are_on_the_front(self):
        F = _Frame(CHAIR)
        p = F.local(mesh(self.shirt, "shirt_body").vertices)
        front = (p[:, 2] < 0) & (p[:, 1] < -.08) & (p[:, 1] > F.seat_y + .05) & (np.abs(p[:, 0]) < F.half_w)
        self.assertTrue(front.any())
        self.assertTrue((p[front, 2] < F.back_z(p[front, 1]) - .017).all())
        b = F.local(self.shirt.info["buttons"])
        self.assertTrue((b[:, 2] < 0).all())
        self.assertTrue((np.diff(b[:, 1]) < 0).all())           # down the placket, top to bottom

    @pytest.mark.slow
    def test_inside_out_sleeve_shows_the_lining(self):
        cam = Camera((-.5, 1.18, -.62), (0, .7, .92), vfov=44)
        room = neutral_room()
        plain = render_items(cam, [CHAIR, shirt_on_chair(CHAIR, step=.02, inside_out_sleeve=None)], 90, 90,
                             extra=room)
        turned = render_items(cam, [CHAIR, self.shirt], 90, 90, extra=room)
        self.assertGreater(visible(turned, "shirt_lining"), visible(plain, "shirt_lining") + 40)
        self.assertGreater(visible(plain, "shirt_body"), visible(turned, "shirt_body"))
        self.assertGreater(visible(turned, "shirt_collar"), 0)

    @pytest.mark.slow
    def test_empty_shirt_drops_at_the_shoulders_and_its_sleeves_hang_plumb(self):
        F = _Frame(CHAIR)
        p = F.local(mesh(self.shirt, "shirt_body").vertices)
        past = np.abs(p[:, 0]) > F.half_w + .04
        self.assertTrue(past.any())
        fine = shirt_on_chair(CHAIR, step=.006)
        for name in ("shirt_body", "shirt_lining"):              # no face point inside either back post
            m = mesh(fine, name)
            tri = m.vertices[m.triangles]
            q = F.local(np.concatenate([m.vertices, tri.mean(1)]))
            in_post = ((np.abs(np.abs(q[:, 0]) - (F.half_w - .0175)) < .0175) & (q[:, 1] < .015)
                       & (q[:, 1] > F.seat_y) & (np.abs(q[:, 2] - F.back_z(q[:, 1])) < .0175))
            self.assertFalse(in_post.any(), name)
        for width in (.7, .8):                                  # wide shirts still hang above the floor
            wide = shirt_on_chair(CHAIR, step=.025, width=width)
            self.assertGreater(min(m.vertices[:, 1].min() for m in wide.meshes), .05)
        self.assertLess(p[past, 1].max(), -.03)              # nothing holds the shoulders up
        self.assertEqual(len(self.shirt.info["sleeves"]), 2)
        for line in self.shirt.info["sleeves"]:
            q = F.local(line)
            low = q[q[:, 1] < q[0, 1] - .15]
            self.assertGreater(q[0, 1] - q[:, 1].min(), .3)
            self.assertLess(np.ptp(low[:, 0]), .03)              # straight down, not along an arm
            self.assertLess(np.ptp(low[:, 2]), .03)
            self.assertTrue((np.abs(low[:, 0]) > F.half_w + .03).all())     # beside the chair, not on it

    @pytest.mark.slow
    def test_turned_sleeve_shows_a_folded_cuff_and_a_darker_raw_edge(self):
        cuff = mesh(self.shirt, "shirt_cuff").vertices
        turned_end = self.shirt.info["cuffs"][0]
        self.assertTrue((np.linalg.norm(cuff - turned_end, axis=1) < .08).any())
        lum = mesh(self.shirt, "shirt_lining").color @ (.2126, .7152, .0722)
        ratio = lum / lum.max()
        self.assertTrue((np.abs(ratio - .74) < .01).any())          # the raw edge of the seam allowance
        self.assertTrue((np.abs(ratio - .62) < .01).any())          # the stitch line beside it
        for side in ("left", "right"):                               # the raw edge is the free edge
            s = shirt_on_chair(CHAIR, step=.02, inside_out_sleeve=side)
            m = mesh(s, "shirt_lining")
            r = (m.color @ (.2126, .7152, .0722)) / (m.color @ (.2126, .7152, .0722)).max()
            raw = m.vertices[m.triangles[np.abs(r - .74) < .01]].mean(1)
            under = m.vertices[m.triangles[np.abs(r - .9) < .01]].mean(1)
            thread = m.vertices[m.triangles[np.abs(r - .62) < .01]].mean(1)
            # the raw edge lies farther from the stitch line than the rest of the allowance
            d_raw = np.linalg.norm(raw[:, None] - thread[None], axis=-1).min(1).mean()
            d_under = np.linalg.norm(under[:, None] - thread[None], axis=-1).min(1).mean()
            self.assertGreater(d_raw, d_under, side)
        plain = shirt_on_chair(CHAIR, step=.02, inside_out_sleeve=None)
        lum = mesh(plain, "shirt_lining").color @ (.2126, .7152, .0722)
        self.assertGreater(lum.min(), .95 * lum.max())

    def test_rejects_bad_arguments(self):
        with self.assertRaises(ValueError):
            shirt_on_chair(CHAIR, inside_out_sleeve="both")
        with self.assertRaises(ValueError):
            shirt_on_chair(CHAIR, width=2.0)
        with self.assertRaises(ValueError):
            shirt_on_chair(CHAIR, width=.4)                     # too narrow to close round this chair


class Glove(unittest.TestCase):
    @pytest.mark.slow
    def test_lies_on_the_floor_and_turning_shows_the_lining(self):
        cam = Camera((.0, .34, .6), (.035, 0, .93), vfov=36)
        counts = {}
        for turned in (0.0, .5):
            g = glove((0.0, 0.0, .9), 20.0, turned=turned, step=.008)
            low = min(m.vertices[:, 1].min() for m in g.meshes)
            self.assertGreater(low, -.008)
            self.assertLess(low, .002)
            self.assertLess(max(m.vertices[:, 1].max() for m in g.meshes), .05)
            scene = render_items(cam, [g], 80, 80, extra=neutral_room())
            counts[turned] = visible(scene, "glove_lining")
            self.assertGreater(visible(scene, "glove_body"), 100)
        self.assertGreater(counts[.5], counts[0.0] + 60)

    def test_turned_edge_moves_toward_the_fingers(self):
        a = glove(turned=.2, step=.008).info["edge"].mean(0)[0]
        b = glove(turned=.8, step=.008).info["edge"].mean(0)[0]
        self.assertGreater(b, a + .03)

    def test_button_turns_under_and_bad_arguments(self):
        names = [m.name for m in glove(turned=0.0, step=.008).meshes]
        self.assertIn("glove_button", names)
        names = [m.name for m in glove(turned=.9, step=.008).meshes]
        self.assertNotIn("glove_button", names)
        with self.assertRaises(ValueError):
            glove(turned=1.5)
        with self.assertRaises(ValueError):
            glove(hand="middle")


class Slip(unittest.TestCase):
    def test_lies_on_the_floor_with_two_straps_and_sheen(self):
        s = slip(step=.02)
        self.assertEqual([m.name for m in s.meshes], ["slip_body", "slip_lining", "slip_strap"])
        for m in s.meshes:
            self.assertGreater(m.vertices[:, 1].min(), -1e-6)
            self.assertLess(m.vertices[:, 1].max(), .07)
        self.assertEqual(len(s.info["straps"]), 2)
        self.assertIsNone(s.info["break"])
        self.assertTrue(s.highlights)
        self.assertTrue(all(h.name.startswith("slip_body") for h in s.highlights))

    @pytest.mark.slow
    def test_a_broken_strap_leaves_a_gap_between_frayed_ends(self):
        whole = mesh(slip(step=.02), "slip_strap")
        for gap in (.008, .02):
            s = slip(step=.02, strap_break=.4, gap=gap, fray=5)
            a, b = s.info["break"]
            self.assertAlmostEqual(float(np.linalg.norm(a - b)), gap, delta=gap * .35)
            broken = mesh(s, "slip_strap")
            self.assertGreater(len(broken.triangles), len(whole.triangles))   # the loose threads
            # no triangle of the strap, loose threads included, covers the middle of the gap
            probes = [a + (b - a) * q for q in np.linspace(.4, .6, 5)]
            self.assertFalse(any(covered(broken, p) for p in probes))
        whole_s = slip(step=.02)
        a, b = slip(step=.02, strap_break=.4, gap=.02).info["break"]
        self.assertTrue(any(covered(mesh(whole_s, "slip_strap"), a + (b - a) * q) for q in np.linspace(.4, .6, 5)))
        for at in (.01, .99):                                   # breaks near either end keep the whole gap
            a, b = slip(step=.005, strap_break=at, gap=.012).info["break"]
            self.assertAlmostEqual(float(np.linalg.norm(a - b)), .012, delta=.004)
        with self.assertRaises(ValueError):
            slip(strap_break=1.2)


class OnePartAccent(unittest.TestCase):
    @pytest.mark.slow
    def test_one_part_takes_the_accent_and_keeps_its_hue(self):
        g = glove((0.0, 0.0, .9), 20.0, turned=0.0, step=.008)
        pal = P.NEUTRAL.with_accent(P.RED)
        items = P.neutralize([g], pal, accent="glove_cuff")
        for m in items[0].meshes:
            lab = P.rgb2lab(m.color)
            chroma = np.hypot(lab[:, 1], lab[:, 2])
            if m.name == "glove_cuff":
                self.assertTrue((chroma > 20).all())
            else:
                self.assertTrue((chroma < 1).all(), m.name)
        cam = Camera((-.15, .3, .75), (.0, 0, .9), vfov=34)
        room = P.neutralize(neutral_room(), pal, room={"floor": "floor", "wall": "wall"})
        red = P.rgb2lab(np.array(P.RED))
        target = float((np.degrees(np.arctan2(red[2], red[1])) + 120.0) % 360)   # far from the accent's own hue
        scene = render_items(cam, items, 100, 100, extra=room, hue_lock={"glove_cuff": {"hue": float(target)}})
        cuff = P.part_mask(scene, "glove_cuff")
        self.assertGreater(cuff.sum(), 10)
        lab = scene.want
        chroma = np.hypot(lab[..., 1], lab[..., 2])
        hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1]))
        self.assertTrue((chroma[cuff] > 15).all())
        self.assertLess(np.abs((hue[cuff] - target + 180) % 360 - 180).max(), 3.0)
        self.assertLess(chroma[~cuff].max(), 1.0)                # everything else stays grey


if __name__ == "__main__":
    unittest.main()
