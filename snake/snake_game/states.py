"""Game states: main menu, play, pause, game over, and the leaderboard
screens ("Who played?", name entry, the leaderboard itself).

States receive logical actions from input.py, never raw events.
handle(action) and update(dt) return True when the screen needs redrawing;
draw(surf, text, lay) paints the whole screen.
"""

from . import audio as audio_mod
from . import config, levels, rules, screens, storage, theme
from . import input as inp
from .leaderboard import (MAX_NAME, MODE_LABELS, MODES, Leaderboard, clean_name, mode_for,
                          split_mode)

FLASH_SECONDS = 0.25      # score cell flash after eating
LEVEL_BANNER_SECONDS = 3.0  # "Level 2 · Corners" under the board after a level change
DEATH_HOLD_SECONDS = 0.9  # the frozen board blinks before the game-over poster
BLINK_SECONDS = 0.15


class Session:
    """What the states share: the current state, best score, settings, audio."""

    def __init__(self, pad_count=lambda: 0, rng_factory=None, store=None, audio=None):
        self.state = None
        self.running = True
        self.store = store if store is not None else storage.MemoryStore()
        self.leaderboard = Leaderboard.from_json(self.store.load_leaderboard())
        if getattr(self.store, "import_pending", False):
            # An older leaderboard.json: move it into the database right away.
            self.store.save_leaderboard(self.leaderboard.to_json())
        # One best score per game mode. It also counts the leaderboard, so the
        # two never disagree.
        self.saved_bests = {m: self.store.load_best(m) for m in MODES}
        self.bests = {m: max(self.saved_bests[m], self.leaderboard.top(m)) for m in MODES}
        settings = config.validate_settings(self.store.load_settings())
        self.audio = audio if audio is not None else audio_mod.SilentAudio(settings["music"])
        self.audio.set_music(settings["music"])
        self.wrap = settings["wrap"]  # edges wrap around (off: walls)
        self.difficulty = settings["difficulty"]  # board size, picked before each game
        self.smooth = settings["smooth"]  # the snake glides between cells
        self.extras = settings["extras"]  # golden apples and power-ups
        self.mazes = settings["mazes"]  # obstacle levels
        self._pad_count = pad_count
        self.rng_factory = rng_factory
        self.last_source = "pad"  # which kind of device the player last used

    @property
    def mode(self):
        """The board the next (or current) game is on: edges wrap or walls,
        and the difficulty. Both are only chosen from the main menu, so it
        can't change mid-game."""
        return mode_for(self.wrap, self.difficulty)

    @property
    def best(self):
        """The best score in the current mode."""
        return self.bests[self.mode]

    @best.setter
    def best(self, value):
        self.bests[self.mode] = value

    # -- devices and hints ---------------------------------------------------
    @property
    def pad_connected(self):
        return self._pad_count() > 0

    @property
    def show_pad_hints(self):
        """Pad labels while a pad is connected, unless the keyboard was used last."""
        return self.pad_connected and self.last_source != "key"

    def note(self, action):
        """Track the last device used, for the control hints. True if it changed."""
        source = "pad" if action.kind == inp.PAD_ADDED else action.source
        changed = source != self.last_source
        self.last_source = source
        return changed and self.pad_connected

    def hints(self):
        return screens.PAD_HINTS if self.show_pad_hints else screens.KEYBOARD_HINTS

    def picker_hints(self):
        return screens.PICKER_PAD_HINTS if self.show_pad_hints else screens.PICKER_KEY_HINTS

    def entry_hints(self):
        return screens.ENTRY_PAD_HINTS if self.show_pad_hints else screens.ENTRY_KEY_HINTS

    def difficulty_hints(self):
        return screens.DIFFICULTY_PAD_HINTS if self.show_pad_hints else screens.DIFFICULTY_KEY_HINTS

    def settings_hints(self):
        return screens.SETTINGS_PAD_HINTS if self.show_pad_hints else screens.SETTINGS_KEY_HINTS

    def secret_hints(self):
        return screens.SECRET_PAD_HINTS if self.show_pad_hints else screens.SECRET_KEY_HINTS

    def board_hints(self):
        return screens.BOARD_PAD_HINTS if self.show_pad_hints else screens.BOARD_KEY_HINTS

    @property
    def music(self):
        return self.audio.music_on

    def toggle_music(self):
        on = not self.music
        self.audio.set_music(on)
        self.store.save_setting("music", on)

    def record_player(self, name, score, mode=None):
        """Put a finished game on the leaderboard under `name` and save it."""
        result = self.leaderboard.record(name, score, mode or self.mode)
        if result is not None:
            self.save_leaderboard()
        return result

    def save_leaderboard(self):
        self.store.save_leaderboard(self.leaderboard.to_json())

    def set_difficulty(self, difficulty):
        if difficulty != self.difficulty:
            self.difficulty = difficulty
            self.store.save_setting("difficulty", difficulty)

    def toggle_mazes(self):
        """Takes effect from the next game."""
        self.mazes = not self.mazes
        self.store.save_setting("mazes", self.mazes)

    def toggle_extras(self):
        """Takes effect from the next game."""
        self.extras = not self.extras
        self.store.save_setting("extras", self.extras)

    def toggle_smooth(self):
        self.smooth = not self.smooth
        self.store.save_setting("smooth", self.smooth)

    def toggle_wrap(self):
        """Takes effect from the next game."""
        self.wrap = not self.wrap
        self.store.save_setting("wrap", self.wrap)

    def commit_best(self):
        """Save the best score if it went up. Called on every state change and
        on quit, so a new best survives even an abandoned game."""
        for m in MODES:
            if self.bests[m] > self.saved_bests[m]:
                self.store.save_best(self.bests[m], m)
                self.saved_bests[m] = self.bests[m]

    # -- state changes -------------------------------------------------------
    def switch(self, state):
        self.commit_best()
        self.state = state

    def quit(self):
        self.commit_best()
        self.running = False

    def new_game(self):
        rng = self.rng_factory() if self.rng_factory else None
        self.switch(PlayState(self, rng=rng))

    def to_menu(self):
        self.switch(MenuState(self))


