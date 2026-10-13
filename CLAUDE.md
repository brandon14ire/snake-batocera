# CLAUDE.md: Snake for Batocera

## Objective
A polished Snake game in Python and Pygame for **Batocera Linux on a Raspberry Pi 4/5**, played on a TV with a **controller** (keyboard as a development fallback). The look must follow `Snake Game.dc.html`, **variant 1b "Line"**, and the Modernist design system in `_ds/`. The game must be deployable by copying one folder. The full approved plan is in `~/.claude/plans/pasted-content-id-9373-pygame-glowing-twilight.md`.

## Workflow rules (from the user)
- Implement **only the milestone the user explicitly requests**, then STOP and wait.
- Never modify the design files: `Snake Game.dc.html`, `support.js` and `_ds/`.
- Update this file after every milestone so it reflects the **actual** state.
- Don't claim Batocera compatibility for anything not tested on the device.

## Stack and constraints
- Python 3 and pygame 2. The game code uses only the **classic pygame 2.0 API subset**: no pygame-ce-only APIs such as `pygame.Window`, `FRect` or `pygame.typing`, and newer constants are reached through a guarded `getattr`.
- **Python 3.9 syntax** at most (no `match`, no `X | Y` annotations). Check with `ast.parse(..., feature_version=(3, 9))`.
- **Standard library only** at runtime. Tests use `unittest` (no pytest).
- Development uses pygame-ce 2.5.8 in `.venv` with Python 3.14. **Classic pygame 2.6.1** (the version Batocera builds, from `python-pygame2.mk`) is tested in `.venv-classic` with Python 3.12 from `uv` (installed under `.uv-python/`; both git-ignored; setup commands in the README). The whole suite passes in both; screenshots differ by under 0.2% of pixels (text antialiasing).

