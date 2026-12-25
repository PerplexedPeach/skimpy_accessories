import os
import pickle
import re

UTF8_BOM = u'\ufeff'
settings_file = "./settings.pkl"
# load settings if it exists, otherwise create an empty dictionary for it
if not os.path.exists(settings_file):
    settings = {}
else:
    with open(settings_file, 'rb') as f:
        settings = pickle.load(f)

gamedir = "gamedir"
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


def create_combined_compatible_file(relative_path, enclosing_scope_name, game_directory=None):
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


game_dir = input(
    "Enter the path to the game directory to make compatible files for, or leave blank to use the game directory.\n"
    "This can be used to specify a mod, e.g.\nCFP: C:/Program Files (x86)/Steam/steamapps/workshop/content/1158310/2220098919\n"
    "CBO: ../char_body_overhaul\n")
if game_dir.strip() == "":
    game_dir = None

# put any other files that need to be made compatible here
create_combined_compatible_file("common/genes/05_genes_special_accessories_clothes.txt", "accessory_genes:clothes",
                                game_dir)
create_combined_compatible_file("common/genes/06_genes_special_accessories_headgear.txt", "accessory_genes:headgear",
                                game_dir)
create_combined_compatible_file("common/genes/07_genes_special_accessories_misc.txt", "accessory_genes:legwear",
                                game_dir)
create_combined_compatible_file("common/genes/CFP_genes_special_accessories_necklaces.txt",
                                "special_accessories_necklace", game_dir)
create_combined_compatible_file("gfx/portraits/portrait_modifiers/00_custom_clothes.txt", "custom_clothes", game_dir)
create_combined_compatible_file("gfx/portraits/portrait_modifiers/00_custom_headgear.txt", "custom_headgear", game_dir)
create_combined_compatible_file("gfx/portraits/portrait_modifiers/00_custom_legwear.txt", "custom_legwear", game_dir)
create_combined_compatible_file("gfx/portraits/portrait_modifiers/CFP_necklaces.txt", "cfp_necklaces", game_dir)
create_combined_compatible_file("gfx/portraits/portrait_modifiers/CFP_custom_necklaces.txt", "custom_necklace",
                                game_dir)