class Menu:
    """A vertical list with one focused item; focus wraps around."""

    def __init__(self, items, focus=0, audio=None):
        self.items = list(items)
        self.focus = focus
        self.audio = audio

    @property
    def current(self):
        return self.items[self.focus]

    def move(self, action):
        dy = action.vec[1] if action.vec else 0
        if not dy:
            return False
        self.focus = (self.focus + (1 if dy > 0 else -1)) % len(self.items)
        if self.audio is not None:
            self.audio.play("turn")
        return True

    def buttons(self, labels):
        return [(labels[i], n == self.focus) for n, i in enumerate(self.items)]


class MenuState:
    def __init__(self, session):
        self.session = session
        self.menu = Menu(["start", "leaderboard", "settings", "exit"], audio=session.audio)

    def labels(self):
        exit_label = "Exit to Batocera" if config.on_batocera() else "Quit"
        return {"start": "Start game", "leaderboard": "Leaderboard", "settings": "Settings",
                "exit": exit_label}

    def handle(self, action):
        k = action.kind
        if k == inp.MOVE:
            return self.menu.move(action)
        if k in (inp.CONFIRM, inp.PAUSE):
            return self.activate()
        if k == inp.BACK and action.escape:
            # Only Esc itself exits. Backspace, and pad buttons that Batocera's
            # pad-to-keyboard turns into Backspace, never quit the game.
            self.session.quit()
            return False
        if k == inp.SECRET:
            # Hold L+R for 2 s on a pad, or Ctrl+Shift+A. Not shown anywhere.
            self.session.audio.play("newbest")
            self.session.switch(SecretMenuState(self.session, back=self))
            return True
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def activate(self):
        item = self.menu.current
        self.session.audio.play("select")
        if item == "start":
            self.session.switch(DifficultyState(self.session))
        elif item == "leaderboard":
            self.session.switch(LeaderboardState(self.session))
        elif item == "settings":
            self.session.switch(SettingsState(self.session))
        elif item == "exit":
            self.session.quit()
        return True

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        screens.draw_start(surf, text, lay, best=self.session.best, hints=self.session.hints(),
                           menu=self.menu.buttons(self.labels()),
                           best_label="%s best" % MODE_LABELS[self.session.mode])


