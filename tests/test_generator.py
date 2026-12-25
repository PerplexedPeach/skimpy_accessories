"""Regression tests for the existing interactive generator (no game required)."""
import pickle
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "create_compatible_files.py"
FILES = {
    "common/genes/05_genes_special_accessories_clothes.txt": "accessory_genes:clothes",
    "common/genes/06_genes_special_accessories_headgear.txt": "accessory_genes:headgear",
    "common/genes/07_genes_special_accessories_misc.txt": "accessory_genes:legwear",
    "common/genes/CFP_genes_special_accessories_necklaces.txt": "special_accessories_necklace",
    "gfx/portraits/portrait_modifiers/00_custom_clothes.txt": "custom_clothes",
    "gfx/portraits/portrait_modifiers/00_custom_headgear.txt": "custom_headgear",
    "gfx/portraits/portrait_modifiers/00_custom_legwear.txt": "custom_legwear",
    "gfx/portraits/portrait_modifiers/CFP_necklaces.txt": "cfp_necklaces",
    "gfx/portraits/portrait_modifiers/CFP_custom_necklaces.txt": "custom_necklace",
}
GENE = next(iter(FILES))


def wrap(scope, contents):
    for name in reversed(scope.split(":")):
        contents = name + " = {\n" + contents + "\n}\n"
    return contents


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.game = self.root / "game"
        self.game.mkdir()
        for name in FILES:
            self.write(self.root / "src" / name, "new_entry = { index = 98 }\n")

    def write(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    def run_generator(self, mod=None, expected_success=True):
        inputs = (str(self.game) + "\n" if not (self.root / "settings.pkl").exists() else "")
        inputs += (str(mod) if mod else "") + "\n"
        result = subprocess.run(
            [sys.executable, "-Werror", str(SCRIPT), "--legacy"], input=inputs, text=True,
            cwd=self.root, capture_output=True, timeout=15,
        )
        if expected_success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def output(self, name=GENE, mod=None):
        path = (self.root / mod.name if mod else self.root) / name
        self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))
        return path.read_text(encoding="utf-8-sig")

    def gene(self, contents, fragment):
        self.write(self.game / GENE, contents)
        self.write(self.root / "src" / GENE, fragment)

    def test_all_nine_files_and_exact_output(self):
        for name, scope in FILES.items():
            base = wrap(scope, "old = { index = 1 }")
            self.write(self.game / name, "\ufeff" + base)
        self.run_generator()
        for name, scope in FILES.items():
            expected = wrap(scope, "old = { index = 1 }\nnew_entry = { index = 2 }\n")
            self.assertEqual(self.output(name), expected)
            self.assertEqual((self.game / name).read_text(encoding="utf-8-sig"),
                             wrap(scope, "old = { index = 1 }"))
        with (self.root / "settings.pkl").open("rb") as f:
            self.assertEqual(pickle.load(f)["gamedir"], str(self.game))

    def test_arbitrary_mod_directory_and_missing_files(self):
        mod = self.root / "local mods" / "Arbitrary mod"
        self.write(mod / GENE, wrap(FILES[GENE], "base = { index = 12 }"))
        result = self.run_generator(mod)
        self.assertEqual(result.stdout.count("Skipping "), 8)
        self.assertIn("index = 13", self.output(mod=mod))
        self.assertFalse((self.root / GENE).exists())
        self.run_generator(mod)  # existing settings: only one input prompt

    def test_overlapping_indices_and_unrelated_numbers(self):
        self.gene(wrap(FILES[GENE], "base = { index = 98 }"),
                  "entry_98 = { weight = 98 index = 98 }\n"
                  "entry_99 = { index = 99 }\n"
                  "entry_100 = { index = 100 }\n"
                  "entry_101 = { index = 101 }\n"
                  "entry_102 = { index = 102 }\n")
        self.run_generator()
        out = self.output()
        self.assertIn("entry_98 = { weight = 98 index = 99 }", out)
        for old in range(99, 103):
            self.assertIn("entry_" + str(old) + " = { index = " + str(old + 1) + " }", out)

    def test_maximum_index_and_comments(self):
        self.gene(wrap(FILES[GENE], 'a = { index = 20 text = "index = 90" }\n'
                  'b = { index = 3 } # index = 999 {'),
                  'new = { # index = 100\n index = 8 text = "index = 8" }\n')
        self.run_generator()
        out = self.output()
        self.assertIn('index = 21 text = "index = 8"', out)
        self.assertIn("# index = 100", out)
        self.assertIn("# index = 999 {", out)

    def test_scope_matches_exact_names_and_ignores_quoted_braces(self):
        base = ('# accessory_genes = { clothes = { } }\n'
                'other = { clothes = { index = 70 } }\n'
                'accessory_genes = {\n'
                'clothes_extra = { index = 50 }\n'
                'clothes = { old = { index = 5 text = "} \\" {" } }\n'
                '}\n')
        self.gene(base, "new = { index = 1 }\n")
        self.run_generator()
        self.assertIn("new = { index = 6 }", self.output())
        self.assertIn("clothes_extra = { index = 50 }", self.output())

    def test_no_indices_preserves_fragment(self):
        self.gene(wrap(FILES[GENE], "old = { value = 1 }"),
                  "new = { index = 9 }\n")
        self.run_generator()
        self.assertIn("new = { index = 9 }", self.output())

    def test_missing_child_never_matches_outside_parent(self):
        self.gene("accessory_genes = { unrelated = {} }\n"
                  "other = { clothes = { index = 3 } }\n", "new = {}\n")
        result = self.run_generator(expected_success=False)
        self.assertIn("Couldn't find scope clothes", result.stderr)
        self.assertFalse((self.root / GENE).exists())

    def test_unclosed_scope_is_rejected(self):
        self.gene("accessory_genes = { clothes = { old = {}\n", "new = {}\n")
        result = self.run_generator(expected_success=False)
        self.assertIn("Unclosed scope", result.stderr)

    def test_fragment_ending_in_comment(self):
        self.gene(wrap(FILES[GENE], "old = { index = 2 }"), "new = {} # final comment")
        self.run_generator()
        self.assertIn("# final comment\n", self.output())


if __name__ == "__main__":
    unittest.main()
