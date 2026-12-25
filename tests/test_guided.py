"""Tests for the optional named-mod mode, using isolated fixture directories."""
from pathlib import Path
from unittest.mock import patch
import os
import pickle
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import create_compatible_files as generator
from test_generator import FILES, GENE, wrap


class GuidedTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.parent = self.root / "mods"
        self.parent.mkdir()
        self.components = [self.parent / n for n in generator.CBO_COMPONENTS]
        for p in self.components:
            p.mkdir()
        for name in FILES:
            self.write(self.root / "src" / name, "new = { index = 98 }\n")

    def write(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    def test_cbo_custom_parent_and_file_precedence(self):
        self.write(self.components[0] / GENE, wrap(FILES[GENE], "base = { index = 1 }"))
        self.write(self.components[2] / GENE, wrap(FILES[GENE], "animation = { index = 8 }"))
        second = list(FILES)[1]
        self.write(self.components[1] / second, wrap(FILES[second], "mesh = { index = 5 }"))
        out = self.root / "output"
        previous = Path.cwd()
        try:
            os.chdir(self.root)
            with patch("builtins.input", side_effect=["2", str(self.parent)]):
                paths = generator.choose_mod_paths("CBO")
            self.assertEqual(generator.generate_for_layers(paths, out), 2)
        finally:
            os.chdir(previous)
        self.assertIn("new = { index = 9 }", (out / GENE).read_text(encoding="utf-8-sig"))
        self.assertIn("new = { index = 6 }", (out / second).read_text(encoding="utf-8-sig"))
        self.assertEqual(len(list(out.rglob("*.txt"))), 2)

    def test_custom_lists_preserve_user_order(self):
        paths = generator.parse_custom_paths(";".join(map(str, self.components[::-1])), "CBO")
        self.assertEqual(paths, self.components[::-1])

    def test_detect_standard_cbo_in_redirected_documents(self):
        docs = self.root / "redirected docs"
        mod_root = docs / "Paradox Interactive" / "Crusader Kings III" / "mod"
        for name in generator.CBO_COMPONENTS:
            (mod_root / name).mkdir(parents=True)
        with patch.object(generator, "windows_documents_roots", return_value=[docs]):
            with patch("builtins.input", return_value="1"):
                self.assertEqual(generator.choose_mod_paths("CBO"),
                                 [mod_root / name for name in generator.CBO_COMPONENTS])

    def test_all_workshop_defaults_select_valid_directory(self):
        for mod, workshop_id in generator.MOD_WORKSHOP_IDS.items():
            with self.subTest(mod=mod):
                library = self.root / "Steam library"
                path = library / "steamapps" / "workshop" / "content" / "1158310" / workshop_id
                path.mkdir(parents=True)
                with patch.object(generator, "steam_library_roots", return_value=[library]):
                    with patch("builtins.input", return_value="1"):
                        self.assertEqual(generator.choose_mod_paths(mod), [path])

    def test_missing_standard_reprompts_and_skips(self):
        with patch.object(generator, "steam_library_roots", return_value=[self.root / "missing"]):
            with patch("builtins.input", side_effect=["1", "3"]):
                self.assertEqual(generator.choose_mod_paths("CFP"), [])

    def test_no_steam_library_custom_or_skip(self):
        with patch.object(generator, "steam_library_roots", return_value=[]):
            with patch("builtins.input", side_effect=["1", "2", str(self.parent)]):
                self.assertEqual(generator.choose_mod_paths("POD"), [self.parent])

    def test_multiple_libraries_select_installed_copy(self):
        roots = [self.root / name for name in ("Steam C", "Steam D", "Steam F")]
        paths = generator.workshop_defaults("CFP", roots)
        paths[1].mkdir(parents=True)
        paths[2].mkdir(parents=True)
        with patch.object(generator, "steam_library_roots", return_value=roots):
            with patch("builtins.input", side_effect=["1", "2"]):
                self.assertEqual(generator.choose_mod_paths("CFP"), [paths[2]])

    def test_windows_vdf_escaped_paths(self):
        content = r'"path" "D:\\Games\\Steam"' + "\n" + r'"1" "F:\\SteamLibrary"'
        self.assertEqual(generator.steam_vdf_path_values(content),
                         [r"D:\Games\Steam", r"F:\SteamLibrary"])

    def test_steam_vdf_library_discovery(self):
        steam = self.root / "Steam"
        other = self.root / "Steam library D"
        legacy = self.root / "Steam library F"
        (other / "steamapps").mkdir(parents=True)
        (legacy / "steamapps").mkdir(parents=True)
        self.write(steam / "steamapps" / "libraryfolders.vdf",
                   '"libraryfolders"\n{\n"0"\n{\n"path" "' + str(other) + '"\n'
                   '"apps"\n{\n"1158310" "123456"\n}\n}\n"1" "' + str(legacy) + '"\n}\n')
        with patch.object(generator, "steam_install_roots", return_value=[steam]):
            self.assertEqual(generator.steam_library_roots(), [steam, other, legacy])

    def test_game_location_identifies_steam_library(self):
        library = self.root / "alternate Steam"
        game = library / "steamapps" / "common" / "Crusader Kings III" / "game"
        game.mkdir(parents=True)
        with patch.dict(generator.settings, {generator.gamedir: str(game)}):
            self.assertIn(library, generator.steam_install_roots())

    def make_game(self, library, folder="Crusader Kings III"):
        path = library / "steamapps" / "common" / folder / "game"
        (path / "common" / "genes").mkdir(parents=True)
        (path / "gfx").mkdir()
        return path.resolve()

    def test_game_auto_detection_from_steam_libraries(self):
        missing = self.root / "missing"
        game = self.make_game(self.root / "Steam D")
        with patch.object(generator, "settings", {}), \
             patch.object(generator, "steam_library_roots", return_value=[missing, self.root / "Steam D"]), \
             patch("builtins.input", return_value="1"):
            self.assertEqual(generator.choose_game_path(), game)

    def test_game_manifest_nonstandard_install_folder(self):
        library = self.root / "Steam custom"
        game = self.make_game(library, "My CK3")
        self.write(library / "steamapps" / "appmanifest_1158310.acf",
                   '"AppState"\n{\n"installdir" "My CK3"\n}\n')
        with patch.object(generator, "settings", {}):
            self.assertEqual(generator.game_defaults([library]), [game])

    def test_game_multiple_installs_choose_and_reprompt(self):
        libraries = [self.root / "Steam C", self.root / "Steam D"]
        first, second = [self.make_game(library) for library in libraries]
        with patch.object(generator, "settings", {}), \
             patch.object(generator, "steam_library_roots", return_value=libraries), \
             patch("builtins.input", side_effect=["1", "7", "1", "2"]):
            self.assertEqual(generator.choose_game_path(), second)
        self.assertNotEqual(first, second)

    def test_game_custom_path_reprompt_accept_install_root(self):
        game = self.make_game(self.root / "Custom")
        with patch.object(generator, "settings", {}), \
             patch.object(generator, "steam_library_roots", return_value=[]), \
             patch("builtins.input", side_effect=["1", "2", str(self.root / "missing"),
                                               "2", '"' + str(game.parent) + '"']):
            self.assertEqual(generator.choose_game_path(), game)

    def test_game_cached_path_deduplicated_and_settings_saved(self):
        library = self.root / "Steam D"
        game = self.make_game(library)
        config = self.root / "settings.pkl"
        with config.open("wb") as stream:
            pickle.dump({generator.gamedir: str(game), "unchanged": "keep"}, stream)
        with patch.object(generator, "settings", {}), \
             patch.object(generator, "settings_file", str(config)), \
             patch.object(generator, "steam_library_roots", return_value=[library]), \
             patch("builtins.input", return_value="1") as prompt:
            generator.load_game_settings(guided=True)
            self.assertEqual(generator.settings[generator.gamedir], str(game))
            self.assertEqual(generator.game_defaults([library]), [game])
            prompt.assert_called_once()
        with config.open("rb") as stream:
            self.assertEqual(pickle.load(stream), {generator.gamedir: str(game), "unchanged": "keep"})

    def test_game_invalid_saved_path_is_ignored(self):
        library = self.root / "Steam D"
        game = self.make_game(library)
        with patch.object(generator, "settings", {generator.gamedir: str(self.root / "wrong")}):
            self.assertEqual(generator.game_defaults([library]), [game])

    def test_game_cancel_preserves_settings_file(self):
        config = self.root / "settings.pkl"
        with config.open("wb") as stream:
            pickle.dump({generator.gamedir: "old"}, stream)
        original = config.read_bytes()
        with patch.object(generator, "settings", {}), \
             patch.object(generator, "settings_file", str(config)), \
             patch.object(generator, "steam_library_roots", return_value=[]), \
             patch("builtins.input", return_value="3"):
            with self.assertRaises(SystemExit):
                generator.load_game_settings(guided=True)
        self.assertEqual(config.read_bytes(), original)

    def test_legacy_game_settings_retains_manual_prompt(self):
        config = self.root / "legacy.pkl"
        game = self.make_game(self.root / "Steam")
        with patch.object(generator, "settings", {}), \
             patch.object(generator, "settings_file", str(config)), \
             patch.object(generator, "choose_game_path") as guided, \
             patch("builtins.input", return_value=str(game)) as prompt:
            generator.load_game_settings()
            self.assertEqual(generator.settings[generator.gamedir], str(game))
            prompt.assert_called_once()
            guided.assert_not_called()

    def test_renamed_split_components_via_descriptors(self):
        parent = self.root / "renamed"
        for i, role in enumerate(generator.CBO_COMPONENTS):
            self.write(parent / str(i) / "descriptor.mod", 'name="' + role + '"\n')
        self.assertEqual(generator.cbo_layouts(parent),
                         [[(parent / str(i)).resolve() for i in range(3)]])

    def test_launcher_descriptor_external_paths_and_relative_paths(self):
        data = self.root / "ck3"
        parent = data / "mod"
        parent.mkdir(parents=True)
        external = self.root / "other disk" / "external"
        external.mkdir(parents=True)
        for i, role in enumerate(generator.CBO_COMPONENTS):
            target = external if i == 0 else parent / ("renamed " + str(i))
            target.mkdir(exist_ok=True)
            value = str(target) if i == 0 else "mod/renamed " + str(i)
            self.write(parent / (str(i) + ".mod"),
                       'name="' + role + '"\npath="' + value + '"\n')
        self.assertEqual(generator.cbo_layouts(parent),
                         [[external.resolve(), (parent / "renamed 1").resolve(),
                           (parent / "renamed 2").resolve()]])

    def test_ambiguous_component_versions_not_mixed(self):
        self.write(self.parent / "duplicate" / "descriptor.mod",
                   'name="CBO Unofficial Base"')
        self.assertEqual(generator.cbo_layouts(self.parent), [])
        with self.assertRaises(ValueError):
            generator.parse_custom_paths(str(self.parent), "CBO")

    def test_descriptor_name_wins_over_folder_name(self):
        parent = self.root / "mixed"
        self.write(parent / "CBO" / "descriptor.mod", 'name="CFP CBO Patch"')
        self.assertEqual(generator.cbo_layouts(parent), [])

    def test_compatibility_patch_not_treated_as_cbo(self):
        parent = self.root / "other"
        self.write(parent / "CFP CBO Patch" / "descriptor.mod",
                   'name="CFP CBO Patch"')
        self.assertEqual(generator.cbo_layouts(parent), [])

    def test_legacy_cbo_detected(self):
        parent = self.root / "legacy"
        legacy = parent / "char_body_overhaul"
        legacy.mkdir(parents=True)
        self.assertEqual(generator.parse_custom_paths(str(parent), "CBO"), [legacy])

    def test_partial_split_not_silently_treated_as_parent(self):
        self.components[2].rmdir()
        with self.assertRaises(ValueError):
            generator.parse_custom_paths(str(self.parent), "CBO")


if __name__ == "__main__":
    unittest.main()