## Architecture (`snake/` is the deployable folder)
- `snake.pygame`: launcher. Sets `dont_write_bytecode`, adds its own folder to `sys.path`, calls `main()`.
- `snake.pygame.keys`: Batocera evmapy (pad-to-keyboard) mapping for this game. Batocera merges keys files per trigger, first file wins, and `{rom}.keys` comes first, so this overrides every button in the system `pygame.keys`: D-pad/left stick → arrows, A/X/Y → Enter, B/Select → Backspace, Start → Space, hotkey/L/R/L2/R2/L3/R3 → F13 (ignored). No button maps to Esc, so with the keyboard ignored on Batocera there are no duplicate presses, and if SDL couldn't see the pad the keys alone still drive the game. The right stick stays Batocera's mouse (harmless; the cursor is hidden).
- `media/snake.png`: 1280×720 gameplay image for EmulationStation (`tools/screenshot.py --media`).
- `snake_game/config.py`: paths resolved from `__file__`, board size, settings defaults and validation, `on_batocera()` (`/userdata` exists), `save_dir()`.
- `snake_game/storage.py` leaderboard storage (added at the user's request: "saved to a database"): `LeaderboardDB` keeps it in **SQLite**, `leaderboard.db` in the save folder, table `players(name TEXT PRIMARY KEY, best, games, last_played)`, `PRAGMA synchronous = FULL`, a connection per load/save, and each save is one transaction (DELETE + INSERT all rows). `Store.leaderboard_backend` is "sqlite" or "json". Fallbacks: `sqlite3` not importable (Python built without it) or any sqlite error → `leaderboard.json` for the session, with a warning. A file that isn't a database → renamed `leaderboard.db.corrupt` and a fresh one started. An empty DB next to an older `leaderboard.json` → imported at start-up (`Session` saves straight away when `store.import_pending`) and the JSON renamed `*.imported`. `--info` and the start-up log say which backend is in use.
- `snake_game/storage.py`: log setup (`snake.log`, overwritten each launch), `read_json`, atomic `write_json` (temp file + fsync + `os.replace`; failures logged, return False). `Store(dir)`: `load_best`/`save_best` (`highscore.json`, invalid → 0, clamped to 9999) and `load_settings`/`save_setting` (`settings.json`, keeps unknown keys). `MemoryStore` for tests.
- `snake_game/leaderboard.py` (pure, no pygame): `clean_name()` (upper-case, A–Z 0–9 space `-` `.`, spaces collapsed, max 10), `Player` (name, best, games, last_played), `Leaderboard` (`add`: one entry per name, case-insensitive; `remove(name)`, `rename(old, new)` → None or a message (refuses an empty name or one another player has), `record(name, score)` → `Result` with previous best, `personal_best`, rank and total; `ranked()` best first, ties by fewer games then name; `recent()` most recently played first; `from_json` drops malformed or duplicate entries; capped at 100 players, dropping the longest unplayed). Saved via `Store.load_leaderboard`/`save_leaderboard` (see storage.py).
- `snake_game/audio.py` (music on/off tracks the requested state, not `get_busy()`, so a quick off-on toggle during the fade-out works): `pre_init()` (44100 Hz, 512-sample buffer, before `pygame.init()`), `Audio` (loads `assets/sounds/*.wav`, per-effect volumes, music as a looping `Sound` on reserved channel 0; any mixer or file failure → silent with a warning), `SilentAudio` (tests; records `played`).
- `snake_game/theme.py`: colour tokens (alpha colours pre-blended to solid), `Fonts` (Archivo with default-font fallback), `Text` (rendering with letter-spacing and tabular digits; LRU cache capped at `MAX_CACHED` = 400 entries, because the timer creates a new string every second and an unbounded cache grew ~88 MB per hour of play).
- `snake_game/layout.py`: `Layout(w, h)` and every screen rectangle. `px()` = design px × 1080/640 × (h/1080). `text_px()` applies a 22px TV minimum at 1080.
- `snake_game/render.py`: pure geometry for the line snake, food and wrap cues; board and header drawing primitives; `walk()` (port of the design's path helper).
- `snake_game/rules.py` (pure, no pygame): `Game` holds the snake (deque, head first), wrap movement, the two-slot turn buffer checked against the last *queued* direction, fixed-timestep `update(dt)` returning events (`moved`/`ate`/`died`/`won`), food spawning on free cells only, 10 points per food, an elapsed timer, and a full board as a win. Speed: `speed_for(foods)` = 4 + 0.2 per food, capped at 15 (reached after 55 foods, score 550); `update()` re-reads the speed every step. Changed after M6 at the user's request ("much slower" start, gradual increase); it was 7 + 0.5 per 5 foods.
- `snake_game/input.py`: `InputManager` turns pygame events into `Action`s (`MOVE` with a vector that may be diagonal, `CONFIRM`, `BACK`, `PAUSE`, `RESTART`, `QUIT`, `PAD_ADDED`/`PAD_REMOVED`; each has `source` "key"/"pad" and `repeat`). Per device: SDL GameController (`pygame._sdl2.controller`, guarded) or raw joystick with the `controls.json` mapping. Also: hat/stick handling, stick hysteresis including diagonals (`stick_direction`), `resolve()` (diagonal → perpendicular to heading), 80 ms de-duplication of identical actions, menu auto-repeat (350/120 ms) from `tick()`, Select+Start held 500 ms → `QUIT`, hot-plug by `instance_id`, `load_controls()` validation. Takes an injectable `clock` for tests.
- `snake_game/states.py`: `Session` (current state, `store`, `audio`, best/saved_best, music setting, last-used device for hints; `commit_best()` on every `switch()` and on `quit()`), `Menu` (focus list that wraps; "turn" sound on move), `MenuState` (Start game / Music: On-Off / "Exit to Batocera" on Batocera, "Quit" elsewhere), `PlayState` (turn/eat sounds, header `flash` timers), `PauseState` (Resume / Restart / Main menu; disconnect and reconnect banners), `GameOverState` (0.9 s death hold with blinking head and input ignored; then, if the score is above 0, `PlayerSelectState`; then the red poster with Play again / Main menu; `finish(name)` records the game and returns to the poster; `stats()` shows Score/Personal best/Rank/Time when saved under a name), `PlayerSelectState` ("Who played?": players most recent first with the last one focused, then "+ New player" and "Don't save" pinned below), `NameEntryState` (`wants_text = True`; on-screen keyboard `KEY_ROWS` in QWERTY order on an even, unstaggered 10-key grid (1–0 / Q–P / A–L and `-` / Z–M, `.`, Space, Del) plus a Done row, starting on Q, column remembered across the Done row; pad A types, B deletes or goes back when empty, Start = Done; keyboard typing via TEXT actions, Enter = Done, Esc = back), `LeaderboardState` (ranked table, up/down scroll, A/B/Enter/Esc back; the hidden `SECRET` action opens `SecretMenuState`), `SecretMenuState` (players ranked + pinned "Back to leaderboard"; `refresh(focus, message)` after changes), `PlayerOptionsState` (dialog over it: Rename / Remove / Cancel), `ConfirmRemoveState` ("Remove TOM?", Cancel focused). `NameEntryState` is generic: `back`, `on_done(name)` → None or a message to show, `name` (pre-fill), `header`, `kicker`, `title`, `lines`; used for new players and for renaming. `Session` also holds `leaderboard`; its overall `best` is the higher of `highscore.json` and the leaderboard's top score. States expose `handle(action)`/`update(dt)` (both return "needs redraw") and `draw(surf, text, lay)`.
- `snake_game/screens.py`: pure drawing. `draw_frame()` (the start screen's two-column frame: header with a label/value, left column rule, controls strip; shared by the start, picker, name-entry and leaderboard screens), `_intro()` (kicker, display title, body), `draw_player_select`, `draw_name_entry` (name field with red caret, keyboard grid, geometric space-bar glyph), `draw_leaderboard` (ruled table, `.table`-style 1px row rules), `draw_list_row`, `list_window()` (scroll offset). The start menu's buttons after the first are compact (10px padding) so four items fit. `play_layer()` (cached per resolution: ground, header frame and labels, pause icon, board + grid), `draw_start`, `draw_play` (blits the layer, then stat values, flashes, snake, food, wrap cues, footer; `flash`, `head` colour, `show_board`, footer text), `_arrow` (geometric arrow when the fallback font lacks "→"), `draw_footer`, `draw_button`/`draw_buttons` (styles "ground"/"surface"/"accent"; focused = filled + arrow + 2px focus ring offset 2px), `draw_dialog` (neutral-900 50% backdrop, cached shadow-lg approximation, surface panel), `draw_poster` (game-over red field), `draw_banner` (footer-band notice above the backdrop).
- `tools/gen_sounds.py`: deterministic stdlib synthesis of eat/turn/select/gameover/newbest and a seamless 16 s music loop (22050 Hz mono WAVs, ~0.8 MB total).
- `snake_game/input.py` secret combo (added at the user's request): `SECRET` action from holding L+R for `SECRET_HOLD_MS` = 2000 on a pad (SDL buttons 9/10; raw joystick `"l": [4]`, `"r": [5]` in `controls.json`), via the generic `CHORDS` table that also holds Select+Start → QUIT; or Ctrl+Shift+A on a keyboard (accepted even when the keyboard is otherwise ignored and in text mode). Only `LeaderboardState` reacts to it.
- `snake_game/input.py` text mode: while the current state has `wants_text`, `App.handle` sets `InputManager.text_mode`; then letters, digits, space, `-` and `.` produce `TEXT` actions (never de-duplicated) instead of WASD steering, R restart or P/Space pause. Arrows, Enter, Backspace and Esc keep their meanings.
- `snake_game/main.py`: `Display` (fallback chain: SCALED fullscreen + vsync → SCALED fullscreen → fullscreen at the logical size (real mode change, TV scales) → fullscreen at desktop size with manual scaling → window with manual scaling; draws straight to the window when it matches the logical size; manual scaling uses pixel doubling for exact 2×/3× and smoothscale otherwise; safe-margin letterboxing), `Perf` (loop/redraw statistics; whole-session summary always logged at exit, every 10 s with `--perf` or `"perf_log": true`), `App` (`step(dt)` = events → `InputManager` → state update → redraw if dirty; `run()` = `step` + `clock.tick(60)`; frame dt capped at 0.25 s), crash screen (`CRASH_SECONDS` read at call time), CLI, SIGTERM/SIGINT handlers.
- `snake/controls.json`: shipped controller settings (same values as the built-in defaults, with help text).
- `tools/profile.py`: draw time of every screen (median/worst), a live game, a pause focus move and the 1080→720 scale.
- `tools/soak.py`: long bot runs of the real `App` (fast simulated time, or `--realtime` through the 60 fps loop) with memory sampled every minute.
- `tools/build_dist.py`: `snake/` → `dist/snake/` (+ `--zip` → `dist/snake.zip` with a `snake/` folder inside). Excludes `save/`, `__pycache__`, `*.pyc`, `._*`, `.DS_Store`, `*.tmp`, `*.log`; fails if a `REQUIRED` file is missing, an unexpected file type appears, or a text file has CRLF, invalid JSON or non-3.9 syntax. Standard library only (plain `python3` works).
- `main.info()` / `--info`: diagnostics without opening a window (versions, save folder writability, settings, best, missing files, GameController support, each pad and whether SDL recognises it, audio). For the device checklist over SSH.
- `DEVICE_TEST.md`: the 17-step on-device checklist for the user, with the expected log lines.

## Key decisions
- Logical canvas is 1920×1080 (or 1280×720 via `render_height`). The design's 3:2 layout is adapted to 16:9.
- The gameplay board is **32×17** cells, with cell = 48px at 1080 and 32px at 720. The board is centred with equal margins, and the header pause cell spans the right margin so its rule lines up with the board edge.
- Start screen: two equal columns; the demo board keeps the design's 12×14 cells.
- Edges **wrap** (from the design), so only self-collision kills.
- Line snake: stroke = 10/28 of a cell (rounded so it centres exactly), red head inset 4/28, red food the same size as the stroke. Wrap stubs are drawn to the board edges, and red wrap-cue bars sit outside the board on crossed rows and columns.
- The grid line at the board's left and top edges is skipped, so the frame looks even on all four sides.
- TV legibility: small design labels (11–12px) are raised to 22px at 1080.
- Growth is one cell per food. Game over freezes the board as it was before the fatal move.
- Saves go to `/userdata/saves/pygame/snake/` on Batocera and to `snake/save/` in development.
- Only the **Esc key itself** (`Action.escape`) quits from the main menu. Backspace and pad B/Select are BACK but never quit, because Batocera's pad-to-keyboard turns B/Select into Backspace via `snake.pygame.keys`.
- Exit: main menu → Exit, Esc on the main menu, Select+Start held 0.5 s, Alt+F4 (what Batocera's Hotkey+Start sends), window QUIT and SIGTERM (verified: logs "Signal 15", exit code 0).
- Input mapping (SDL controller): D-pad/left stick steer, A/X/Y confirm, B back, Select back, Start pause. Keyboard: arrows/WASD, Enter confirm, Space/P pause, Esc back (pauses in play, quits on the main menu), R restart.
- During play only Start (or Space/P/Esc on the keyboard) pauses; a pad's B/Select doesn't.
- Keyboard while a pad is connected: **ignored on Batocera** (except Esc), **allowed elsewhere** so the laptop keyboard always works for testing. `controls.json` `"keyboard_with_pad"`: `"auto"` (default) / `"ignore"` / `"allow"`.
- Auto-pause when the **last** pad disconnects during play; reconnecting clears the notice but stays paused until the player resumes.
- Control hints (start screen strip, play footer) show pad labels while a pad is connected, unless the keyboard was used last.
- Space on the main menu and game-over menu activates the focused item (so Start on a pad does too); in the pause menu it resumes.
- Game over is the system's one sanctioned red field: the board frame area turns accent red, ground-coloured display title, a ruled stats row (Score/Best/Time/Length; on a new best: New best in an ink cell + Previous best), ink-filled focused button.
- Pause is the system's dialog: neutral-900 at 50% backdrop, surface panel, title "Paused", resume hint, full-width stacked buttons.
- Score feedback: the header Score cell fills red for 0.25 s on each food; the Best cell flashes once when the old best is passed (only if there was one).
- The best score is committed on every state change and on quit, so it survives an abandoned game; it isn't written on every food.
- Music plays in menus and in play (not paused on the pause screen). Turn sound is quiet (0.25) because it plays on nearly every turn.
- Leaderboard (added after M6 at the user's request): one row per player, not per game, so it can't be spammed; ask "Who played?" after every game scoring above 0; returning players are one press (last player preselected); names upper-case arcade style, max 10; typing an existing name merges into it.
- Crash: the traceback is logged and an error screen shows for 5 s or until a key/button is pressed; exit code 1.

## Milestones
| # | Milestone | Status |
|---|---|---|
| 1 | Foundation and design recreation | **Done** |
| 2 | Core Snake gameplay | **Done** |
| 3 | Controller input and game states | **Done** (real-pad test pending, see below) |
| 4 | UI polish, audio, progression, high scores | **Done** |
| 5 | Testing, reliability, optimisation | **Done** |
| 6 | Batocera packaging and deployment | **Packaging done; on-device checklist pending (user)** |

**Next step: the user runs `DEVICE_TEST.md` on the Pi and sends back the results, `--info` output and `snake.log`.** Record the results in "Device test results" below and claim compatibility only for steps that passed. No further milestone is planned after M6; fixes found on the device are follow-up work, only if the user asks.

## Verification commands
- `.venv/bin/python -m unittest discover tests`: 209 tests after the secret menu (both pygame flavours). A 3-hour fast soak (`--seed 5`, which reaches the secret menu) plateaus at 93 MB once the text cache reaches its 400-entry cap. 197 tests after moving the leaderboard into SQLite (both pygame flavours; `StoreTest` in `test_leaderboard.py` covers the database, import, damaged file, rollback, no-sqlite and read-only cases). 190 tests after the leaderboard feature (both pygame flavours), adding `test_leaderboard.py`, `LeaderboardFlowTest` in `test_states.py`, text mode in `test_input.py` and an end-to-end typed name in `test_app.py`. 164 tests, all passing at the end of M6 (about 17 s), and the same suite passes with `.venv-classic/bin/python` (classic pygame 2.6.1). M6 added `test_build.py` (junk excluded, problems reported, built copy runs `--info` from `/`), the `snake.pygame.keys` checks in `test_input.py`, `--info` in `test_app.py`, and Esc-only quitting in `test_states.py`.
- `python3 tools/build_dist.py --zip`: builds `dist/snake/` (26 files, 1.5 MB) and `dist/snake.zip`.
- M5 baseline: 157 tests (about 17 s). M5 added `test_smoke.py` (the `Driver` bot plays 20 000 frames through every state including disconnect and game over, seeded and repeatable; frame-stall cap), `test_faults.py` (launches a copy of the game in a subprocess with fonts/sounds/`controls.json` deleted, corrupt saves and controls, and forced errors in draw and update → exit 1, crash screen, traceback in log), display sizes and `Perf` in `test_app.py`, the bounded text cache in `test_theme.py`, the quick music toggle in `test_audio.py`. `test_storage.py` (corrupt/missing/read-only saves, atomic writes), `test_audio.py` (dummy driver, missing files, mixer failure), speed ramp in `test_rules.py`, persistence/sounds/flash/death hold in `test_states.py`. `test_rules.py` covers the rules; `test_input.py` covers action translation (hat diagonals, stick hysteresis, de-duplication, keyboard policy, exit chord, hot-unplug, `controls.json` parsing including bad JSON) with synthetic events and a fake clock; `test_states.py` covers every menu and state transition including auto-pause; `test_play.py` includes a scripted bot that plays through real key events; `test_app.py` drives the App with real events.
- `.venv/bin/python tools/screenshot.py --out <dir>`: PNGs of start (keyboard and pad hints), play, play with score flash, pause, disconnected, reconnected, dying (blink), game over, game over with new best and board cleared, at 1080 and 720.
- `.venv/bin/python tools/profile.py`: draw times (see "Performance" below).
- `.venv/bin/python tools/soak.py --minutes 60` (fast) or `--minutes 10 --realtime`.
- `python3 tools/gen_sounds.py`: regenerates `snake/assets/sounds/*.wav` (deterministic).
- M4 end-to-end check (done): best score and music setting persist across two launches; read-only save dir plus a nonexistent `SDL_AUDIODRIVER` still play and exit 0 with warnings in the log.
- Play: `.venv/bin/python snake/snake.pygame --windowed` (add `--screen play` to skip the menu).
- Run from any directory: `cd / && <repo>/.venv/bin/python <repo>/snake/snake.pygame --windowed`.

## Batocera assumptions
Confirmed from the Batocera source (`batocera-linux/batocera.linux`, master, read during M6) and the wiki:
- The `pygame` system scans `/userdata/roms/pygame/` for `.pygame` files (`pygame.emulator.yml`).
- Launch: `pygame <rom>` (`/usr/bin/pygame` is a symlink to `python`) with the working directory set to the rom's folder (`batocera_launch/emulators/pygame.py`). No extra arguments.
- Exit hotkey context sends **Alt+F4**.
- Batocera builds **classic pygame 2.6.1** (`python-pygame2.mk`) with SDL2, SDL2_image, SDL2_ttf and SDL2_mixer. Its `_sdl2.controller` module exists in 2.6.1 (checked locally).
- pad-to-keyboard: evmapy with `/usr/share/evmapy/pygame.keys` (Start → Enter, Select → Space, A/B/X/Y → letter keys, R → `r`, R2 → `s`, D-pad → arrows, left stick → keypad 2/4/6/8, right stick → mouse). evmapy runs with `grab: False`, so SDL still sees the pad. A `{rom}.keys` file next to the rom is merged first (per trigger, first wins).
- Batocera's own sample pygame game, pygun, lives in a subfolder (`roms/pygame/pygun/pygun.pygame`); sample media go in `roms/pygame/images/`, and the sample `gamelist.xml` format matches the README snippet.
- Batocera master's evmapy has a Python 3.14 patch, so current images may run Python 3.14; the game's code is 3.9+ syntax, which covers it.

**Not yet verified on the device** (all in `DEVICE_TEST.md`):
- the actual Batocera, Python and SDL versions on the user's Pi; Pi 5 support;
- SCALED and vsync on KMSDRM, and which display mode is chosen;
- how EmulationStation shows the `snake` subfolder;
- that evmapy is active for pygame by default, and that `snake.pygame.keys` is picked up (no doubled menu moves either way);
- that the user's pad is recognised by SDL's GameController database;
- whether Batocera's Python includes the `sqlite3` module (the SQLite C library is in the image for MAME and others, but no Batocera config enabling `BR2_PACKAGE_PYTHON3_SQLITE` was found). Without it the leaderboard silently uses `leaderboard.json`; `--info` reports which;
- HDMI audio;
- frame timing on the Pi (`perf_log`);
- the `S31emulationstation` init script name used in the README's gamelist instructions.

## Device test results
Not run yet. Fill in from the user's `DEVICE_TEST.md` results (step, pass/fail, notes), plus the Batocera version, Pi model, `--info` output summary and the `Display:`/`Perf` log lines.

## Performance (development PC: Ryzen 7 5700U, pygame-ce 2.5.8)
Median draw time per redraw, `tools/profile.py`, before → after M5 caching:
| Redraw | 1080p | 720p |
|---|---|---|
| Live play (each move) | 1.8 → 1.2 ms | 0.8 → 0.45 ms |
| Pause, moving focus | 6.5 → 1.7 ms | 3.3 → 0.9 ms |
| Start screen, game-over poster | ~2.2–2.4 ms | ~1.2 ms |
| First pause frame (backdrop) | 6.5 ms (once) | 3.3 ms |
| Manual scale 1080p → 720p window (dev only) | 5.7 ms | n/a |

All are well under the 8 ms target here. A Pi 4 is roughly 5–8× slower per core, so live play should cost about 6–10 ms per move at 1080p; `render_height: 720` roughly halves it. Only redraws cost anything: the loop draws when something changed (7–15 moves/s plus the timer), not 60 times a second. **Not yet measured on the Pi** (use `"perf_log": true`).

Soak runs (headless, dummy drivers, no exceptions in any run):
- `tools/soak.py --minutes 60` (fast): 351 games, 78 game overs, all five states reached; memory flat at 79 MB after the first minute; text cache 207/400.
- `tools/soak.py --minutes 10.5 --realtime` through the real 60 fps loop: 74 games, 9 game overs; 61.7 loops/s (pygame's `tick(60)` rounds its delay to whole milliseconds, so slightly over 60), 3 late frames out of ~38 900 (worst 39 ms); 4 631 redraws averaging 1.9 ms; the worst redraw (38 ms) is the first one, which loads fonts and builds the cached layers; memory flat at 79 MB.

## Known issues and risks
- In the Claude Code sandbox, SDL's default X11 driver hangs in `set_mode` because the sandbox's private `/tmp` has no X11 socket. Use `SDL_VIDEODRIVER=wayland` or `dummy` when testing from Claude. This is not a game bug.
- **No physical controller has been tested yet.** None was connected to the development PC during M3, so the controller paths were verified only with synthetic SDL events. The M3 acceptance item "manual test with a real pad" is still open: the user needs to plug in a pad and run through it (steer, menus, pause, unplug/replug, Select+Start exit).
- **The sounds haven't been listened to by a person yet**; only their levels and loop seam were checked numerically. They may need tuning to taste (`EFFECTS` volumes in `audio.py`, the synthesis in `tools/gen_sounds.py`).
- With a read-only save directory, every state change retries the save and logs a warning (harmless, but noisy in the log).
- SCALED fullscreen (the GPU path, including 4K TVs) can't be exercised with the dummy driver and wasn't run fullscreen on the development desktop; it is verified only on the device in M6. The manual-scaling fallbacks are tested at 1280×720, 1366×768, 1920×1080, 3840×2160 and 1024×768 windows.
- With the fallback font, the hero "Snake" sits a little off its intended line (different metrics). Acceptable for an emergency fallback.
- M5 bug list: all found bugs fixed (unbounded text cache, quick music re-toggle, missing arrow glyph in the fallback font, non-repeatable smoke runs). Nothing deferred.
- Version control: this project has its own git repository in `Snake/` (branch `main`), pushed to the user's **private** GitHub repository `snake-batocera`. Commits use the user's GitHub noreply email (set in this repo's local config only). The user's home directory (`/home/brandon`) is a separate, uncommitted git repository; never commit there. The GitHub CLI is installed at `~/.local/bin/gh`. Commit or push only when the user asks.
