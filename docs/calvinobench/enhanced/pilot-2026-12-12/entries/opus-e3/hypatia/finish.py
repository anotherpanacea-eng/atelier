"""The E3 finish pass: the logged generator output replaces the code layer, resized to the plate."""
import os
import numpy as np
from PIL import Image
from plate import W, H


def p_finish(surf, rng, p, ctx):
    if not os.path.exists("gen/finish.jpg"):
        return surf
    im = Image.open("gen/finish.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    return np.asarray(im, np.float64) / 255.0