class DifficultyState:
    """Before each game: Easy, Medium or Hard (the board gets smaller), with
    the last choice selected. A or Start plays; B or Esc goes back."""

    BACK = "__back__"
    ACTIONS = [("Back", True)]

    def __init__(self, session):
        self.session = session
        self.menu = Menu(list(config.DIFFICULTIES) + [self.BACK], audio=session.audio)
        self.menu.focus = config.DIFFICULTIES.index(session.difficulty)

    def options(self):
        return [(config.DIFFICULTY_LABELS[d], "%d \u00d7 %d" % config.BOARD_SIZES[d])
                for d in config.DIFFICULTIES]

    def handle(self, action):
        k = action.kind
        if k == inp.MOVE:
            return self.menu.move(action)
        if k in (inp.CONFIRM, inp.PAUSE):
            self.session.audio.play("select")
            if self.menu.current == self.BACK:
                self.session.to_menu()
            else:
                self.session.set_difficulty(self.menu.current)
                self.session.new_game()
            return True
        if k == inp.BACK:
            self.session.to_menu()
            return True
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        # The header shows the best on the highlighted board.
        focus = self.menu.current
        mode = mode_for(self.session.wrap, focus if focus != self.BACK else
                        self.session.difficulty)
        screens.draw_difficulty(surf, text, lay, (MODE_LABELS[mode] + " best",
                                                  self.session.bests[mode]),
                                self.options(), self.ACTIONS, self.menu.focus,
                                self.session.difficulty_hints())


class SettingsState:
    """Settings from the main menu: edge wrap and music. A (or left/right)
    flips the focused option; changes are saved straight away."""

    BACK = "__back__"
    def __init__(self, session):
        self.session = session
        self.menu = Menu(["wrap", "smooth", "extras", "mazes", "music", self.BACK],
                         audio=session.audio)

    def options(self):
        on = lambda flag: "On" if flag else "Off"  # noqa: E731
        return [("Edge wrap", on(self.session.wrap)), ("Smooth movement", on(self.session.smooth)),
                ("Power-ups", on(self.session.extras)), ("Mazes", on(self.session.mazes)),
                ("Music", on(self.session.music))]

    def toggle(self, item):
        if item == "wrap":
            self.session.toggle_wrap()
        elif item == "smooth":
            self.session.toggle_smooth()
        elif item == "extras":
            self.session.toggle_extras()
        elif item == "mazes":
            self.session.toggle_mazes()
        elif item == "music":
            self.session.toggle_music()
        self.session.audio.play("select")
        return True

    def handle(self, action):
        k = action.kind
        item = self.menu.current
        if k == inp.MOVE:
            if action.vec and action.vec[0] and not action.vec[1]:
                # Left/right flips the focused option, like a switch.
                return self.toggle(item) if item != self.BACK and not action.repeat else False
            return self.menu.move(action)
        if k in (inp.CONFIRM, inp.PAUSE):
            if item == self.BACK:
                self.session.audio.play("select")
                self.session.to_menu()
                return True
            return self.toggle(item)
        if k == inp.BACK:
            self.session.to_menu()
            return True
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        screens.draw_settings(surf, text, lay, self.session.best, self.options(),
                              [("Back", True)], self.menu.focus, self.session.settings_hints())


