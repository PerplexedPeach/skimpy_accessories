import os
import pickle
import re
import argparse
from pathlib import Path
import tempfile
import sys
import shutil

UTF8_BOM = u'\ufeff'
settings_file = "./settings.pkl"
gamedir = "gamedir"
settings = {}


def load_game_settings():
    global settings
    # load settings if it exists, otherwise create an empty dictionary for it
    if not os.path.exists(settings_file):
        settings = {}
    else:
        with open(settings_file, 'rb') as f:
            settings = pickle.load(f)

    if gamedir not in settings or not os.path.exists(settings[gamedir]):
        gamedir_response = input(
            r"Enter the path to your game directory: e.g. C:\Program Files (x86)\Steam\steamapps\common\Crusader Kings III\game")
        settings[gamedir] = gamedir_response

    # save settings
    with open(settings_file, 'wb') as f:
        pickle.dump(settings, f)

# Match entire quoted strings and comments before scanning structural tokens.
# Offsets refer to the original text, so we can edit only index values.
SCRIPT_TOKEN = re.compile(r'#[^\r\n]*|"(?:\\.|[^"\\])*"|[{}=]|[^\s{}="#]+')


def script_tokens(content):
    return [match for match in SCRIPT_TOKEN.finditer(content)
            if not match.group().startswith("#")]


def find_scope(content, scope_name, filename):
    tokens = script_tokens(content)
    lower, upper = 0, len(tokens)
    for name in scope_name.split(":"):
        # Preserve the original first-match rule, but only for actual
        # assignments inside the enclosing scope.
        match = next((i for i in range(lower, upper - 2)
                      if tokens[i].group() in (name, '"' + name + '"')
                      and tokens[i + 1].group() == "="
                      and tokens[i + 2].group() == "{"), None)
        if match is None:
            raise ValueError("Couldn't find scope " + name + " in " + filename)
        opening = match + 2
        depth = 1
        for closing in range(opening + 1, upper):
            value = tokens[closing].group()
            if value == "{":
                depth += 1
            elif value == "}":
                depth -= 1
                if depth == 0:
                    break
        else:
            raise ValueError("Unclosed scope " + name + " in " + filename)
        lower, upper = opening + 1, closing
    return tokens[opening].end(), tokens[closing].start()


def index_tokens(content):
    tokens = script_tokens(content)
    return [tokens[i + 2] for i in range(len(tokens) - 2)
            if tokens[i].group() == "index"
            and tokens[i + 1].group() == "="
            and re.fullmatch(r"[0-9]+", tokens[i + 2].group())]


def renumber_indices(base, fragment):
    existing = index_tokens(base)
    if not existing:
        return fragment
    next_index = max(int(token.group()) for token in existing) + 1
    # Replace by original offsets in reverse order, never by a global search.
    for offset, token in reversed(list(enumerate(index_tokens(fragment)))):
        fragment = (fragment[:token.start()] + str(next_index + offset)
                    + fragment[token.end():])
    return fragment


