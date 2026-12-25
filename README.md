# Update for game updates

Run, then press enter to use base game
```bash
python create_compatible_files.py
```
Done

# Update for mod updates
Run, then copy and paste the path to the local mod folder
```bash
python create_compatible_files.py
```
Move contents of created folder such as `2216659254` to a separate compatibility mod folder.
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

# Optional guided installation (CK3 1.21)

From the complete mod distribution (including `descriptor.mod`, `src`, `common`, `gfx`, and `localization`), run:

```bash
python create_compatible_files.py --install
```

On Windows, `py` may be used instead of `python`. Select a detected path, a custom path, or skip each of CBO, CFP, POD, AGOT and LOTR. Steam Workshop paths are detected from Steam libraries, including additional libraries and the selected game directory. CBO supports a single mod folder or the Base, Mesh and Animation components in load order. If both CFP and CBO are selected, the installer also asks whether to include an enabled CFP CBO Patch.

The installer creates a local `Skimpy Accessories` base mod and separate compatibility mods for selected Workshop mods in the detected CK3 user data mod directory. Existing copies of these named local mods are backed up before replacement. The original Workshop mods are not changed. Enable the base mod and only the compatibility patches appropriate to the active playset, after their dependencies. Disable any duplicate copy of the original Skimpy Accessories.

The installer generates the base game definitions for the selected installation and labels its local descriptors for CK3 `1.21.*`. This metadata is not a guarantee that older meshes or all third-party mods are compatible. It does not convert meshes or armatures. File precedence is based on matching relative paths; it is not a general merge of all game definitions.

The existing no-argument generator remains available. Run the automated regression tests (no game installation required):

```bash
python -Werror -m unittest discover -s tests -v
```

# Update for armature changes
Sometimes game updates changes the armature for the characters and will require converting existing meshes over.
Typically someone will create a script on the CK3 Mod Co-op discord channel to do this, and it will involve
moving blend scenes under a gendered folder tree and running a script there to convert all mesh recursively.