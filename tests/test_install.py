"""Installation tests; never touch the real game or user Documents."""
import os
from pathlib import Path
from contextlib import contextmanager, redirect_stdout
from io import StringIO
from unittest.mock import patch
import tempfile
import unittest

import create_compatible_files as generator
from test_generator import FILES, GENE, wrap


@contextmanager
def working_directory(path):
    old = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "distribution"
        self.game = self.root / "game"
        self.target = self.root / "documents" / "Paradox Interactive" / "Crusader Kings III" / "mod"
        self.target.mkdir(parents=True)
        self.stage = self.root / "stage"
        self.stage.mkdir()
        self.write(self.source / "descriptor.mod", 'version="0.2.5"\nremote_file_id="123"\n')
        for name in ("gfx/models/model.asset", "gfx/portraits/accessories/accessory.txt",
                     "localization/english/strings.yml"):
            self.write(self.source / name, "resource fixture")
        for name, scope in FILES.items():
            self.write(self.source / "src" / name, "new = { index = 98 }\n")
            if "CFP_" not in name:
                self.write(self.game / name, wrap(scope, "vanilla = { index = 1 }"))
                self.write(self.source / name, "outdated fixture")
        self.mods = {}
        for i, mod in enumerate(generator.INSTALL_MOD_NAMES, 10):
            path = self.root / mod
            self.write(path / GENE, wrap(FILES[GENE], "existing = { index = " + str(i) + " }"))
            self.mods[mod] = [path]

    @staticmethod
    def write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    def build(self, selections, extra=()):
        with working_directory(self.source), redirect_stdout(StringIO()):
            return generator.stage_install(self.source, self.stage, self.target,
                                           generator.source_version(self.source), self.game,
                                           selections, extra, morphs=False)

    def test_all_names_descriptors_assets_and_dependencies(self):
        names = self.build(self.mods)
        self.assertEqual(names, [generator.BASE_MOD_NAME, *generator.INSTALL_MOD_NAMES.values()])
        for name in names:
            inner = (self.stage / name / "descriptor.mod").read_text()
            outer = (self.stage / (name + ".mod")).read_text()
            self.assertIn('version="0.2.5"', inner)
            self.assertIn('name="' + name + '"', inner)
            self.assertIn('supported_version="1.21.*"', inner)
            self.assertIn('path="' + (self.target / name).as_posix() + '"', outer)
            self.assertTrue(outer.startswith(inner))
            self.assertNotIn("remote_file_id", inner + outer)
            self.assertNotIn("replace_path", inner + outer)
            self.assertEqual('dependencies={' in inner, name != generator.BASE_MOD_NAME)
        base = self.stage / generator.BASE_MOD_NAME
        self.assertTrue((base / "gfx/models/model.asset").is_file())
        self.assertTrue((base / "gfx/portraits/accessories/accessory.txt").is_file())
        self.assertTrue((base / "localization/english/strings.yml").is_file())
        self.assertFalse((base / "src").exists())
        for name in names[1:]:
            self.assertFalse((self.stage / name / "localization").exists())
            self.assertFalse((self.stage / name / "gfx/models").exists())
        self.assertIn("new = { index = 2 }", (base / GENE).read_text(encoding="utf-8-sig"))
        self.assertIn("new = { index = 11 }", (self.stage / generator.INSTALL_MOD_NAMES["CBO"] / GENE).read_text(encoding="utf-8-sig"))
        self.assertEqual((self.source / GENE).read_text(), "outdated fixture")
        generator.publish_install(self.stage, self.target, names)
        self.assertTrue((self.target / (generator.BASE_MOD_NAME + ".mod")).exists())

    def test_morph_profiles_are_isolated(self):
        with working_directory(self.source), redirect_stdout(StringIO()), \
             patch.object(generator, "generate_morphs", return_value=5) as morph:
            names = generator.stage_install(self.source, self.stage, self.target,
                                            "0.2.5", self.game, self.mods, [])
        self.assertIn(generator.INSTALL_MOD_NAMES["CBO"], names)
        self.assertEqual(morph.call_count, 2)
        self.assertEqual(morph.call_args_list[0].args,
                         (self.source, self.stage / generator.BASE_MOD_NAME, [self.game], "vanilla"))
        self.assertEqual(morph.call_args_list[1].args,
                         (self.source, self.stage / generator.INSTALL_MOD_NAMES["CBO"],
                          [self.game, *self.mods["CBO"]], "cbo"))

    def test_cfp_cbo_patch_priority(self):
        patch_dir = self.root / "CFP CBO Patch"
        self.write(patch_dir / GENE, wrap(FILES[GENE], "patched = { index = 42 }"))
        self.build({"CBO": self.mods["CBO"], "CFP": self.mods["CFP"]}, [patch_dir])
        path = self.stage / generator.INSTALL_MOD_NAMES["CFP"] / GENE
        self.assertIn("new = { index = 43 }", path.read_text(encoding="utf-8-sig"))

    def test_vanilla_base_still_installed_when_cbo_skipped(self):
        names = self.build({"POD": self.mods["POD"]})
        self.assertEqual(names, [generator.BASE_MOD_NAME, generator.INSTALL_MOD_NAMES["POD"]])
        self.assertIn("new = { index = 2 }",
                      (self.stage / generator.BASE_MOD_NAME / GENE).read_text(encoding="utf-8-sig"))

    def test_previous_version_backed_up_and_unselected_untouched(self):
        base = generator.BASE_MOD_NAME
        pod = generator.INSTALL_MOD_NAMES["POD"]
        self.write(self.target / base / "old.txt", "keep me")
        self.write(self.target / (base + ".mod"), "old descriptor")
        self.write(self.target / pod / "untouched.txt", "keep me too")
        names = self.build({})
        backup = generator.publish_install(self.stage, self.target, names)
        self.assertEqual((backup / base / "old.txt").read_text(), "keep me")
        self.assertEqual((backup / (base + ".mod")).read_text(), "old descriptor")
        self.assertTrue((self.target / pod / "untouched.txt").is_file())
        self.assertFalse((self.target / base / "old.txt").exists())

    def test_missing_game_files_fail_before_publish(self):
        (self.game / GENE).unlink()
        self.write(self.target / generator.BASE_MOD_NAME / "old.txt", "keep me")
        with self.assertRaises(ValueError):
            self.build({})
        self.assertEqual((self.target / generator.BASE_MOD_NAME / "old.txt").read_text(), "keep me")

    def test_complete_distribution_is_required(self):
        (self.source / "gfx/models/model.asset").unlink()
        with self.assertRaises(ValueError):
            generator.source_version(self.source)

    def test_auto_install_root_uses_documents(self):
        with patch.object(generator, "windows_documents_roots", return_value=[self.root / "documents"]):
            self.assertEqual(generator.choose_install_root(), self.target)

    def test_install_mode_success(self):
        def select(mod):
            return self.mods[mod] if mod in ("CBO", "CFP") else []
        with working_directory(self.source), redirect_stdout(StringIO()), \
             patch.object(generator, "choose_install_root", return_value=self.target), \
             patch.object(generator, "choose_mod_paths", side_effect=select), \
             patch.object(generator, "choose_cfp_cbo_patch", return_value=[]), \
             patch.object(generator, "load_game_settings"), \
             patch.dict(generator.settings, {generator.gamedir: str(self.game)}), \
             patch("builtins.input", return_value="y"):
            generator.install_main(morphs=False)
        self.assertTrue((self.target / (generator.BASE_MOD_NAME + ".mod")).is_file())
        self.assertTrue((self.target / (generator.INSTALL_MOD_NAMES["CFP"] + ".mod")).is_file())
        self.assertFalse((self.target / (generator.INSTALL_MOD_NAMES["POD"] + ".mod")).exists())

    def test_publish_failure_restores_old_version(self):
        base = generator.BASE_MOD_NAME
        self.write(self.target / base / "old.txt", "old file")
        self.write(self.target / (base + ".mod"), "old metadata")
        names = self.build({})
        (self.stage / (base + ".mod")).unlink()
        with self.assertRaises(OSError):
            generator.publish_install(self.stage, self.target, names)
        self.assertEqual((self.target / base / "old.txt").read_text(), "old file")
        self.assertEqual((self.target / (base + ".mod")).read_text(), "old metadata")

    def test_dependency_failure_before_staging_leaves_previous_mod(self):
        base = generator.BASE_MOD_NAME
        self.write(self.target / base / "old.txt", "keep")
        with working_directory(self.source), redirect_stdout(StringIO()), \
             patch.object(generator, "choose_install_root", return_value=self.target), \
             patch.object(generator, "choose_mod_paths", return_value=[]), \
             patch.object(generator, "load_game_settings"), \
             patch.dict(generator.settings, {generator.gamedir: str(self.game)}), \
             patch("builtins.input", return_value="y"), \
             patch.object(generator, "prepare_morph_dependencies", side_effect=ValueError("pip failed")), \
             patch.object(generator, "stage_install") as stage:
            with self.assertRaisesRegex(SystemExit, "pip failed"):
                generator.install_main()
            stage.assert_not_called()
        self.assertEqual((self.target / base / "old.txt").read_text(), "keep")

    def test_install_mode_decline_does_not_touch_mods(self):
        with working_directory(self.source), redirect_stdout(StringIO()), \
             patch.object(generator, "choose_install_root", return_value=self.target), \
             patch.object(generator, "choose_mod_paths", return_value=[]), \
             patch.object(generator, "load_game_settings"), \
             patch.dict(generator.settings, {generator.gamedir: str(self.game)}), \
             patch("builtins.input", return_value="n"):
            generator.install_main(morphs=False)
        self.assertEqual(list(self.target.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