def create_combined_compatible_file(relative_path, enclosing_scope_name, game_directory=None,
                                    output_directory=None):
    r"""
    Create a merged copy of a file that is compatible with the game.
    Look for our source under relative_path, find the same game file under the game_directory and merge them by
    adding our file content at the end, preceding a specified number of closing braces.

    :param relative_path: relative path to the file we want to merge
    :param enclosing_scope_name: name or fullname of the enclosing scope you want to add the file's content to. e.g.
    "western_royalty" will search for the block western_royalty = { ... and add the file's content before the closing
    brace. A fullname or partial scoped named like "cloaks:western_royalty" can also be used, which will search for
    the block cloaks = { ... western_royalty = { ... and add the file's content before the closing brace of the
    inside western_royalty block.
    :param game_directory: None to specify the game directory, otherwise a full path to for example another mod like CPF
    e.g. C:\Program Files (x86)\Steam\steamapps\workshop\content\1158310\2220098919
    :return:
    """
    # look for our file under `src`
    src_file = os.path.join("src", relative_path)
    with open(src_file, 'r', encoding='utf-8') as f:
        src_content = f.read().strip(UTF8_BOM)
    output_path = relative_path
    if game_directory is not None:
        # strip off last directory of game_directory
        output_path = os.path.join(os.path.basename(os.path.normpath(game_directory)), relative_path)
        output_path = os.path.normpath(output_path)
    if output_directory is not None:
        output_path = os.path.join(output_directory, relative_path)
    # look for the game file under the game directory
    if game_directory is None:
        game_directory = settings[gamedir]
    game_file = os.path.join(game_directory, relative_path)
    game_file = os.path.normpath(game_file).strip()
    # if the game file doesn't exist, skip it
    if not os.path.exists(game_file):
        print("Skipping " + game_file + " because it doesn't exist.")
        return

    with open(game_file, 'r', encoding='utf-8') as f:
        game_content = f.read().strip(UTF8_BOM)

    # Resolve the named block and its actual closing brace, ignoring comments
    # and quoted values. Keep whitespace and all other content unchanged.
    start, idx = find_scope(game_content, enclosing_scope_name, game_file)
    src_content = renumber_indices(game_content[start:idx], src_content)

    # Do not accidentally comment out the closing brace when a fragment
    # ends in a comment without a newline.
    if not src_content.endswith(("\n", "\r")):
        last_token = None
        for last_token in SCRIPT_TOKEN.finditer(src_content):
            pass
        if last_token and last_token.group().startswith("#"):
            src_content += "\n"

    while idx > start and game_content[idx - 1].isspace():
        idx -= 1

    # insert src_content before the last num_trailing_braces closing braces
    game_content = game_content[:idx] + '\n' + src_content + game_content[idx:]
    # write the combined content to a copy of the game file at relative_path
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    print("Writing combined file to " + output_path)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(UTF8_BOM)
        f.write(game_content)
    return game_content


# The original nine files and scope names, in their original order.
FILES = (
    ("common/genes/05_genes_special_accessories_clothes.txt", "accessory_genes:clothes"),
    ("common/genes/06_genes_special_accessories_headgear.txt", "accessory_genes:headgear"),
    ("common/genes/07_genes_special_accessories_misc.txt", "accessory_genes:legwear"),
    ("common/genes/CFP_genes_special_accessories_necklaces.txt", "special_accessories_necklace"),
    ("gfx/portraits/portrait_modifiers/00_custom_clothes.txt", "custom_clothes"),
    ("gfx/portraits/portrait_modifiers/00_custom_headgear.txt", "custom_headgear"),
    ("gfx/portraits/portrait_modifiers/00_custom_legwear.txt", "custom_legwear"),
    ("gfx/portraits/portrait_modifiers/CFP_necklaces.txt", "cfp_necklaces"),
    ("gfx/portraits/portrait_modifiers/CFP_custom_necklaces.txt", "custom_necklace"),
)

MOD_WORKSHOP_IDS = {
    "CFP": "2220098919",
    "POD": "2216659254",
    "AGOT": "2962333032",
    "LOTR": "2291024373",
}
CK3_WORKSHOP_ID = "1158310"
CBO_COMPONENTS = ("CBO Unofficial Base", "CBO Unofficial Mesh", "CBO Unofficial Animation")
CBO_LEGACY_NAMES = ("char_body_overhaul", "Character Body Overhaul", "CBO", "CBO Unofficial")


def windows_documents_roots():
    # Windows can redirect Documents to another disk or OneDrive.
    roots = []
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                value, _ = winreg.QueryValueEx(key, "Personal")
            roots.append(Path(os.path.expandvars(value)))
        except OSError:
            pass
        roots.append(Path(r"D:\Documents"))
    roots.append(Path.home() / "Documents")
    if os.name == "nt":
        for variable in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            if os.environ.get(variable):
                roots.append(Path(os.environ[variable]) / "Documents")
    elif sys.platform.startswith("linux"):
        roots.append(Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))))
    return list(dict.fromkeys(roots))


