"""Synthetic fixtures; do not redistribute game or accessory meshes."""
import struct
import unittest
from pathlib import Path
import tempfile
try:
    import numpy as np
    import create_compatible_files as morph
    morph.load_morph_dependencies()
except (ImportError, ValueError):
    morph = None

def field(name, values):
    return b"!" + bytes([len(name)]) + name.encode() + b"f" + struct.pack("<I", len(values)) + struct.pack("<" + "f" * len(values), *values)

@unittest.skipIf(morph is None, "Morph tests require NumPy/SciPy")
class MorphTests(unittest.TestCase):
    def test_repeated_material_groups(self):
        data = b"@@b@[object\0[[shape\0[[[mesh\0" + field("p", [1,2,3]) + b"[[[mesh\0" + field("p", [4,5,6])
        parts = list(morph.groups(data).values())
        self.assertEqual(len(parts), 2)
        np.testing.assert_array_equal(morph.read(data, parts[1][("p",)]), [4,5,6])

    def test_surface_barycentric_weights(self):
        p = np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        tri = np.array([[0,1,2]])
        idx, weights = morph.surface(np.array([[.2,.3,.4],[2.,0.,0.]]), p, tri)
        np.testing.assert_allclose(weights.sum(axis=1), [1,1])
        np.testing.assert_allclose(np.sum(p[idx]*weights[...,None],axis=1), [[.2,.3,0],[1,0,0]])
        self.assertTrue((weights >= 0).all())

    def test_validated_profiles_are_unchanged(self):
        self.assertEqual(set(morph.PROFILES["vanilla"]), {"lida_l_harness_1"})
        self.assertEqual(set(morph.PROFILES["cbo"]), {"lida_l_harness_1","lida_skimpy_plate"})
        self.assertEqual(len(morph.COMMON),5)
        self.assertEqual(len(morph.CBO),12)

    def test_experimental_profiles_cover_every_remaining_outfit(self):
        self.assertEqual({(gender, basename or folder) for gender, folder, basename, _ in morph.EXPERIMENTAL_CBO}, {
            ("female", "lida_dress_harness"), ("female", "lida_asymmetric_dress"),
            ("female", "lida_plunge_dress"), ("female", "lida_skimpy_plate_legs"),
            ("male", "lida_l_harness_1")})

    def test_male_body_discovery_uses_real_binding_and_checks_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            body = root / morph.PORTRAITS / "male_body"
            (body / "blendshapes").mkdir(parents=True)
            (body / "blendshapes" / "actual_morph.mesh").write_bytes(b"fixture")
            (body / "male_body.asset").write_text(
                'blend_shape = { id = "actual" type = "blendshapes/actual_morph.mesh" }\n'
                'blend_shape = { id = "missing" type = "blendshapes/missing.mesh" }\n'
                'attribute = { name = "bs_body_shoulders_max" blend_shape = "actual" }\n'
                'attribute = { name = "bs_body_shoulders_min" blend_shape = "missing" }\n'
                'attribute = { name = "bs_body_unrelated" blend_shape = "actual" }\n')
            self.assertEqual(morph.discover_body_targets([root], "male", "harness"),
                             {"shoulders_max": Path("blendshapes/actual_morph.mesh")})

    def test_invalid_binary_rejected(self):
        with self.assertRaises(ValueError):
            morph.parse(b"not a mesh")
