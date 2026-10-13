# Snake for Batocera

A Snake game in Python and Pygame for Batocera Linux on a TV, played with a
controller. The look follows the design reference `Snake Game.dc.html`
(variant 1b "Line") and the Modernist design system in `_ds/`.

> **Status: Milestone 6 of 6, awaiting the on-device test.** The game is
> complete and packaged. It has been tested on a Linux PC with pygame-ce 2.5.8
> and with classic pygame 2.6.1 (the version Batocera ships), but **not yet on
> a Raspberry Pi running Batocera**. Run the checklist in `DEVICE_TEST.md` to
> confirm it there. See `CLAUDE.md` for what has and hasn't been verified.

## Installing on Batocera

### 1. Build the game folder

On your computer, in this project folder (only Python 3 is needed):

```sh
python3 tools/build_dist.py --zip
```

This creates `dist/snake/`, a clean copy of the game with only the files it
needs to run (about 1.5 MB), and `dist/snake.zip` with the same folder inside.

### 2. Copy it to the Batocera machine

The folder must end up as **`/userdata/roms/pygame/snake/`**, so that the
launcher is at `/userdata/roms/pygame/snake/snake.pygame`. Use any one of these
methods. The Batocera machine must be switched on and on your network.

**Over the network share (easiest).** Batocera shares `/userdata` as `share`:

- Windows: open `\\BATOCERA\share\roms\pygame\` in File Explorer.
- macOS: Finder → Go → Connect to Server → `smb://batocera.local/share`, then
  open `roms/pygame`.
- Linux: open `smb://batocera.local/share/roms/pygame/` in your file manager.

Drag the `dist/snake` folder into `pygame`. If `batocera.local` doesn't work,
use the machine's IP address (Batocera menu → Network Settings).

**With `scp`** (SSH; the default password is `linux`):

```sh
scp -r dist/snake root@batocera.local:/userdata/roms/pygame/
```

**With a USB stick.** Copy `dist/snake` (or unzip `dist/snake.zip`) onto the
stick and plug it into the Pi. Batocera mounts it under `/media/`. Then copy
it into place over SSH:

```sh
ssh root@batocera.local
ls /media/                                   # find the stick's name
cp -r /media/<STICK>/snake /userdata/roms/pygame/
```

### 3. Show it in EmulationStation

In Batocera: **Main menu → Game settings → Update gamelists**. Snake then
appears under the **Pygame** system, inside a `snake` folder (Batocera's own
sample pygame game, pygun, is laid out the same way).

### Optional: picture and description

To give the game a picture and description, add this inside `<gameList>` in
`/userdata/roms/pygame/gamelist.xml` (create the file with `<?xml
version="1.0"?><gameList></gameList>` if it doesn't exist):

```xml
<game>
  <path>./snake/snake.pygame</path>
  <name>Snake</name>
  <desc>Eat to grow. Don't bite yourself. The edges wrap around, so the board never ends.</desc>
  <genre>Arcade</genre>
  <players>1</players>
  <image>./snake/media/snake.png</image>
</game>
<folder>
  <path>./snake</path>
  <name>Snake</name>
  <image>./snake/media/snake.png</image>
</folder>
```

EmulationStation rewrites `gamelist.xml` when it exits, so edit it while
EmulationStation is stopped, for example over SSH:
`/etc/init.d/S31emulationstation stop`, edit, then
`/etc/init.d/S31emulationstation start`. Then run Update gamelists.

### Updating

Build again and copy the new `dist/snake` over the old folder. Your best score
and settings live in a different folder (see below), so they are kept.

### Uninstalling

Delete `/userdata/roms/pygame/snake/` and, to remove your scores and settings
too, `/userdata/saves/pygame/snake/`. Remove the `gamelist.xml` entries if you
added them, then run Update gamelists.

## Controls

| Action | Controller | Keyboard |
|---|---|---|
| Steer / move through menus | D-pad or left stick | Arrow keys or WASD |
| Choose a menu item | A, X or Y | Enter |
| Pause / resume | Start | Space, P or Esc |
| Back (resume from pause, leave game over) | B or Select | Esc or Backspace |
| Restart | Pause menu → Restart | R |
| Secret menu (on the main menu) | Hold L + R for 2 seconds | Ctrl+Shift+A |
| Quit | Main menu → Exit to Batocera, or hold Select+Start for half a second | Esc on the main menu, or Alt+F4 |
| Type a name (after a game) | D-pad to a key, A types, B deletes, Start finishes | Type, Backspace deletes, Enter finishes, Esc goes back |

- Batocera's own exit, **Hotkey+Start**, always works too.
- Holding a direction in a menu repeats after a short delay.
- A diagonal on the D-pad or stick always means "turn": the snake takes the
  direction at right angles to the way it is going.
- During play only Start pauses, so pressing B by mistake doesn't interrupt
  the game.
- If the last controller is unplugged during a game, the game pauses and asks
  you to reconnect. It stays paused after reconnecting until you resume.
- The control hints on screen show controller or keyboard labels, depending on
  which you used last.

### Controllers and Batocera's pad-to-keyboard

Batocera can turn controller buttons into key presses for pygame games
("pad to keyboard"). The game reads controllers directly, so it doesn't need
this. Two things stop it causing double presses:

- On Batocera, the keyboard is ignored while a controller is connected
  (except Esc, which Batocera never sends for a pad).
- `snake.pygame.keys` tells Batocera which keys to send for this game. They
  match the game's own controls (D-pad and stick → arrows, A/X/Y → Enter,
  B/Select → Backspace, Start → Space), so even if the game couldn't see the
  controller directly, the pad would still work.

