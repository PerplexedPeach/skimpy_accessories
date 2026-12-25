"""Command-line dispatch tests, with no real installation or network access."""
import contextlib
import io
import unittest
from unittest.mock import patch

import create_compatible_files as generator


class CommandLineTests(unittest.TestCase):
    def invoke(self, *flags):
        with patch.object(generator.sys, "argv", ["create_compatible_files.py", *flags]), \
                patch.object(generator, "install_main") as install, \
                patch.object(generator, "legacy_main") as legacy:
            generator.main()
        return install, legacy

    def test_no_arguments_runs_full_installer(self):
        install, legacy = self.invoke()
        install.assert_called_once_with(morphs=True)
        legacy.assert_not_called()

    def test_explicit_install_alias(self):
        install, legacy = self.invoke("--install")
        install.assert_called_once_with(morphs=True)
        legacy.assert_not_called()

    def test_skip_morphs_standalone(self):
        install, legacy = self.invoke("--skip-morphs")
        install.assert_called_once_with(morphs=False)
        legacy.assert_not_called()

    def test_old_install_skip_morphs_alias(self):
        install, legacy = self.invoke("--install", "--skip-morphs")
        install.assert_called_once_with(morphs=False)
        legacy.assert_not_called()

    def test_legacy_retains_manual_generator(self):
        install, legacy = self.invoke("--legacy")
        install.assert_not_called()
        legacy.assert_called_once_with()

    def test_incompatible_flags_are_rejected(self):
        for flags in (("--legacy", "--install"), ("--legacy", "--skip-morphs")):
            with self.subTest(flags=flags), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    self.invoke(*flags)
                self.assertEqual(error.exception.code, 2)