class PlayState:
    def __init__(self, session, rng=None):
        self.session = session
        cols, rows = config.BOARD_SIZES[session.difficulty]
        self.game = rules.Game(cols=cols, rows=rows, rng=rng, wrap=session.wrap,
                               extras=session.extras, mazes=session.mazes)
        self.level_banner = 0.0  # seconds left showing "Level N" under the board
        self.mode = session.mode
        self.best_before = session.best
        self.flash = {}            # header cell -> seconds left
        self._shown_second = -1

    def heading(self):
        g = self.game
        return g.turns[-1] if g.turns else g.direction

    @property
    def new_best(self):
        return self.game.score > 0 and self.game.score > self.best_before

    def handle(self, action):
        k = action.kind
        if k == inp.MOVE:
            if not action.repeat and self.game.turn(inp.resolve(action.vec, self.heading())):
                self.session.audio.play("turn")
            # A queued turn shows up on the next move; a late turn has already
            # redone this one, and update() (same frame) reports its events.
            return False
        # Esc pauses too, but a pad's B/Select doesn't: only Start pauses
        # during play, so a stray face-button press can't interrupt a game.
        if k == inp.PAUSE or (k == inp.BACK and action.source == "key"):
            self.session.switch(PauseState(self.session, self))
            return True
        if k == inp.RESTART:
            self.session.new_game()
            return True
        if k == inp.PAD_REMOVED and action.pads == 0:
            self.session.switch(PauseState(self.session, self, disconnected=True))
            return True
        return k == inp.PAD_ADDED

    def update(self, dt):
        changed = False
        for cell in list(self.flash):
            self.flash[cell] -= dt
            if self.flash[cell] <= 0:
                del self.flash[cell]
                changed = True

        events = self.game.update(dt)
        if rules.ATE in events:
            self.session.audio.play("eat")
            self.flash["score"] = FLASH_SECONDS
        if rules.GOLDEN in events:
            self.session.audio.play("golden")
            self.flash["score"] = FLASH_SECONDS
        if rules.POWERUP in events:
            self.session.audio.play(self.game.effect)  # "boost" or "slow"
        if rules.EFFECT_END in events:
            self.session.audio.play("turn")
        if rules.LEVEL_UP in events:
            self.session.audio.play("newbest")
            self.level_banner = LEVEL_BANNER_SECONDS
        if self.level_banner > 0:
            self.level_banner -= dt
            if self.level_banner <= 0:
                changed = True  # take the notice away
        if self.game.score > self.session.best:
            if self.session.best == self.best_before > 0:
                self.flash["best"] = FLASH_SECONDS  # the moment the old best falls
            self.session.best = self.game.score
        if rules.DIED in events or rules.WON in events:
            self.session.switch(GameOverState(self.session, self))
            return True
        second = int(self.game.elapsed)
        changed = changed or bool(events) or second != self._shown_second
        self._shown_second = second
        # Gliding: the snake is somewhere new every frame. The golden apple
        # shrinks, pickups blink and the effect bar empties, so they animate.
        g = self.game
        animating = (g.golden is not None or g.powerup is not None or g.effect is not None)
        moving = dt > 0 and (self.session.smooth or animating)
        return changed or moving

    def draw(self, surf, text, lay, head=theme.ACCENT, show_board=True):
        g = self.game
        screens.draw_play(surf, text, lay, path=list(g.snake), food=g.food, score=g.score,
                          best=self.session.best, seconds=g.elapsed,
                          flash=tuple(self.flash), head=head, size=(g.cols, g.rows),
                          golden=(g.golden, g.golden_fraction, g.golden_left)
                          if g.golden is not None else None,
                          powerup=(g.powerup, g.powerup_kind, g.powerup_left)
                          if g.powerup is not None else None,
                          effect=(g.effect, g.effect_fraction) if g.effect else None,
                          ghost=g.effect == rules.GHOST, obstacles=g.obstacles,
                          level=(g.level, levels.layout_name(g.level)) if g.mazes else None,
                          level_banner=self.level_banner > 0,
                          glide=(g.prev_snake, g.ate_last, g.progress) if self.session.smooth
                          else None,
                          show_board=show_board, walls=not g.wrap)


class PauseState:
    def __init__(self, session, play, disconnected=False):
        self.session = session
        self.play = play
        self.disconnected = disconnected
        self.reconnected = False
        self.menu = Menu(["resume", "restart", "menu"], audio=session.audio)
        self._under = None  # the dimmed game behind the dialog, drawn once

    LABELS = {"resume": "Resume", "restart": "Restart", "menu": "Main menu"}

    def handle(self, action):
        k = action.kind
        if k == inp.MOVE:
            return self.menu.move(action)
        if k == inp.CONFIRM:
            return self.activate(self.menu.current)
        if k in (inp.PAUSE, inp.BACK):
            return self.activate("resume")
        if k == inp.RESTART:
            return self.activate("restart")
        if k == inp.PAD_ADDED:
            # Stay paused until the player resumes.
            self.reconnected = self.disconnected or self.reconnected
            self.disconnected = False
            return True
        if k == inp.PAD_REMOVED:
            self.disconnected = action.pads == 0
            self.reconnected = False
            return True
        return False

    def activate(self, item):
        self.session.audio.play("select")
        if item == "resume":
            self.play.flash.clear()
            self.session.switch(self.play)
        elif item == "restart":
            self.session.new_game()
        elif item == "menu":
            self.session.to_menu()
        return True

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        # The game doesn't change while paused, so the dimmed board is kept
        # and only the dialog is redrawn as the focus moves.
        if self._under is None or self._under.get_size() != surf.get_size():
            self.play.draw(surf, text, lay)
            screens.draw_backdrop(surf, lay)
            self._under = surf.copy()
        else:
            surf.blit(self._under, (0, 0))
        screens.draw_dialog(surf, text, lay, "Paused", [],
                            self.menu.buttons(self.LABELS), backdrop=False)
        if self.disconnected:
            screens.draw_banner(surf, text, lay, "Controller disconnected.",
                                "Reconnect a controller to continue.")
        elif self.reconnected:
            screens.draw_banner(surf, text, lay, "Controller connected.",
                                "Resume when you’re ready.")