On any other computer the keyboard always works, so you can test on a laptop
with or without a pad plugged in. Set `"keyboard_with_pad"` in
`controls.json` to `"ignore"` or `"allow"` to override this.

### `controls.json`

The optional file `snake/controls.json` adjusts controller handling. Most pads
are recognised by SDL and need no changes. For pads SDL doesn't recognise, the
`joystick` section gives the raw button, hat and axis numbers (find them with
`evtest` or `jstest`). Its defaults follow Linux's standard numbering
(A=0, B=1, X=2, Y=3, L=4, R=5, Select=6, Start=7), so B goes back just as on a
recognised pad; if B chooses instead on your pad, swap 0 and 1 between
`confirm` and `back`. The `pads` section overrides them for pads whose name
contains the given text. `--info` (see Troubleshooting) shows whether each pad
is recognised. If the file is missing or invalid, the built-in defaults are
used and a warning is written to the log.

## How the game plays

- **Start game** first asks for the **difficulty**: the smaller the board,
  the harder it is. **Easy** is the full 32×17 board, **Medium** 24×13 and
  **Hard** 16×9 (same size cells, so a harder board is physically smaller on
  screen). Your last choice is already selected, so it's one press of A; B goes
  back. Play again and Restart keep the same board.

- The snake starts slowly, at 4 cells a second, and every food makes it a
  little faster (0.2 cells a second more), up to 15 after 55 foods. Each food
  scores 10 points and makes the snake one cell longer; the score flashes red
  when it goes up.
- By default the edges wrap: leaving one side brings you in on the opposite
  side, and red marks outside the board show where the snake is crossing. The
  only way to die is running into your own body.
- With **Edge wrap** turned off in Settings, the edges are walls: the board
  gets a heavier border, and running into an edge ends the game too.
- Moving into the cell your tail is leaving is allowed.
- **Golden apples:** each apple you eat has a 1 in 5 chance of making a
  golden apple appear somewhere free. It's worth **50 points** (five apples)
  and grows the snake by one cell, but it only lasts **5 seconds**: it shrinks
  as its time runs out and blinks in its last second, then vanishes. Pausing
  stops its clock. There's only ever one at a time, and it doesn't add to the
  speed-up.
- **Quick turns:** a turn never waits for the snake to finish crossing a cell
  at its normal pace. Pressed a split second after the snake passed a cell
  (up to 90 ms), it turns at that cell, as if you had pressed in time.
  Pressed later, the snake hurries (up to twice as fast) to the next cell and
  turns there. A turn takes effect about 30 ms after the press on average,
  80 ms at most (it used to be up to 250 ms at the starting speed). The base
  speed and the speed-up don't change.
- **Mazes** (Settings → Mazes, off by default): you start on the open board,
  and each level lasts a random 100–200 more points. Then a new layout of
  obstacles appears (Posts, Bars, Corners, Columns, Rooms, then round again),
  the snake goes back to its starting spot and length, and the game holds
  still for a moment so you can see the new maze. Your score and speed carry
  on. Obstacles are solid blocks that count as walls (even in Ghost mode).
  The header shows the level, and "Level 2 · Bars" appears under the board
  for a few seconds after each change. Every layout fits all three board
  sizes and never blocks off part of the board.
