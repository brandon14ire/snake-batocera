"""Game states: main menu, play, pause, game over, and the leaderboard
screens ("Who played?", name entry, the leaderboard itself).

States receive logical actions from input.py, never raw events.
handle(action) and update(dt) return True when the screen needs redrawing;
draw(surf, text, lay) paints the whole screen.
"""

from . import audio as audio_mod
from . import config, rules, screens, storage, theme
from . import input as inp
from .leaderboard import MAX_NAME, Leaderboard, clean_name

FLASH_SECONDS = 0.25      # score cell flash after eating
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
        self.saved_best = self.store.load_best()
        # The overall best also counts the leaderboard, so the two never disagree.
        top = max([p.best for p in self.leaderboard.players] + [self.saved_best])
        self.best = top
        settings = config.validate_settings(self.store.load_settings())
        self.audio = audio if audio is not None else audio_mod.SilentAudio(settings["music"])
        self.audio.set_music(settings["music"])
        self._pad_count = pad_count
        self.rng_factory = rng_factory
        self.last_source = "pad"  # which kind of device the player last used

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

    def pause_hint(self):
        return "Start to pause" if self.show_pad_hints else "Space to pause"

    def menu_hint(self):
        if self.show_pad_hints:
            return "A to choose · B for main menu"
        return "Enter to choose · Esc for main menu"

    def picker_hints(self):
        return screens.PICKER_PAD_HINTS if self.show_pad_hints else screens.PICKER_KEY_HINTS

    def entry_hints(self):
        return screens.ENTRY_PAD_HINTS if self.show_pad_hints else screens.ENTRY_KEY_HINTS

    def secret_hints(self):
        return screens.SECRET_PAD_HINTS if self.show_pad_hints else screens.SECRET_KEY_HINTS

    def board_hints(self):
        return screens.BOARD_PAD_HINTS if self.show_pad_hints else screens.BOARD_KEY_HINTS

    def resume_hint(self):
        return "Press Start to resume." if self.show_pad_hints else "Press Space to resume."

    # -- settings and saves --------------------------------------------------
    @property
    def music(self):
        return self.audio.music_on

    def toggle_music(self):
        on = not self.music
        self.audio.set_music(on)
        self.store.save_setting("music", on)

    def record_player(self, name, score):
        """Put a finished game on the leaderboard under `name` and save it."""
        result = self.leaderboard.record(name, score)
        if result is not None:
            self.save_leaderboard()
        return result

    def save_leaderboard(self):
        self.store.save_leaderboard(self.leaderboard.to_json())

    def commit_best(self):
        """Save the best score if it went up. Called on every state change and
        on quit, so a new best survives even an abandoned game."""
        if self.best > self.saved_best:
            self.store.save_best(self.best)
            self.saved_best = self.best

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
        self.menu = Menu(["start", "leaderboard", "music", "exit"], audio=session.audio)

    def labels(self):
        music = "Music: On" if self.session.music else "Music: Off"
        exit_label = "Exit to Batocera" if config.on_batocera() else "Quit"
        return {"start": "Start game", "leaderboard": "Leaderboard", "music": music,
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
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def activate(self):
        item = self.menu.current
        self.session.audio.play("select")
        if item == "start":
            self.session.new_game()
        elif item == "leaderboard":
            self.session.switch(LeaderboardState(self.session))
        elif item == "music":
            self.session.toggle_music()
        elif item == "exit":
            self.session.quit()
        return True

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        screens.draw_start(surf, text, lay, best=self.session.best, hints=self.session.hints(),
                           menu=self.menu.buttons(self.labels()))


class PlayState:
    def __init__(self, session, rng=None):
        self.session = session
        self.game = rules.Game(rng=rng)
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
            return False  # a queued turn shows up on the next move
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
        return changed

    def draw(self, surf, text, lay, head=theme.ACCENT, footer=screens.WRAP_HINT, hint=None,
             show_board=True):
        g = self.game
        screens.draw_play(surf, text, lay, path=list(g.snake), food=g.food, score=g.score,
                          best=self.session.best, seconds=g.elapsed,
                          pause_hint=self.session.pause_hint() if hint is None else hint,
                          footer=footer, flash=tuple(self.flash), head=head,
                          show_board=show_board)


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
            self.play.draw(surf, text, lay, hint="")
            screens.draw_backdrop(surf, lay)
            self._under = surf.copy()
        else:
            surf.blit(self._under, (0, 0))
        screens.draw_dialog(surf, text, lay, "Paused", [self.session.resume_hint()],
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
            self.result = self.session.record_player(name, self.play.game.score)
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
                scores = [("Score", fmt(g.score)), ("Personal best", fmt(r.player.best))]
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
            self.play.draw(surf, text, lay, head=head, hint="")
            return
        self.play.draw(surf, text, lay, footer=self.session.menu_hint(), hint="",
                       show_board=False)
        if g.won:
            title, kicker = "Board cleared", "Every cell filled"
        else:
            title, kicker = "Game over", "Round over"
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
        board = self.session.leaderboard
        return [(name, board.find(name).best) for name in self.players]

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
            surf, text, lay, g.score, g.elapsed, self.player_rows(), self.ACTIONS,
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

    NEW_PLAYER_LINES = ["Up to %d letters or numbers. If the name is already on the "
                        "leaderboard, the score goes to that player." % MAX_NAME]

    def __init__(self, session, back, on_done, name="", header=("Score", "0000"),
                 kicker="New player", title="Your name", lines=None):
        self.session = session
        self.back = back
        self.on_done = on_done
        self.name = name
        self.header = header
        self.kicker = kicker
        self.title = title
        self.lines = self.NEW_PLAYER_LINES if lines is None else lines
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
        screens.draw_name_entry(surf, text, lay, self.header, self.kicker, self.title,
                                self.lines, self.name, MAX_NAME, rows, (self.row, col),
                                self.message, self.session.entry_hints())


class LeaderboardState:
    """Every player, ranked by best score. Up/down scrolls; A, B, Enter or
    Esc go back to the main menu."""

    def __init__(self, session):
        self.session = session
        self.offset = 0
        self.visible = 1

    def rows(self):
        board = self.session.leaderboard
        return [(i + 1, p.name, p.best, p.games) for i, p in enumerate(board.ranked())]

    def handle(self, action):
        k = action.kind
        if k == inp.MOVE:
            dy = action.vec[1] if action.vec else 0
            if not dy:
                return False
            limit = max(0, len(self.session.leaderboard.players) - self.visible)
            new = max(0, min(self.offset + (1 if dy > 0 else -1), limit))
            changed = new != self.offset
            self.offset = new
            return changed
        if k in (inp.CONFIRM, inp.BACK, inp.PAUSE):
            self.session.audio.play("select")
            self.session.to_menu()
            return True
        if k == inp.SECRET:
            # Hold L+R for 2 s on a pad, or Ctrl+Shift+A. Not shown anywhere.
            self.session.audio.play("newbest")
            self.session.switch(SecretMenuState(self.session, back=self))
            return True
        return k in (inp.PAD_ADDED, inp.PAD_REMOVED)

    def update(self, dt):
        return False

    def draw(self, surf, text, lay):
        self.offset, self.visible = screens.draw_leaderboard(
            surf, text, lay, self.session.best, self.rows(), self.offset,
            self.session.board_hints())


class SecretMenuState:
    """The hidden player manager, opened from the Leaderboard screen (hold
    L+R for 2 seconds, or Ctrl+Shift+A). Lists every player; choosing one
    offers Rename and Remove."""

    BACK = "__back__"
    ACTIONS = [("Back to leaderboard", True)]

    def __init__(self, session, back, message=""):
        self.session = session
        self.back = back
        self.message = message
        self.offset = 0
        self.refresh()

    def refresh(self, focus=None, message=""):
        """Re-read the players after a change, keeping the focus on `focus`."""
        self.players = [p.name for p in self.session.leaderboard.ranked()]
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
        rows = [(name, board.find(name).best) for name in self.players]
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
                    header=("Player", self.name), kicker="Secret menu", title="Rename",
                    lines=["Change %s\u2019s name. Their best score and games are kept." %
                           self.name]))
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
        player = self.session.leaderboard.find(self.name)
        rank = self.session.leaderboard.rank(player)
        lines = ["Best %s \u00b7 %d game%s \u00b7 rank #%d" % (
            screens.fmt_score(player.best), player.games, "" if player.games == 1 else "s", rank)]
        screens.draw_dialog(surf, text, lay, self.name, lines, self.menu.buttons(self.LABELS),
                            kicker="Secret menu")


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
        games = player.games if player else 0
        lines = ["Their best score and %d game%s will be deleted." % (
                     games, "" if games == 1 else "s"),
                 "This can\u2019t be undone."]
        screens.draw_dialog(surf, text, lay, "Remove %s?" % self.name, lines,
                            self.menu.buttons(self.LABELS), kicker="Secret menu")