class GameOverState:
    """The board freezes and the head blinks briefly; then, if the game
    scored anything, "Who played?" asks whose score it was; then the red
    results poster.

    Input is ignored while the board blinks, so a button pressed just as the
    snake dies can't skip straight past the result.
    """

    def __init__(self, session, play):
        self.session = session
        self.play = play
        self.menu = Menu(["again", "menu"], audio=session.audio)
        self.hold = DEATH_HOLD_SECONDS
        self._blink = 0
        self.asked = False   # "Who played?" has been answered (or skipped)
        self.result = None   # leaderboard.Result once saved under a name
        session.audio.play("gameover" if not play.game.won else "newbest")

    LABELS = {"again": "Play again", "menu": "Main menu"}

    @property
    def new_best(self):
        return self.play.new_best

    @property
    def personal_best(self):
        """Beat the chosen player's earlier best (a first score doesn't count)."""
        r = self.result
        return r is not None and r.personal_best and r.previous_best > 0

    @property
    def ready(self):
        return self.hold <= 0

    @property
    def needs_name(self):
        return self.play.game.score > 0 and not self.asked

    def handle(self, action):
        k = action.kind
        if k in (inp.PAD_ADDED, inp.PAD_REMOVED):
            return True  # hints may change
        if not self.ready:
            return False
        if k == inp.MOVE:
            return self.menu.move(action)
        if k in (inp.CONFIRM, inp.PAUSE):
            return self.activate(self.menu.current)
        if k == inp.RESTART:
            return self.activate("again")
        if k == inp.BACK:
            return self.activate("menu")
        return False

    def activate(self, item):
        self.session.audio.play("select")
        if item == "again":
            self.session.new_game()
        else:
            self.session.to_menu()
        return True

    def finish(self, name):
        """Called by the player screens: save under `name` (None: don't save),
        then show the poster."""
        self.asked = True
        if name:
            self.result = self.session.record_player(name, self.play.game.score, self.play.mode)
        self.reveal()
        self.session.switch(self)

    def reveal(self):
        if (self.new_best or self.personal_best) and not self.play.game.won:
            self.session.audio.play("newbest")

    def update(self, dt):
        if self.ready:
            return False
        self.hold -= dt
        if self.ready:
            self.play.flash.clear()
            if self.needs_name:
                self.session.switch(PlayerSelectState(self.session, self))
            else:
                self.reveal()
            return True
        blink = int((DEATH_HOLD_SECONDS - self.hold) / BLINK_SECONDS)
        changed = blink != self._blink
        self._blink = blink
        return changed

    def stats(self):
        """The poster's stat cells and which one (if any) is set in ink."""
        g = self.play.game
        fmt = screens.fmt_score
        r = self.result
        if r is not None:
            emphasis = self.personal_best or self.new_best
            if self.personal_best:
                scores = [("New best", fmt(g.score)), ("Previous best", fmt(r.previous_best))]
            else:
                scores = [("Score", fmt(g.score)),
                          ("Personal best", fmt(r.player.best(r.mode)))]
            rank = ("Rank of %d" % r.total, "#%d" % r.rank)
            return scores + [rank, ("Time", screens.fmt_time(g.elapsed))], \
                (0 if emphasis else None)
        if self.new_best:
            scores = [("New best", fmt(g.score)), ("Previous best", fmt(self.play.best_before))]
        else:
            scores = [("Score", fmt(g.score)), ("Best", fmt(self.session.best))]
        return scores + [("Time", screens.fmt_time(g.elapsed)), ("Length", str(len(g.snake)))], \
            (0 if self.new_best else None)

    def draw(self, surf, text, lay):
        g = self.play.game
        if not self.ready:
            head = theme.INK if self._blink % 2 == 0 else theme.ACCENT
            self.play.draw(surf, text, lay, head=head)
            return
        self.play.draw(surf, text, lay, show_board=False)
        title = "Board cleared" if g.won else "Game over"
        # The small label says which board and whose score: the result itself.
        kicker = MODE_LABELS[self.play.mode]
        if self.result is not None:
            kicker += " \u00b7 " + self.result.player.name
        stats, best_cell = self.stats()
        screens.draw_poster(surf, text, lay, title, kicker, stats,
                            self.menu.buttons(self.LABELS), best_cell=best_cell)