def normalized_mod_name(name):
    return re.sub(r"[\s_-]+", " ", name.strip().casefold())


def descriptor_fields(path):
    # Standard Paradox .mod metadata. Never execute its content.
    try:
        content = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return {}
    fields = {}
    for key in ("name", "path", "version"):
        match = re.search(r'(?m)^\s*' + key + r'\s*=\s*"([^"\r\n]*)"', content)
        if match:
            fields[key] = match.group(1)
    return fields


def cbo_candidates(mod_root):
    names = {normalized_mod_name(name): name for name in CBO_COMPONENTS}
    names.update({normalized_mod_name(name): "legacy" for name in CBO_LEGACY_NAMES})
    candidates = {name: [] for name in (*CBO_COMPONENTS, "legacy")}

    def add(name, directory):
        role = names.get(normalized_mod_name(name))
        if role is None or not directory.is_dir():
            return
        directory = directory.resolve()
        if directory not in candidates[role]:
            candidates[role].append(directory)

    if not mod_root.is_dir():
        return candidates
    try:
        entries = sorted(mod_root.iterdir())
    except OSError:
        return candidates
    for entry in entries:
        if entry.is_dir():
            # Descriptor identity wins over a renamed folder.
            name = descriptor_fields(entry / "descriptor.mod").get("name")
            add(name or entry.name, entry)
        elif entry.is_file() and entry.suffix.lower() == ".mod":
            metadata = descriptor_fields(entry)
            if "name" not in metadata or "path" not in metadata:
                continue
            path = Path(os.path.expandvars(os.path.expanduser(metadata["path"])))
            if not path.is_absolute():
                # Launcher paths like mod/some_name are relative to the
                # CK3 user data directory. Also accept mod-relative paths.
                possible = (mod_root.parent / path, mod_root / path)
                path = next((item for item in possible if item.is_dir()), possible[0])
            add(metadata["name"], path)
    return candidates


def cbo_layouts(mod_root):
    candidates = cbo_candidates(mod_root)
    # Never assemble a mix of versions from ambiguous component matches.
    # User can specify their actual load-order paths manually instead.
    layouts = []
    if all(len(candidates[name]) == 1 for name in CBO_COMPONENTS):
        split = [candidates[name][0] for name in CBO_COMPONENTS]
        if len(set(split)) == len(split):
            layouts.append(split)
    layouts.extend([[path] for path in candidates["legacy"]])
    return layouts


def cbo_defaults():
    layouts = []
    for documents in windows_documents_roots():
        mod_root = documents / "Paradox Interactive" / "Crusader Kings III" / "mod"
        for layout in cbo_layouts(mod_root):
            if layout not in layouts:
                layouts.append(layout)
    return layouts


def parse_custom_paths(value, mod):
    # CBO accepts either one legacy mod directory, the parent directory
    # containing its three components, or an explicit ordered list.
    paths = [Path(os.path.expandvars(os.path.expanduser(part.strip().strip('"'))))
             for part in value.split(";") if part.strip().strip('"').strip()]
    if not paths or any(not path.is_dir() for path in paths):
        raise ValueError("One or more directories do not exist.")
    if len(paths) > 1 and mod != "CBO":
        raise ValueError("Specify one directory for " + mod + ".")
    if mod == "CBO" and len(paths) == 1:
        layouts = cbo_layouts(paths[0])
        if len(layouts) == 1:
            paths = layouts[0]
        elif len(layouts) > 1:
            raise ValueError("Multiple CBO layouts found. Enter the desired component paths explicitly.")
        elif any(cbo_candidates(paths[0])[name] for name in CBO_COMPONENTS):
            raise ValueError("Incomplete or ambiguous CBO layout. Enter the installed component paths explicitly.")
    if len({path.resolve() for path in paths}) != len(paths):
        raise ValueError("Duplicate directories.")
    return paths


