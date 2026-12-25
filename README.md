# Install or update for game/mod updates (CK3 1.21)

From the complete mod distribution, run:

```bash
python create_compatible_files.py
```

Select the installed mods and confirm the guided installation. See the details below. The previous `--install` flag remains accepted, but is no longer required.

## Common Workshop mod locations

Some common ones are:

- CFP 
```
F:\SteamLibrary\steamapps\workshop\content\1158310\2220098919
```
- POD
```
F:\SteamLibrary\steamapps\workshop\content\1158310\2216659254
```
- LoTR, Realms in Exile
```
F:\SteamLibrary\steamapps\workshop\content\1158310\2291024373
```
- AGOT
```
F:\SteamLibrary\steamapps\workshop\content\1158310\2962333032
```

# Guided installation details (CK3 1.21)

From the complete mod distribution (including `descriptor.mod`, `src`, `common`, `gfx`, and `localization`), run:

```bash
python create_compatible_files.py
```

On Windows, `py` may be used instead of `python`. After confirmation, the installer checks NumPy/SciPy and installs missing dependencies using the same Python interpreter and pip (internet access may be required). It does not upgrade already-compatible packages. If installation fails, no existing mod files are replaced. Use `--skip-morphs` for a dependency-free installation. The CK3 game path is detected from the previously saved setting, the Steam installation and registered Steam libraries (including the CK3 app manifest). Select a detected installation or enter a custom game/installation directory; the validated choice is saved in settings.pkl. If multiple game copies are found, choose the intended one. The legacy manual workflow retains its original prompt. Select a detected path, a custom path, or skip each of CBO, CFP, POD, AGOT and LOTR. Steam Workshop paths are detected from Steam libraries, including additional libraries and the selected game directory. CBO supports a single mod folder or the Base, Mesh and Animation components in load order. If both CFP and CBO are selected, the installer also asks whether to include an enabled CFP CBO Patch.

The installer creates a local `Skimpy Accessories` base mod and separate compatibility mods for CBO and selected Workshop mods in the detected CK3 user data mod directory. Existing copies of these named local mods are backed up before replacement. The original Workshop mods are not changed. Enable the base mod and only the compatibility patches appropriate to the active playset, after their dependencies. Disable any duplicate copy of the original Skimpy Accessories.

The installer generates the base game definitions for the selected installation and labels its local descriptors for CK3 `1.21.*`. This metadata is not a guarantee that older meshes or all third-party mods are compatible. The installer generates missing blend shapes for Leather harness (Vanilla and CBO) and Skimpy plate (CBO only), and body-dependent CBO morphs for Bulldog harness, Harness Dress, Asymmetric Leather Dress, Revealing Plunge Dress and Skimpy plate legs. It does not change the original meshes, textures, armatures or skin weights. Morph generation is integrated into create_compatible_files.py and loads its optional dependencies only when requested. The morph transfer is approximate, not a general mesh converter. File precedence is based on matching relative paths; it is not a general merge of all game definitions.

For Vanilla, enable only `Skimpy Accessories`. For CBO, enable `Skimpy Accessories` followed by `Skimpy Accessories CBO Compatibility`, after CBO's components. For CFP + CBO, put the generated CFP compatibility layer last, after the CBO compatibility layer and the upstream CFP CBO Patch. When generating for CFP alone, skip CBO during installation; do not reuse a CFP layer generated for a different playset.

The base gets the five Vanilla Leather harness morphs. The CBO layer contains CBO-specific gene/modifier overrides and twelve missing morphs for each of the two fixed CBO profiles (Leather harness and Skimpy plate), generated from the user's installed body meshes rather than distributing those meshes. The other five clothing models use the same algorithm with available clothing-relevant morph bindings read from the selected CBO body assets. Existing accessory morphs are retained, zero-effect morphs are skipped, and an incompatible body-dependent accessory is reported and left unchanged without blocking the previously validated assets. The two validated collar models and the disabled padded collar model are unchanged. The generator checks body UV correspondence and effective geometry, including CBO Animation's vertex reordering. Unexpected layouts fail in staging before installation. Use `--skip-morphs` to install only definitions and preserve original assets, including for untested body mods such as POD, AGOT and LOTR. This option also works without NumPy/SciPy. The `--legacy` workflow has no new dependencies.

## In-game validation (CK3 1.21, Skimpy Accessories 0.2.5)

The integrated installer passed all 27 reported visual checks on CK3 1.21 with the following three playsets:

| Accessory | Vanilla | CBO Unofficial 1.14.1 | CFP 3.3.9 + CBO 1.14.1 + CFP CBO Patch 2.10 |
| --- | --- | --- | --- |
| Leather harness (female) | Pass | Pass | Pass |
| Bulldog harness (male) | Pass | Pass | Pass |
| Skimpy plate (female) | Pass | Pass | Pass |
| Harness Dress (female) | Pass | Pass | Pass |
| Asymmetric Leather Dress (female) | Pass | Pass | Pass |
| Revealing Plunge Dress (female) | Pass | Pass | Pass |
| Submissive collar (female) | Pass | Pass | Pass |
| Submissive collar (male) | Pass | Pass | Pass |
| Skimpy plate legs (female) | Pass | Pass | Pass |

Padded slave collar remains disabled as in the original genes. The three test logs contained no mesh, morph or texture loading errors. CFP + CBO reported a missing character modifier and collar localization; the fixes below require a fresh in-game log check. CFP alone, Dynamic Affairs interoperability, POD, AGOT and LOTR have not been visually retested. Their existing definitions-generation paths are retained; body compatibility is not claimed.

### Collar compatibility

The CFP necklace fragment already checks the character modifier `wearing_sub_collar`, which was originally defined by the same author's [Dynamic Affairs](https://github.com/PerplexedPeach/dynamic_affairs/blob/fc9cd99b6f9bc4e651c23c53df71a2891b547916/common/modifiers/LIDA_modifiers.txt) mod. The standalone base now includes that same definition and retains the original weight (base 0, +200 only when the modifier is present). This does not automatically assign the modifier or add any gameplay events. Manual Barbershop selection remains available for both sexes; English and Simplified Chinese now include both CFP necklace localization keys. If using Dynamic Affairs as well, its definition has the same values; combined loading has not been verified, and duplicate-key diagnostics may need checking.

## Original manual generator

The original workflow remains available explicitly with:

```bash
python create_compatible_files.py --legacy
```

Press Enter to generate base-game definitions, or paste the local mod directory to generate compatibility files for that mod. Move the generated folder to the intended compatibility mod manually. This mode does not install mods or generate morphs.

## Automated tests

Run the regression tests (no game installation required):

```bash
python -Werror -m unittest discover -s tests -v
```

# Update for armature changes
Sometimes game updates changes the armature for the characters and will require converting existing meshes over.
Typically someone will create a script on the CK3 Mod Co-op discord channel to do this, and it will involve
moving blend scenes under a gendered folder tree and running a script there to convert all mesh recursively.