class PlayerSelectState:
    """"Who played?": the saved names (most recent first), New player and
    Don't save. The last player is at the top and already selected, so a
    returning player just presses A."""

    NEW, SKIP = "__new__", "__skip__"

    def __init__(self, session, over):
        self.session = session
        self.over = over
        self.players = [p.name for p in session.leaderboard.recent()]
        self.menu = Menu(self.players + [self.NEW, self.SKIP], audio=session.audio)
        self.offset = 0

    ACTIONS = [("+ New player", False), ("Don\u2019t save", True)]

    def player_rows(self):
        """Each name with their best in the mode just played ("—" if none)."""
        mode = self.over.play.mode
        rows = []
        for name in self.players:
            p = self.session.leaderboard.find(name)
            rows.append((name, p.best(mode) if p.played(mode) else "\u2014"))
        return rows

    def handle(self, action):
        k = action.kind
        if k == inp.MOVE:
            return self.menu.move(action)
        if k in (inp.CONFIRM, inp.PAUSE):
            self.session.audio.play("select")
            item = self.menu.current
            if item == self.NEW:
                score = screens.fmt_score(self.over.play.game.score)
                self.session.switch(NameEntryState(
                    self.session, back=self, on_done=self.new_player, header=("Score", score)))
            elif item == self.SKIP:
                self.over.finish(None)
            else:
                self.over.finish(item)
            return True
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def new_player(self, name):
        self.over.finish(name)

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        g = self.over.play.game
        self.offset, _visible = screens.draw_player_select(
            surf, text, lay, g.score, self.player_rows(), self.ACTIONS,
            self.menu.focus, self.offset, self.session.picker_hints())


# The on-screen keyboard: (label, value) keys in QWERTY order on an even
# 10-key grid (no stagger, so the D-pad moves straight up and down). The
# last row is Done.
SPACE, DELETE, DONE = "space", "delete", "done"
KEY_ROWS = [
    [(c, c) for c in "1234567890"],
    [(c, c) for c in "QWERTYUIOP"],
    [(c, c) for c in "ASDFGHJKL-"],
    [(c, c) for c in "ZXCVBNM."] + [("Space", SPACE), ("Del", DELETE)],
    [("Done", DONE)],
]
START_KEY = (1, 0)  # the highlight starts on Q