def steam_install_roots():
    """Locate Steam itself, plus the library containing the selected CK3 game."""
    roots = []
    if os.name == "nt":
        import winreg
        registry = (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        )
        for hive, key_name, value_name in registry:
            try:
                with winreg.OpenKey(hive, key_name) as key:
                    value, _ = winreg.QueryValueEx(key, value_name)
                if isinstance(value, str) and value:
                    roots.append(Path(os.path.expandvars(value)))
            except OSError:
                pass
        for variable in ("ProgramFiles(x86)", "ProgramFiles"):
            if os.environ.get(variable):
                roots.append(Path(os.environ[variable]) / "Steam")
    elif sys.platform == "darwin":
        roots.append(Path.home() / "Library" / "Application Support" / "Steam")
    else:
        roots.extend((Path.home() / ".steam" / "steam",
                      Path.home() / ".local" / "share" / "Steam",
                      Path.home() / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam"))
    if settings.get(gamedir):
        game = Path(settings[gamedir]).resolve()
        roots.extend(parent.parent for parent in game.parents
                     if parent.name.casefold() == "steamapps")
    result = []
    for path in roots:
        if (path / "steamapps").is_dir():
            resolved = path.resolve()
            if resolved not in result:
                result.append(resolved)
    return result


def steam_vdf_path_values(content):
    # New format uses "path"; old format uses numbered string keys.
    pattern = r'(?m)^\s*"(?:path|\d+)"\s*"((?:\\.|[^"\\])*)"'
    return [re.sub(r'\\([\\"])', r'\1', match.group(1))
            for match in re.finditer(pattern, content, re.IGNORECASE)]


def steam_library_paths(steam_root):
    """Read both current and legacy libraryfolders.vdf path formats."""
    libraries = []
    for filename in (steam_root / "steamapps" / "libraryfolders.vdf",
                     steam_root / "config" / "libraryfolders.vdf"):
        try:
            content = filename.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            continue
        for value in steam_vdf_path_values(content):
            # Require a real absolute library with steamapps, ignoring app IDs.
            path = Path(value)
            if path.is_absolute() and (path / "steamapps").is_dir():
                path = path.resolve()
                if path not in libraries:
                    libraries.append(path)
    return libraries


def steam_library_roots():
    libraries = []
    for root in steam_install_roots():
        for path in [root, *steam_library_paths(root)]:
            if path not in libraries:
                libraries.append(path)
    return libraries


def workshop_defaults(mod, libraries=None):
    if libraries is None:
        libraries = steam_library_roots()
    return [root / "steamapps" / "workshop" / "content" / CK3_WORKSHOP_ID / MOD_WORKSHOP_IDS[mod]
            for root in libraries]



def choose_mod_paths(mod):
    while True:
        print("\n" + mod)
        if mod == "CBO":
            layouts = cbo_defaults()
            if layouts:
                for i, layout in enumerate(layouts, 1):
                    print("  Detected layout " + str(i) + ": " + " -> ".join(map(str, layout)))
            else:
                print("  Standard: Documents/Paradox Interactive/Crusader Kings III/mod")
                print("  Expected components: " + " -> ".join(CBO_COMPONENTS))
        else:
            candidates = workshop_defaults(mod)
            layouts = [[path] for path in candidates if path.is_dir()]
            print("  Workshop ID: " + MOD_WORKSHOP_IDS[mod])
            for path in candidates:
                print("  Standard: " + str(path) + (" (found)" if path.is_dir() else " (not found)"))
            if not candidates:
                print("  No Steam library found. Enter a custom path or skip.")
            elif len(layouts) > 1:
                for i, layout in enumerate(layouts, 1):
                    print("  Detected layout " + str(i) + ": " + str(layout[0]))
        choice = input("  1. Use standard path(s)\n"
                       "  2. Enter custom path(s)\n"
                       "  3. Skip generation\n"
                       "  Select [1/2/3]: ").strip()
        if choice == "3":
            return []
        if choice == "1":
            if len(layouts) > 1:
                selected = input("  Select detected layout number: ").strip()
                if not selected.isdigit() or not 1 <= int(selected) <= len(layouts):
                    print("Invalid layout number.")
                    continue
                paths = layouts[int(selected) - 1]
            else:
                paths = layouts[0] if layouts else []
            if paths and all(path.is_dir() for path in paths):
                return paths
            print("Standard path not found. Select 2 for a custom path or 3 to skip.")
        elif choice == "2":
            prompt = "  Enter mod directory"
            if mod == "CBO":
                prompt += " (or component paths separated by ; in load order, earliest first)"
            try:
                return parse_custom_paths(input(prompt + ": "), mod)
            except ValueError as exc:
                print(exc)
        else:
            print("Invalid selection. Enter 1, 2 or 3.")


def generate_for_layers(paths, output):
    # Exact relative file precedence: last installed layer providing a file wins.
    # Missing files are deliberately not replaced with vanilla versions.
    count = 0
    for relative, scope in FILES:
        source = next((path for path in reversed(paths)
                       if (path / relative).is_file()), None)
        if source is None:
            print("Skipping " + relative + " (not found in selected mod layers)")
            continue
        print("Source: " + str(source / relative))
        create_combined_compatible_file(relative, scope, str(source), str(output))
        count += 1
    return count



# Installable local mods: no Steam Workshop IDs, no changes to source mods.
BASE_MOD_NAME = "Skimpy Accessories"
SUPPORTED_VERSION = "1.21.*"
INSTALL_MOD_NAMES = {
    "CBO": BASE_MOD_NAME + " CBO Compatibility",
    "CFP": BASE_MOD_NAME + " CFP Compatibility",
    "POD": BASE_MOD_NAME + " POD Compatibility",
    "AGOT": BASE_MOD_NAME + " AGOT Compatibility",
    "LOTR": BASE_MOD_NAME + " LOTR Compatibility",
}
ASSET_DIRS = ("common", "gfx", "localization")


def choose_install_root():
    paths = []
    for documents in windows_documents_roots():
        path = documents / "Paradox Interactive" / "Crusader Kings III" / "mod"
        if path.is_dir() and path.resolve() not in paths:
            paths.append(path.resolve())
    if len(paths) == 1:
        return paths[0]
    if paths:
        for i, path in enumerate(paths, 1):
            print(str(i) + ". " + str(path))
        while True:
            value = input("Select CK3 mod directory number (or 0 for a custom path): ").strip()
            if value.isdigit() and 1 <= int(value) <= len(paths):
                return paths[int(value) - 1]
            if value == "0":
                break
            print("Invalid selection.")
    while True:
        value = input("Enter your existing CK3 mod directory, or leave blank to cancel: ").strip().strip('"')
        if not value:
            raise SystemExit("Installation cancelled.")
        path = Path(os.path.expandvars(os.path.expanduser(value)))
        if path.is_dir():
            return path.resolve()
        print("Directory not found.")


def source_version(source):
    version = descriptor_fields(source / "descriptor.mod").get("version")
    if not version:
        raise ValueError("Source descriptor.mod with a version field is required.")
    missing = [name for name in ASSET_DIRS if not (source / name).is_dir()]
    if missing or not (source / "src").is_dir():
        raise ValueError("Use the complete Skimpy Accessories distribution; missing: "
                         + ", ".join(missing + ([] if (source / "src").is_dir() else ["src"])))
    # Avoid installing a skeleton without the actual models and accessory definitions.
    for name in ("gfx/models", "gfx/portraits/accessories", "localization"):
        directory = source / name
        if not directory.is_dir() or not any(path.is_file() for path in directory.rglob("*")):
            raise ValueError("Missing original mod resources: " + name)
    return version


def mod_metadata(name, version, path=None, thumbnail=False):
    lines = [
        'version="' + version + '"',
        'tags={',
        '\t"Portraits"',
        '\t"Graphics"',
        '}',
        'name="' + name + '"',
        'supported_version="' + SUPPORTED_VERSION + '"',
    ]
    if name != BASE_MOD_NAME:
        lines.extend(('dependencies={', '\t"' + BASE_MOD_NAME + '"', '}'))
    if thumbnail:
        lines.append('picture="thumbnail.png"')
    if path is not None:
        lines.append('path="' + path.resolve().as_posix() + '"')
    return "\n".join(lines) + "\n"


def write_install_metadata(stage, root, name, version, thumbnail=False):
    inner = stage / name / "descriptor.mod"
    inner.write_text(mod_metadata(name, version, thumbnail=thumbnail), encoding="utf-8")
    outer = stage / (name + ".mod")
    outer.write_text(mod_metadata(name, version, root / name, thumbnail), encoding="utf-8")


def choose_cfp_cbo_patch(root):
    print("\nCFP + CBO: if CFP CBO Patch is enabled, select its directory too.")
    standard = root / "CFP CBO Patch"
    while True:
        print("  Standard: " + str(standard))
        choice = input("  1. Use standard path\n  2. Enter custom path\n  3. Skip (not enabled)\n"
                       "  Select [1/2/3]: ").strip()
        if choice == "3":
            return []
        if choice == "1" and standard.is_dir():
            return [standard]
        if choice == "2":
            try:
                return parse_custom_paths(input("  Enter CFP CBO Patch directory: "), "CFP")
            except ValueError as exc:
                print(exc)
        elif choice == "1":
            print("Standard path not found. Select 2 or 3.")
        else:
            print("Invalid selection.")


def generate_morphs(source, output, layers, profile):
    try:
        from morph_generator import generate
    except ImportError as exc:
        raise ValueError("Morph generation requires NumPy and SciPy; run "
                         "python -m pip install -r requirements-morphs.txt or use --skip-morphs.") from exc
    try:
        return generate(source, output, layers, profile)
    except (AssertionError, KeyError, IndexError) as exc:
        raise ValueError("Unsupported binary mesh format; use --skip-morphs to retain original models.") from exc


def stage_install(source, stage, root, version, game, selections, cfp_cbo_patch, morphs=True):
    # The base mod must contain the assets regardless of whether CBO is selected.
    base = stage / BASE_MOD_NAME
    base.mkdir()
    for name in ASSET_DIRS:
        shutil.copytree(source / name, base / name)
    thumbnail = (source / "thumbnail.png").is_file()
    if thumbnail:
        shutil.copy2(source / "thumbnail.png", base / "thumbnail.png")
    print("\nUpdating base mod from vanilla CK3:")
    # The six vanilla files are required in the supported game layout.
    missing = [relative for relative, _ in FILES
               if "CFP_" not in relative and not (game / relative).is_file()]
    if missing:
        raise ValueError("Required vanilla files are missing: " + ", ".join(missing))
    generate_for_layers([game], base)
    cbo = selections.get("CBO", [])
    if morphs:
        generate_morphs(source, base, [game], "vanilla")
    write_install_metadata(stage, root, BASE_MOD_NAME, version, thumbnail)
    names = [BASE_MOD_NAME]
    if cbo:
        name = INSTALL_MOD_NAMES["CBO"]
        output = stage / name
        output.mkdir()
        print("\nGenerating " + name + ":")
        count = generate_for_layers(cbo, output)
        if morphs:
            count += generate_morphs(source, output, [game, *cbo], "cbo")
        if not count:
            raise ValueError("No matching CBO files generated. Check the selected directories.")
        write_install_metadata(stage, root, name, version)
        names.append(name)
    for mod in ("CFP", "POD", "AGOT", "LOTR"):
        paths = selections.get(mod, [])
        if not paths:
            continue
        name = INSTALL_MOD_NAMES[mod]
        if mod == "CFP" and cbo:
            # The explicit CFP -> CBO -> CFP CBO Patch order is only used
            # for the selected combination; other mods remain independent.
            paths = [*paths, *cbo, *cfp_cbo_patch]
        output = stage / name
        print("\nGenerating " + name + ":")
        count = generate_for_layers(paths, output)
        if not count:
            raise ValueError("No matching files generated for " + name + ". Check the source directory.")
        write_install_metadata(stage, root, name, version)
        names.append(name)
    return names


def publish_install(stage, root, names):
    # Retain old versions outside the launcher mod directory. Roll back if
    # publication fails; never remove the original installation outright.
    entries = [entry for name in names for entry in (name, name + ".mod")]
    existing = [entry for entry in entries if (root / entry).exists() or (root / entry).is_symlink()]
    backup = None
    replaced, installed = [], []
    try:
        if existing:
            backups = root.parent / "skimpy_accessories_backups"
            backups.mkdir(exist_ok=True)
            backup = Path(tempfile.mkdtemp(prefix="backup-", dir=str(backups)))
            for entry in existing:
                (root / entry).rename(backup / entry)
                replaced.append(entry)
        for entry in entries:
            (stage / entry).rename(root / entry)
            installed.append(entry)
    except OSError:
        for entry in reversed(installed):
            (root / entry).rename(stage / entry)
        if backup:
            for entry in reversed(replaced):
                (backup / entry).rename(root / entry)
        raise
    return backup


def install_main(morphs=True):
    source = Path.cwd()
    try:
        version = source_version(source)
        root = choose_install_root()
        print("Target: " + str(root))
        load_game_settings()
        game = Path(settings[gamedir])
        if not (game / "common" / "genes").is_dir() or not (game / "gfx").is_dir():
            raise ValueError("Invalid CK3 game directory. Remove settings.pkl and retry.")
        selections = {mod: choose_mod_paths(mod) for mod in INSTALL_MOD_NAMES}
        if not any(selections.values()):
            if input("All compatibility mods skipped. Install/update vanilla base anyway? [y/N]: ").strip().lower() != "y":
                print("Installation cancelled; no mod files changed.")
                return
        cfp_cbo_patch = (choose_cfp_cbo_patch(root)
                         if selections["CBO"] and selections["CFP"] else [])
        print("\nThe following mods will be installed/refreshed (existing copies will be backed up):")
        for name in [BASE_MOD_NAME] + [INSTALL_MOD_NAMES[m] for m in INSTALL_MOD_NAMES
                                      if selections[m]]:
            print("  " + str(root / name))
        if input("Install now? [y/N]: ").strip().lower() != "y":
            print("Installation cancelled; no mod files changed.")
            return
        # All generation completes before any installed copy is replaced.
        with tempfile.TemporaryDirectory(prefix="skimpy-stage-", dir=str(root.parent)) as directory:
            stage = Path(directory)
            names = stage_install(source, stage, root, version, game, selections, cfp_cbo_patch, morphs=morphs)
            backup = publish_install(stage, root, names)
        print("\nInstalled under: " + str(root))
        for name in names:
            print("  " + name)
        if backup:
            print("Backup: " + str(backup))
        print("Enable the base mod, then CBO Compatibility if using CBO, then the appropriate CFP/other compatibility mod after its dependencies. Disable unused compatibility mods.")
    except (OSError, ValueError) as exc:
        raise SystemExit("Installation error: " + str(exc))


def legacy_main():
    load_game_settings()
    game_dir = input(
        "Enter the path to the game directory to make compatible files for, or leave blank to use the game directory.\n"
        "This can be used to specify a mod, e.g.\nCFP: C:/Program Files (x86)/Steam/steamapps/workshop/content/1158310/2220098919\n"
        "CBO: ../char_body_overhaul\n")
    if game_dir.strip() == "":
        game_dir = None
    for relative, scope in FILES:
        create_combined_compatible_file(relative, scope, game_dir)


def main():
    parser = argparse.ArgumentParser(description="Generate CK3 compatibility files")
    parser.add_argument("--install", action="store_true", help="Select mods, generate and install local CK3 mods")
    parser.add_argument("--skip-morphs", action="store_true", help="Install generated definitions only; retain original meshes (use for untested body mods)")
    args = parser.parse_args()
    if args.skip_morphs and not args.install:
        parser.error("--skip-morphs requires --install")
    if args.install:
        install_main(morphs=not args.skip_morphs)
    else:
        legacy_main()


if __name__ == "__main__":
    main()