- **Power-ups:** each apple you eat also has a 15% chance of putting a pickup
  on the board for 7 seconds (it blinks just before it goes). Boost, Slow and
  Ghost are equally likely:
  - **Boost** (a dark tile with ▶▶): the snake moves 1.6× faster for 6
    seconds, and apples score **double** while it lasts.
  - **Slow** (a dark tile with an hourglass): the snake moves at about half
    speed for 6 seconds.
  - **Ghost** (a dark tile with a little ghost): for 5 seconds the snake can
    pass through its own body (walls still count), and its body is drawn
    faded. If it wears off while you're still crossing yourself, it lasts
    until you're untangled, so it never ends in an instant crash.

  While one is running, the header shows its name and a bar that empties as
  it wears off. Taking another pickup replaces the running effect. Pickups
  don't grow the snake, and pausing stops their clocks.
- The snake glides smoothly from cell to cell (Settings → Smooth movement).
  The rules still work cell by cell: a turn takes effect at the cell the head
  is moving into, exactly as it looks.
- Up to two turns can be queued between moves, and a turn back the way you came
  is ignored. Quick presses can never reverse the snake into itself.
- When the game ends, the board freezes as it was before the fatal move and
  the snake's head blinks for a moment (buttons are ignored, so a late press
  can't skip the result). Then the board turns into a red results screen with
  your score, best, time and length, and Play again / Main menu. Filling the
  whole board counts as a win ("Board cleared").
- The best score is saved and shown on the start screen and in the header. A
  new best is marked in ink on the results screen, and the Best cell flashes at
  the moment you pass your old best.
- Sound effects play for turning, eating, golden apples, power-ups, menus,
  game over and a new best.
  Background music can be switched on or off in Settings; the choice is
  remembered. If there is no audio device, the game runs silently.

## Leaderboard

