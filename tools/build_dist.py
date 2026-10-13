"""Build the deployable folder: snake/ -> dist/snake/ with runtime files only.

    python tools/build_dist.py [--zip]

Copies the game, leaving out saves, logs, bytecode and OS clutter, then
checks the result: every required file present, nothing unexpected, Python
3.9-compatible syntax, LF line endings, valid JSON. With --zip it also writes
dist/snake.zip (containing the snake/ folder) for copying by USB stick.

Copy dist/snake/ to /userdata/roms/pygame/snake/ on Batocera (see README).
"""

import argparse
import ast
import fnmatch
import json
import os
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "snake")
OUT = os.path.join(ROOT, "dist")

EXCLUDE_DIRS = {"save", "__pycache__"}
EXCLUDE_FILES = ["*.pyc", "*.pyo", "._*", ".DS_Store", "Thumbs.db", "*.tmp", "*.log", "*~"]
ALLOWED_EXTENSIONS = {".py", ".pygame", ".keys", ".json", ".ttf", ".txt", ".wav", ".png"}
TEXT_EXTENSIONS = {".py", ".pygame", ".keys", ".json", ".txt"}

REQUIRED = [
    "snake.pygame",
    "snake.pygame.keys",
    "controls.json",
    "media/snake.png",
    "assets/fonts/Archivo-Regular.ttf",
    "assets/fonts/Archivo-SemiBold.ttf",
    "assets/fonts/Archivo-ExtraBold.ttf",
    "assets/fonts/OFL.txt",
] + ["assets/sounds/%s.wav" % n for n in
     ("eat", "turn", "select", "gameover", "newbest", "golden", "boost", "slow", "ghost",
      "music")] + [
    "snake_game/%s.py" % m for m in
    ("__init__", "audio", "config", "input", "layout", "leaderboard", "levels", "main", "render",
     "rules", "screens", "states", "storage", "theme")]


def excluded(name):
    return any(fnmatch.fnmatch(name, pattern) for pattern in EXCLUDE_FILES)


def copy_tree(src, dest):
    """Copy runtime files; returns their paths relative to dest (POSIX style)."""
    copied = []
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS and not excluded(d))
        rel_dir = os.path.relpath(dirpath, src)
        for name in sorted(filenames):
            if excluded(name):
                continue
            rel = os.path.normpath(os.path.join(rel_dir, name))
            target = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(os.path.join(src, rel), target)
            copied.append(rel.replace(os.sep, "/"))
    return copied


def check(dest, files):
    """Problems with the built folder, as a list of messages (empty = good)."""
    problems = []
    for rel in REQUIRED:
        if rel not in files:
            problems.append("missing required file: " + rel)
    for rel in files:
        path = os.path.join(dest, rel)
        ext = os.path.splitext(rel)[1]
        if rel.endswith(".pygame.keys"):
            ext = ".keys"
        if ext not in ALLOWED_EXTENSIONS:
            problems.append("unexpected file: " + rel)
            continue
        if ext in TEXT_EXTENSIONS:
            with open(path, "rb") as fh:
                data = fh.read()
            if b"\r\n" in data:
                problems.append("Windows line endings: " + rel)
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                problems.append("not UTF-8: " + rel)
                continue
            if ext in (".py", ".pygame"):
                try:
                    ast.parse(text, rel, feature_version=(3, 9))
                except SyntaxError as exc:
                    problems.append("not Python 3.9 syntax: %s (%s)" % (rel, exc))
            elif ext in (".json", ".keys"):
                try:
                    json.loads(text)
                except ValueError as exc:
                    problems.append("invalid JSON: %s (%s)" % (rel, exc))
    return problems


def make_zip(dest, files, zip_path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in files:
            zf.write(os.path.join(dest, rel), "snake/" + rel)


def build(src=SRC, out=OUT, zip_too=False):
    """Build out/snake from src. Returns (files, problems)."""
    dest = os.path.join(out, "snake")
    # If the game was run from dist/snake on this computer, it saved scores
    # and settings in dist/snake/save: keep them across rebuilds. They are
    # never part of the build (copy_tree skips save/, and the zip only holds
    # the copied files).
    save = os.path.join(dest, "save")
    kept = None
    if os.path.isdir(save):
        kept = os.path.join(out, ".save-kept")
        if os.path.exists(kept):
            shutil.rmtree(kept)
        os.replace(save, kept)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    if kept:
        os.replace(kept, save)
    files = copy_tree(src, dest)
    problems = check(dest, files)
    if zip_too and not problems:
        make_zip(dest, files, os.path.join(out, "snake.zip"))
    return files, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zip", action="store_true", help="also write dist/snake.zip")
    parser.add_argument("--out", default=OUT, help="output folder (default: dist/)")
    args = parser.parse_args()

    files, problems = build(out=args.out, zip_too=args.zip)
    dest = os.path.join(args.out, "snake")
    if problems:
        print("Build FAILED:")
        for p in problems:
            print("  " + p)
        return 1
    size = sum(os.path.getsize(os.path.join(dest, f)) for f in files)
    print("Built %s: %d files, %.1f MB" % (dest, len(files), size / 1e6))
    if args.zip:
        print("Zip:  %s" % os.path.join(args.out, "snake.zip"))
    print("Install: copy the folder to /userdata/roms/pygame/snake/ on Batocera, e.g.")
    print("  scp -r %s root@batocera.local:/userdata/roms/pygame/" % dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