class NameEntryState:
    """Type a name: the on-screen keyboard with a pad (A types, B deletes,
    Start is Done), or just type on a keyboard (Enter is Done).

    Used for new players and, from the secret menu, for renaming. `on_done`
    gets the cleaned name and returns None when it's accepted (and has moved
    on to another state) or a short message to show instead. B on an empty
    name, or Esc, goes back to `back`."""

    wants_text = True  # the app puts the input layer in text mode

    def __init__(self, session, back, on_done, name="", header=("Score", "0000"),
                 title="Your name"):
        self.session = session
        self.back = back
        self.on_done = on_done
        self.name = name
        self.header = header
        self.title = title
        self.row, self.col = START_KEY
        self.message = ""

    @property
    def focused(self):
        row = KEY_ROWS[self.row]
        return row[min(self.col, len(row) - 1)][1]

    def handle(self, action):
        k = action.kind
        self.message = ""
        if k == inp.TEXT:
            return self.type(action.text)
        if k == inp.MOVE:
            return self.move(action.vec)
        if k == inp.CONFIRM:
            if action.source == "key":
                return self.done()   # Enter on a keyboard
            return self.press(self.focused)
        if k == inp.PAUSE:
            return self.done()       # Start on a pad
        if k == inp.BACK:
            if action.escape or not self.name:
                self.session.switch(self.back)  # back to "Who played?"
                return True
            return self.delete()
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def move(self, vec):
        dx, dy = vec
        if dy:
            self.row = (self.row + (1 if dy > 0 else -1)) % len(KEY_ROWS)
        elif dx and len(KEY_ROWS[self.row]) > 1:
            self.col = (min(self.col, len(KEY_ROWS[self.row]) - 1) + dx) % len(KEY_ROWS[self.row])
        self.session.audio.play("turn")
        return True

    def press(self, key):
        if key == SPACE:
            return self.type(" ")
        if key == DELETE:
            return self.delete()
        if key == DONE:
            return self.done()
        return self.type(key)

    def type(self, char):
        if len(self.name) >= MAX_NAME:
            self.message = "%d characters at most" % MAX_NAME
            return True
        if char == " " and (not self.name or self.name.endswith(" ")):
            return False
        self.name += char.upper()
        self.session.audio.play("turn")
        return True

    def delete(self):
        self.name = self.name[:-1]
        return True

    def done(self):
        name = clean_name(self.name)
        if not name:
            self.message = "Type a name first"
            return True
        self.session.audio.play("select")
        problem = self.on_done(name)
        if problem:
            self.message = problem
        return True

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        rows = [[(label, False) for label, _value in row] for row in KEY_ROWS]
        col = min(self.col, len(KEY_ROWS[self.row]) - 1)
        screens.draw_name_entry(surf, text, lay, self.header, self.title, self.name, MAX_NAME, rows, (self.row, col),
                                self.message, self.session.entry_hints())


class LeaderboardState:
    """One mode's board at a time (Wrap or Walls, starting on the mode set in
    Settings). Left/right switches board; up/down scrolls; A, B, Enter or Esc
    go back to the main menu."""

    def __init__(self, session):
        self.session = session
        self.mode = session.mode
        self.offset = 0
        self.visible = 1

    def rows(self):
        board = self.session.leaderboard
        return [(i + 1, p.name, p.best(self.mode), p.games(self.mode))
                for i, p in enumerate(board.ranked(self.mode))]

    def handle(self, action):
        k = action.kind
        if k == inp.MOVE:
            dx, dy = action.vec if action.vec else (0, 0)
            if dx and not dy:
                if action.repeat:
                    return False
                step = 1 if dx > 0 else -1  # right: next board, left: previous
                self.mode = MODES[(MODES.index(self.mode) + step) % len(MODES)]
                self.offset = 0
                self.session.audio.play("turn")
                return True
            if not dy:
                return False
            limit = max(0, len(self.rows()) - self.visible)
            new = max(0, min(self.offset + (1 if dy > 0 else -1), limit))
            changed = new != self.offset
            self.offset = new
            return changed
        if k in (inp.CONFIRM, inp.BACK, inp.PAUSE):
            self.session.audio.play("select")
            self.session.to_menu()
            return True
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        self.offset, self.visible = screens.draw_leaderboard(
            surf, text, lay, self.session.bests[self.mode], self.rows(), self.offset,
            self.session.board_hints(),
            modes=self.switches(), empty="No scores yet.")

    def switches(self):
        """Wrap | Walls over Easy | Medium | Hard, the shown board selected."""
        wrap, difficulty = split_mode(self.mode)
        return [[("Wrap", wrap), ("Walls", not wrap)],
                [(config.DIFFICULTY_LABELS[d], d == difficulty) for d in config.DIFFICULTIES]]


