"""Regression checks for the standalone CFP collar resources."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CollarTests(unittest.TestCase):
    def test_cfp_weight_requires_existing_character_modifier(self):
        fragment = (ROOT / "src/gfx/portraits/portrait_modifiers/CFP_necklaces.txt").read_text(encoding="utf-8-sig")
        self.assertRegex(fragment, r"base\s*=\s*0\b")
        self.assertRegex(fragment, r"add\s*=\s*200\b")
        self.assertRegex(fragment, r"has_character_modifier\s*=\s*wearing_sub_collar\b")
        modifier = (ROOT / "common/modifiers/00_skimpy_accessories_collar.txt").read_text(encoding="utf-8-sig")
        self.assertRegex(modifier, r"(?m)^wearing_sub_collar\s*=\s*\{")
        self.assertEqual(dict(re.findall(r"(?m)^\s+(\w+)\s*=\s*([^\s#]+)", modifier)), {
            "icon": "prison_negative", "monthly_prestige": "-1",
            "dread_decay_mult": "0.3", "dread_baseline_add": "-20",
            "attraction_opinion": "15", "stress_loss_mult": "0.1",
            "direct_vassal_opinion": "-5", "intrigue": "2", "prowess": "-2",
            "ai_boldness": "-25",
        })
        self.assertNotIn("add_character_modifier", modifier)

    def test_cfp_necklace_localization_matches_headgear_for_both_sexes(self):
        for lang in ("english", "simp_chinese"):
            path = ROOT / "localization" / lang / f"LIDA_portrait_modifiers_l_{lang}.yml"
            text = path.read_text(encoding="utf-8-sig")
            pairs = re.findall(r'^\s*([\w]+):\s*"([^"]*)"\s*$', text, re.M)
            keys = dict(pairs)
            for sex in ("female", "male"):
                headgear = f"PORTRAIT_MODIFIER_custom_headgear_{sex}_accessories_lida_sl_collar"
                necklace = f"PORTRAIT_MODIFIER_custom_necklace_{sex}_accessories_lida_sl_collar"
                self.assertEqual(keys[necklace], keys[headgear])
                self.assertEqual(sum(key == necklace for key, _ in pairs), 1)
            self.assertIn("wearing_sub_collar", keys)
            self.assertIn("wearing_sub_collar_desc", keys)
