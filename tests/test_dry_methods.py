import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pytest
import numpy as np

from atelier.kit import methods
from atelier.kit import scene_kit
from atelier.kit.harness.compare_pen import fixture
from atelier.kit.mediums import drytools
from atelier.hands import pastel
from atelier.hands.engine import Canvas


def small_scene():
    s = scene_kit.Scene(96,80)
    s.parts = {"ground": s.mask(s.xx >= 0, scene_kit.lch(16,12,43), size=0)}
    for name, x in (("left",26),("right",69)):
        s.parts[name] = s.ellipse(x,42,18,24,scene_kit.lch(43,56,30),firm=True)
    return s


def profile(name="pastel_scene"):
    return pastel.load_profile(str(methods.PROFILES / (name + ".json")))


class DryMethodTests(unittest.TestCase):
    @pytest.mark.slow
    def test_force_is_real_for_dabs_and_tuned_layers(self):
        s = small_scene()
        dabs = [(10, 15, 11, 21, 95, 9), (25,13,12,6,83,5),
                (41,13,15,2,35,4), (55,13,27,7,9,3), (74,14,11,7,46,4)]
        for x,y,length,width,L,order in dabs:
            s.dab(x,y,20,length,width,scene_kit.lch(L,85,35),order=order)
        self.assertEqual(drytools.dab_kinds(s), ["lamp","light","line","trunk","leaf"])
        plan = {"tools":["charcoal","oil_pastel","glim","scraper","colour_pencil"]}
        saved = copy.deepcopy(plan)
        original = drytools.ToolSheet.mark
        calls = []

        def record(sheet, tool, x, y, ang, ha, hb, w, color, *args, **kw):
            calls.append((tool, color))
            return original(sheet, tool, x,y,ang,ha,hb,w,color,*args,**kw)

        P = profile()
        with patch.object(drytools.ToolSheet, "mark", new=record):
            stats,_ = drytools.render(s, plan, profile=P, force=["graphite"])
            self.assertEqual({t for t,_ in calls},{"graphite"})
            chroma = np.linalg.norm(pastel.rgb2lab(np.array([col for _,col in calls[-5:]]))[:,1:],axis=1)
            self.assertTrue((chroma < 3).all())
            self.assertEqual(stats["tools_used"], list(stats["marks_by_tool"]))
            self.assertEqual(stats["tools_requested"], ["graphite"])
            self.assertEqual(stats["tools_used"], ["graphite"])
            calls.clear()
            drytools.render(s, plan, profile=P, force=["graphite","charcoal"],
                            tune={"night_keep": (1,1)}, kinds=np.full((s.H,s.W),drytools.KI["night"]))
            self.assertEqual({t for t,_ in calls},{"charcoal","graphite"})
        self.assertEqual(plan,saved)

    @pytest.mark.slow
    def test_override_targets_rounded_seeds_in_one_pass(self):
        s = small_scene()
        kinds = np.full((s.H,s.W), drytools.KI["metal"])
        orig = drytools.ToolSheet.mark
        calls = []

        def record(sheet, tool, x, y, *args, **kw):
            calls.append((tool, round(x), round(y)))
            return orig(sheet, tool, x, y, *args, **kw)

        action = {"part":"left","pass":"broken","tool":"graphite"}
        with patch.object(drytools.ToolSheet,"mark",new=record):
            stats,_ = drytools.render(s,{"tools":["soft_pastel","colour_pencil"]},
                                      profile=profile(),override=action,kinds=kinds)
        first = stats["marks"]["lay-in"] + stats["marks"]["strokes"]
        self.assertFalse(any(t == "graphite" for t,_,_ in calls[:first]))
        changed = [(x,y) for t,x,y in calls[first:] if t == "graphite"]
        self.assertTrue(changed)
        self.assertTrue(all(s.ids[y,x] == s.parts["left"] for x,y in changed))
        self.assertTrue(any(t != "graphite" and s.ids[y,x] == s.parts["right"] for t,x,y in calls[first:]))
        self.assertEqual(stats["override"], action)
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "absent.png"
            for force, override in (([],None),(["scraper"],None),(["charcoal"],action),
                                    (None,dict(action, **{"pass":"unknown"}))):
                with self.assertRaises(ValueError):
                    drytools.render(s,{"tools":["soft_pastel"]},profile=profile(),out_path=output,
                                    force=force,override=override)
            self.assertFalse(output.exists())

    def test_glim_can_report_halo_without_core(self):
        s = drytools.ToolSheet(48,64,profile(), .08, np.random.default_rng(7))
        s.glim(-7,24,0,3,2,np.ones(3),0)
        self.assertEqual(s.count["glim"],1)
        s.glim(19,24,0,3,2,np.ones(3),0)
        self.assertEqual(s.count["glim"],2)

    def test_lift_and_glaze_controls(self):
        sheet = drytools.ToolSheet(40,54,profile(), .08, np.random.default_rng(2))
        sheet.mark("charcoal",27,20,0,12,12,10,drytools.CHARCOAL,1,0,0,1)
        image = sheet.finish(.05)
        mask = np.zeros((40,54))
        mask[17:22,24:29] = 1
        methods.lifted_charcoal(sheet,mask)
        out = sheet.finish(.05)
        np.testing.assert_array_equal(image[mask == 0],out[mask == 0])
        self.assertGreater(out[20,27].mean(),image[20,27].mean())

        canvas = Canvas(80,64,seed=3)
        solid = np.ones((64,80),bool)
        canvas.block_in(solid,(.82,.60,.39),width=12)
        canvas.dry(1)
        rgb, rng = canvas.rgb.copy(), copy.deepcopy(canvas.rng.bit_generator.state)
        self.assertEqual(methods.transparent_glaze(canvas,solid,(.42,.23,.15),strength=0),0)
        np.testing.assert_array_equal(canvas.rgb,rgb)
        self.assertEqual(canvas.rng.bit_generator.state,rng)
        self.assertGreater(methods.transparent_glaze(canvas,solid,(.42,.23,.15)),0)
        self.assertLess(canvas.rgb.mean(),rgb.mean())

    @pytest.mark.slow
    def test_pastel_and_pen_controls(self):
        s = small_scene()
        before, a = methods.broken_pastel(s,strength=0)
        after, b = methods.broken_pastel(s,strength=1)
        _, direct = scene_kit.render(s,profile(),seed=1)
        np.testing.assert_array_equal(b,direct)
        self.assertEqual(before["marks"],after["marks"])
        self.assertTrue((a != b).any())
        s = fixture(240,160)
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder)/f"{name}.png" for name in ("dense","sparse")]
            counts = [methods.sparse_contour(s,p,parts=("left","right"),spacing=d,seed=7)["marks"]
                      for p,d in zip(paths,(4,11))]
        self.assertGreater(counts[0]["hatch strokes"],counts[1]["hatch strokes"])
        self.assertGreater(counts[1]["hatch strokes"],0)


if __name__ == "__main__":
    unittest.main()