class SecretMenuState:
    """The hidden player manager, opened from the main menu (hold L+R for
    2 seconds, or Ctrl+Shift+A). Lists every player; choosing one offers
    Rename and Remove."""

    BACK = "__back__"
    ACTIONS = [("Back to main menu", True)]

    def __init__(self, session, back, message=""):
        self.session = session
        self.back = back
        self.message = message
        self.offset = 0
        self.refresh()

    def refresh(self, focus=None, message=""):
        """Re-read the players after a change, keeping the focus on `focus`."""
        self.players = sorted(p.name for p in self.session.leaderboard.players)
        self.menu = Menu(self.players + [self.BACK], audio=self.session.audio)
        if focus in self.players:
            self.menu.focus = self.players.index(focus)
        self.message = message

    def handle(self, action):
        k = action.kind
        if k == inp.MOVE:
            self.message = ""
            return self.menu.move(action)
        if k in (inp.CONFIRM, inp.PAUSE):
            self.session.audio.play("select")
            if self.menu.current == self.BACK:
                self.session.switch(self.back)
            else:
                self.session.switch(PlayerOptionsState(self.session, self, self.menu.current))
            return True
        if k == inp.BACK:
            self.session.switch(self.back)
            return True
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        board = self.session.leaderboard
        rows = [(name, games_played(board.find(name))) for name in self.players]
        self.offset, _visible = screens.draw_secret_menu(
            surf, text, lay, rows, self.ACTIONS, self.menu.focus, self.offset,
            self.session.secret_hints(), self.message)


class PlayerOptionsState:
    """A dialog over the secret menu: Rename, Remove or Cancel one player."""

    LABELS = {"rename": "Rename", "remove": "Remove", "cancel": "Cancel"}

    def __init__(self, session, secret, name):
        self.session = session
        self.secret = secret
        self.name = name
        self.menu = Menu(["rename", "remove", "cancel"], audio=session.audio)

    def handle(self, action):
        k = action.kind
        if k == inp.MOVE:
            return self.menu.move(action)
        if k in (inp.CONFIRM, inp.PAUSE):
            self.session.audio.play("select")
            item = self.menu.current
            if item == "rename":
                self.session.switch(NameEntryState(
                    self.session, back=self, on_done=self.rename, name=self.name,
                    header=("Player", self.name), title="Rename"))
            elif item == "remove":
                self.session.switch(ConfirmRemoveState(self.session, self.secret, self.name))
            else:
                self.session.switch(self.secret)
            return True
        if k == inp.BACK:
            self.session.switch(self.secret)
            return True
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def rename(self, new):
        if new == self.name:
            self.session.switch(self.secret)
            return None
        problem = self.session.leaderboard.rename(self.name, new)
        if problem:
            return problem
        self.session.save_leaderboard()
        self.secret.refresh(focus=new, message="Renamed %s to %s" % (self.name, new))
        self.session.switch(self.secret)
        return None

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        self.secret.draw(surf, text, lay)
        board = self.session.leaderboard
        player = board.find(self.name)
        lines = []
        for mode in MODES:  # only the boards they've played
            if player.played(mode):
                games = player.games(mode)
                lines.append("%s: best %s \u00b7 %d game%s \u00b7 rank #%d" % (
                    MODE_LABELS[mode], screens.fmt_score(player.best(mode)), games,
                    "" if games == 1 else "s", board.rank(player, mode)))
        if not lines:
            lines.append("No games yet.")
        screens.draw_dialog(surf, text, lay, self.name, lines, self.menu.buttons(self.LABELS))


class ConfirmRemoveState:
    """"Remove TOM?" with Cancel focused, since removing can't be undone."""

    LABELS = {"cancel": "Cancel", "remove": "Remove player"}

    def __init__(self, session, secret, name):
        self.session = session
        self.secret = secret
        self.name = name
        self.menu = Menu(["cancel", "remove"], audio=session.audio)

    def handle(self, action):
        k = action.kind
        if k == inp.MOVE:
            return self.menu.move(action)
        if k in (inp.CONFIRM, inp.PAUSE):
            self.session.audio.play("select")
            if self.menu.current == "remove":
                self.session.leaderboard.remove(self.name)
                self.session.save_leaderboard()
                self.secret.refresh(message="Removed %s" % self.name)
            self.session.switch(self.secret)
            return True
        if k == inp.BACK:
            self.session.switch(self.secret)
            return True
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        self.secret.draw(surf, text, lay)
        player = self.session.leaderboard.find(self.name)
        games = player.total_games if player else 0
        lines = ["Their scores on both leaderboards (%d game%s) will be deleted." % (
                     games, "" if games == 1 else "s"),
                 "This can\u2019t be undone."]
        screens.draw_dialog(surf, text, lay, "Remove %s?" % self.name, lines,
                            self.menu.buttons(self.LABELS))


def games_played(player):
    """ "12 games": how much a player has played, across every board."""
    n = player.total_games
    return "%d game%s" % (n, "" if n == 1 else "s")
