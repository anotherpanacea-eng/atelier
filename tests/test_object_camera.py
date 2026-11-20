import unittest

import numpy as np

from atelier.checks.object_room import CAMERA, SECOND_CAMERA, room_meshes
from atelier.hands.pastel import lab2rgb
from atelier.checks.objects import room
from atelier.checks.objects.camera import Camera, Mesh, Pane, _linear, _srgb, render_scene


def quad(name, z, x0, x1, y0, y1, color=(.75,.65,.5)):
    return Mesh(name, [(x0,y0,z),(x0,y1,z),(x1,y1,z),(x1,y0,z)], [(0,1,2),(0,2,3)], color)


class CameraTests(unittest.TestCase):
    def setUp(self):
        self.cam = Camera((0,0,0), (0,0,1), vfov=90, near=.05)

    def test_projection_respects_pixels_and_axes(self):
        xy, depth = self.cam.project([(0,0,2),(1,0,2),(0,1,2),(0,0,.05)], 65, 65)
        np.testing.assert_allclose(xy[:3], [(32,32),(48.25,32),(32,15.75)])
        np.testing.assert_allclose(depth, [2,2,2,.05])
        self.assertTrue(np.isnan(xy[3]).all())

        for camera in (self.cam, CAMERA, SECOND_CAMERA):
            rays = camera.rays(65, 71)
            xs, ys = np.array([1,22,64]), np.array([2,35,67])
            pts = camera.eye + rays[ys,xs] * np.array([2.,3.,5.])[:,None]
            pixels, z = camera.project(pts, 65, 71)
            np.testing.assert_allclose(pixels, np.stack((xs,ys), axis=1), atol=1e-10)
            np.testing.assert_allclose(z, [2,3,5])
        with self.assertRaises(ValueError):
            Camera((0,0,0), (0,1,0))

    def test_depth_ties_near_cutoff_and_straddling(self):
        too_near = quad("near", .01, -.1,.1,-.1,.1)
        back = quad("back", 2, -1,1,-1,1)
        tied = quad("tied", 2, -1,1,-1,1)
        straddle = Mesh("straddle", [(-.2,-.4,.02),(-.7,-.4,1),(-.2,.6,1)], [(0,1,2)], [1,0,0])
        scene = render_scene(self.cam, [too_near, back, tied, straddle], 65, 65)
        self.assertEqual(scene.ids[32,32], scene.parts["back"])
        self.assertEqual(scene.projection.depth[32,32], 2)
        self.assertFalse((scene.ids == scene.parts["near"]).any())
        self.assertFalse((scene.ids == scene.parts["tied"]).any())
        actual = scene.projection.depth[scene.ids == scene.parts["straddle"]]
        self.assertGreater(actual.size, 0)
        self.assertTrue((actual > self.cam.near).all())
        self.assertTrue(np.isinf(scene.projection.depth[scene.ids == 0]).all())
        self.assertEqual(scene.dabs, [])
        allocated = scene.mask(scene.ids == 0, [80,0,0])
        self.assertGreater(allocated, max(scene.parts.values()))

    def test_wire_depth_and_transparency(self):
        span = room.wire([(-1.5,0,4),(1.5,0,4)], radius=.065)
        front = quad("front", 2, -.36,.36,-.4,.4)
        full = render_scene(self.cam, [span], 65, 65)
        scene = render_scene(self.cam, [span,front], 65, 65)
        mask = scene.ids == scene.parts["wire"]
        expected = full.ids == full.parts["wire"]
        occluded = expected & ~mask
        self.assertTrue(occluded.any())
        self.assertTrue(mask[:,:32].any() and mask[:,33:].any())
        self.assertFalse((mask & ~expected).any())
        self.assertTrue((scene.ids[occluded] == scene.parts["front"]).all())

        filter_mesh = quad("glass", 3, -1.6,1.6,-.5,.5)
        transmission = (.7,.85,.94)
        with_glass = render_scene(self.cam, [span,front], 65, 65, pane=Pane(filter_mesh, transmission))
        np.testing.assert_array_equal(with_glass.ids, scene.ids)
        np.testing.assert_array_equal(with_glass.projection.depth, scene.projection.depth)
        tint = with_glass.projection.pane
        self.assertTrue(tint.any() and (tint & (scene.ids == 0)).any())
        self.assertFalse((tint & (scene.ids == scene.parts["front"])).any())
        np.testing.assert_array_equal(with_glass.want[~tint], scene.want[~tint])
        target = _srgb(_linear(lab2rgb(scene.want[tint])) * transmission)
        np.testing.assert_allclose(lab2rgb(with_glass.want[tint]), target, atol=3e-4)
        with self.assertRaises(ValueError):
            room.wire([(0,0,0),(0,0,0)])

    def test_off_eye_ray_caster_darkens_receiver(self):
        receiver = quad("receiver", 4, -3,3,-3,3)
        caster = quad("caster", 2, .63,.97,-.2,.2)
        light = (.4,0,-1)
        a = render_scene(self.cam, [receiver], 65, 65, light=light)
        b = render_scene(self.cam, [receiver,caster], 65, 65, light=light)
        y, x = 32,32
        self.assertEqual(b.ids[y,x], b.parts["receiver"])
        self.assertEqual(b.projection.depth[y,x], a.projection.depth[y,x])
        self.assertLess(b.want[y,x,0], a.want[y,x,0] - 8)

    def test_tabletop_contact_from_mesh_in_both_views(self):
        objects = {mesh.name: mesh for mesh in room_meshes()}
        table = objects["table"].vertices
        top = table[:,1].max()
        self.assertEqual(table[:,1].min(), 0)
        for name in ("bowl", "lamp"):
            vertices = objects[name].vertices
            feet = vertices[vertices[:,1] == vertices[:,1].min()]
            self.assertTrue((feet[:,1] == top).all())
            self.assertTrue((feet[:,[0,2]] > table[:,[0,2]].min(axis=0)).all())
            self.assertTrue((feet[:,[0,2]] < table[:,[0,2]].max(axis=0)).all())
            for camera in (CAMERA, SECOND_CAMERA):
                xy, depth = camera.project(feet, 440, 360)
                self.assertTrue((depth > camera.near).all())
                self.assertTrue(((xy >= 0) & (xy < (440,360))).all())


if __name__ == "__main__":
    unittest.main()
