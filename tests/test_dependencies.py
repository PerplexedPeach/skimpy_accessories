"""Dependency bootstrap tests: mocks only, never call pip or the network."""
import subprocess
import unittest
from unittest.mock import patch
import create_compatible_files as generator


class DependencyTests(unittest.TestCase):
    def setup_mocks(self):
        self.addCleanup(patch.stopall)
        patch.object(generator, "np", None).start()
        patch.object(generator, "cKDTree", None).start()
        patch.object(generator.site, "ENABLE_USER_SITE", False).start()
        self.run = patch.object(generator.subprocess, "run").start()
        self.load = patch.object(generator, "load_morph_dependencies").start()

    @staticmethod
    def result(code):
        return subprocess.CompletedProcess([], code)

    def test_installed_packages_do_not_run_pip(self):
        self.setup_mocks()
        self.run.return_value = self.result(0)
        generator.prepare_morph_dependencies()
        self.assertEqual(self.run.call_count, 1)
        self.load.assert_called_once()

    def test_missing_packages_installed_with_same_python(self):
        self.setup_mocks()
        self.run.side_effect = [self.result(1), self.result(0), self.result(0), self.result(0)]
        generator.prepare_morph_dependencies()
        command = self.run.call_args_list[2].args[0]
        self.assertEqual(command[:4], [generator.sys.executable, "-m", "pip", "install"])
        self.assertEqual(command[-2:], list(generator.MORPH_REQUIREMENTS))
        self.assertNotIn("--upgrade", command)
        self.load.assert_called_once()

    def test_missing_pip_bootstrapped(self):
        self.setup_mocks()
        self.run.side_effect = [self.result(1), self.result(1), self.result(0), self.result(0), self.result(0)]
        generator.prepare_morph_dependencies()
        self.assertEqual(self.run.call_args_list[2].args[0], [generator.sys.executable, "-m", "ensurepip", "--upgrade"])

    def test_failed_install_does_not_import_dependencies(self):
        self.setup_mocks()
        self.run.side_effect = [self.result(1), self.result(0), subprocess.CalledProcessError(1, "pip")]
        with self.assertRaisesRegex(ValueError, "No installed mod files have been changed"):
            generator.prepare_morph_dependencies()
        self.load.assert_not_called()

    def test_failed_probe_after_install_is_not_silent(self):
        self.setup_mocks()
        self.run.side_effect = [self.result(1), self.result(0), self.result(0), self.result(1)]
        with self.assertRaisesRegex(ValueError, "still cannot be imported"):
            generator.prepare_morph_dependencies()
        self.load.assert_not_called()