The game keeps a list of everyone who has played, each with their own best
score, rather than a list of every game (so it can't fill up with repeats).

There are **six leaderboards**: **Wrap** or **Walls** (Settings → Edge wrap)
times **Easy**, **Medium** or **Hard**. A player keeps one name across all of
them, with a separate best score and game count on each; a board only lists
players who have played it. A game's score always goes on the board it was
played on. The best score in the header is per board too (the start screen
says which, e.g. "WRAP · EASY BEST").

- **After a game that scored something**, the game asks **Who played?** It
  lists the saved names, most recent first, with the last player already
  selected, so a returning player just presses A (or Enter). Choose
  **+ New player** to add a name, or **Don't save** to skip. Games that score
  0 don't ask.
- **Adding a name** uses an on-screen keyboard: move with the D-pad or stick,
  A types the highlighted key, B deletes, Start (or the Done key) finishes.
  On a computer you can simply type and press Enter. Names are up to 10
  characters (A–Z, 0–9, space, `-` and `.`) and are shown in capitals. Typing
  a name that's already saved, in any capitals, uses that player.
- **The results screen** then shows the player's name, their personal best,
  their rank and the time. Beating your own earlier best is marked in ink.
- **Main menu → Leaderboard** shows one board at a time, starting with the
  one you'd play next: every player on it ranked by best score, with how many
  games they've played on it. Two switches at the top show which board it is
  (Wrap | Walls, Easy | Medium | Hard); **left/right** steps through all six;
  up and down scroll; any of A, B, Enter or Esc goes back.
- On **Who played?**, each name shows its best in the mode just played ("—"
  if they haven't played it yet).

### Secret menu: rename or remove players

On the **main menu**, **hold L and R together for 2 seconds** on the
controller, or press **Ctrl+Shift+A** on a keyboard. Nothing on screen hints
that it exists.

- It lists every player with how many games they've played. Choose one to
  see their best on each board they've played, then **Rename**, **Remove** or
  **Cancel**; both apply to the player on every board.
- **Rename** opens the keyboard with the current name filled in. The player's
  best score and games are kept. A name another player already has is
  refused, so two players can't end up with the same name.
- **Remove** asks "Remove TOM?" first, with **Cancel** selected, because it
  can't be undone.
- Changes are saved immediately. B (or Esc) steps back; **Back to
  main menu** leaves the menu.

### Where it's stored

The leaderboard is stored in an **SQLite database**, `leaderboard.db`, in the
save folder (see below), so it survives restarts, reboots and reinstalls. Each
save is a single database transaction, so a crash or power cut leaves either
the previous leaderboard or the new one, never a half-written file. Up to 100
players are kept; beyond that, the one who hasn't played for longest is
dropped.

- If you played an earlier version, its `leaderboard.json` is imported into
  the database automatically on the first launch and renamed
  `leaderboard.json.imported`.
- If the Python on the machine was built without SQLite support, or the
  database can't be opened, the game keeps the leaderboard in
  `leaderboard.json` instead and says so in `snake.log`. `--info` shows which
  one is in use.
- If `leaderboard.db` is ever damaged, it is renamed `leaderboard.db.corrupt`
  and a new, empty leaderboard is started; the game never stops because of it.
- To start the leaderboard again, delete `leaderboard.db` while the game isn't
  running. To look inside it or remove one player, any SQLite tool works, for
  example `sqlite3 leaderboard.db "DELETE FROM scores WHERE name = 'TOM'"`.
- Leaderboards from before the Wrap/Walls split are converted automatically
  the first time the game starts; their scores go on the Wrap board, since
  that was the only mode then.
## Settings

**Main menu → Settings** has five switches. Move to one and press A (or Enter),
or push left/right, to flip it. Changes are saved straight away.

| Setting | On | Off |
|---|---|---|
| Edge wrap | Leaving one side brings you back on the opposite side (the original rule) | The edges are walls; hitting one ends the game. Applies from the next game |
| Smooth movement | The snake glides between cells | It moves a cell at a time. Turn this off if the game stutters on a slow machine: gliding redraws the screen every frame |
| Power-ups | Golden apples and every pickup (Boost, Slow, Ghost) appear | Only normal apples: classic Snake. One switch for all of them. Applies from the next game |
| Mazes | Obstacle layouts that change every 100–200 points | The open board (the default). Applies from the next game |
| Music | Background music plays | Silence (sound effects still play) |

Both are stored, with the options below, in `settings.json` in the save
folder. The file can also be edited by hand:

```json
{ "render_height": 1080, "safe_margin": 0.0, "music": true, "wrap": true, "smooth": true, "extras": true, "mazes": false, "difficulty": "easy", "perf_log": false }
```

- `render_height`: `1080` (default) or `720`. The game draws at this height and
  the GPU scales it to the TV. Use 720 if the game is slow on a Raspberry Pi.
- `safe_margin`: from 0 to 0.1. This is the fraction of the screen left empty
  on each edge, for TVs that crop the picture (overscan).
- `music`: `true` or `false`. The Music switch in Settings writes this; other
  keys in the file are kept.
- `wrap`: `true` (default) or `false`. The Edge wrap switch in Settings writes
  this.
- `smooth`: `true` (default) or `false`. The Smooth movement switch in Settings
  writes this.
- `extras`: `true` (default) or `false`. The Power-ups switch in Settings
  writes this.
- `mazes`: `false` (default) or `true`. The Mazes switch in Settings writes
  this.
- `difficulty`: `"easy"` (default), `"medium"` or `"hard"`: the last choice on
  the Difficulty screen.
- `perf_log`: `true` logs frame statistics to `snake.log` every 10 seconds,
  for checking speed on the device. A summary for the whole session is always
  logged at exit, for example:
  `Perf (whole session): 59.9 loops/s, 3 late (worst 41 ms), 812 redraws averaging 1.2 ms (worst 6.8 ms)`.
  "Late" counts loop passes that took over 25 ms.

### Where data is stored

| Environment | Save folder |
|---|---|
| Batocera | `/userdata/saves/pygame/snake/` (network share: `\\BATOCERA\share\saves\pygame\snake\`) |
| Development | `snake/save/` (ignored by git and by the build) |

| File | Contents |
|---|---|
| `highscore.json` | the best score on each board: `"best"` (Wrap · Easy), `"best_walls"` (Walls · Easy), `"best_wrap_medium"`, `"best_walls_hard"` and so on |
| `leaderboard.db` | the leaderboards: an SQLite database with a `scores` table, one row per player per mode (name, mode, best, games, last_played) |
| `leaderboard.json` | only used if SQLite isn't available (see Leaderboard) |
| `settings.json` | the settings above |
| `snake.log` | log of the last launch (overwritten each time) |

Files are written atomically, so a crash or power cut can't leave a
half-written save. A missing or corrupt file is treated as empty, and if the
folder can't be written the game still plays (the log says why). To reset the
best score, delete `highscore.json`.

## Troubleshooting

Start with the log, `/userdata/saves/pygame/snake/snake.log`, and the
diagnostics, which print versions, controllers, audio and paths without
opening a window:

```sh
ssh root@batocera.local
python /userdata/roms/pygame/snake/snake.pygame --info
```

| Problem | What to try |
|---|---|
| Snake isn't listed | Check the path is `/userdata/roms/pygame/snake/snake.pygame`, then run Update gamelists. |
| It starts and goes straight back to the menu | Read `snake.log`; the error is at the end. |
| "Something went wrong" screen | The game hit an error. The details are in `snake.log`. |
| Slow or jerky | Turn off Settings → Smooth movement, or set `"render_height": 720` in `settings.json`. Set `"perf_log": true` to measure. |
| Picture cut off at the edges | Set `"safe_margin": 0.03` (or up to `0.1`). |
| Controller does nothing | `--info` lists pads. A pad shown as "raw joystick" uses the `controls.json` mapping; adjust its button numbers. |
| Each press counts twice | Check `"keyboard_with_pad"` in `controls.json` is `"auto"` or `"ignore"`. |
| No sound | Check the `Audio` line in `snake.log` and Batocera's audio output setting. The game plays silently if audio fails. |
| Can't get out of the game | Hotkey+Start, or hold Select+Start for half a second. |
| A key or shortcut does nothing | Run with `--debug-keys`, press it, and read `snake.log`: each press is listed with what the game saw and did. |

## Development

Requires Python 3.9 or newer.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python snake/snake.pygame --windowed               # main menu in a window
.venv/bin/python snake/snake.pygame --windowed --screen play # skip the menu
.venv/bin/python snake/snake.pygame                          # fullscreen
```

| Option | Meaning |
|---|---|
| `--windowed` | Run in a window instead of fullscreen |
| `--window WxH` | Window size with `--windowed` (default `1280x720`) |
| `--height 1080\|720` | Logical render height; overrides `settings.json` |
| `--screen start\|play` | Open on the main menu (default), or `play` to start a game straight away |
| `--info` | Print diagnostics and exit (no window) |
| `--perf` | Log frame statistics every 10 seconds |
| `--debug-keys` | Log every key press, its modifiers and what it did, to `snake.log` |
| `--crash-test` | Raise an error after the first frame to check the crash screen |

If the window never appears on a Linux Wayland desktop, try forcing SDL's
Wayland driver: `SDL_VIDEODRIVER=wayland .venv/bin/python snake/snake.pygame --windowed`.

### Testing

```sh
.venv/bin/python -m unittest discover tests      # all tests (headless, about 20 s)
.venv/bin/python tools/screenshot.py --out DIR   # render screens to PNG
.venv/bin/python tools/screenshot.py --media     # regenerate snake/media/snake.png
.venv/bin/python tools/profile.py                # draw time of each screen
.venv/bin/python tools/soak.py --minutes 60      # an hour of bot play, fast
.venv/bin/python tools/soak.py --minutes 10 --realtime  # the real 60 fps loop
python3 tools/gen_sounds.py                      # regenerate the WAV files
python3 tools/build_dist.py --zip                # build dist/snake and dist/snake.zip
```

The tests cover rules, input translation, menus and states, saves, audio,
display scaling at several window sizes, the build, a smoke test where a bot
plays through every screen, and fault injection (deleted fonts, sounds and
`controls.json`, corrupt saves, and forced errors that must show the error
screen and exit with code 1).

**Classic pygame.** The development `.venv` uses pygame-ce, but Batocera ships
classic pygame 2.6.1, which has no wheels for the newest Python. To test
against it, create a Python 3.12 environment with `uv` (kept inside the
project and ignored by git):

```sh
.venv/bin/pip install uv
UV_PYTHON_INSTALL_DIR=$PWD/.uv-python .venv/bin/uv python install 3.12
UV_PYTHON_INSTALL_DIR=$PWD/.uv-python .venv/bin/uv venv -p 3.12 .venv-classic
.venv/bin/uv pip install -p .venv-classic/bin/python pygame==2.6.1
.venv-classic/bin/python -m unittest discover tests
```

The sounds in `snake/assets/sounds/` are synthesised by `tools/gen_sounds.py`
with the Python standard library; the script is deterministic.

### Project layout

```
snake/                the deployable game folder (copied to Batocera)
  snake.pygame        launcher that Batocera runs
  snake.pygame.keys   Batocera pad-to-keyboard mapping for this game
  controls.json       optional controller settings
  snake_game/         game code
  assets/fonts/       Archivo (SIL Open Font License, see OFL.txt)
  assets/sounds/      generated sound effects and music loop
  media/snake.png     picture for EmulationStation
tests/                unit tests
tools/                build, screenshots, profiling, soak runs, sound generator
DEVICE_TEST.md        the on-device checklist
```
