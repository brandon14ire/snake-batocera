"""Game states: main menu, play, pause and game over.

States receive logical actions from input.py, never raw events.
handle(action) and update(dt) return True when the screen needs redrawing;
draw(surf, text, lay) paints the whole screen.
"""

from . import audio as audio_mod
from . import config, rules, screens, storage, theme
from . import input as inp

FLASH_SECONDS = 0.25      # score cell flash after eating
DEATH_HOLD_SECONDS = 0.9  # the frozen board blinks before the game-over poster
BLINK_SECONDS = 0.15


class Session:
    """What the states share: the current state, best score, settings, audio."""

    def __init__(self, pad_count=lambda: 0, rng_factory=None, store=None, audio=None):
        self.state = None
        self.running = True
        self.store = store if store is not None else storage.MemoryStore()
        self.best = self.saved_best = self.store.load_best()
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
        self.menu = Menu(["start", "music", "exit"], audio=session.audio)

    def labels(self):
        music = "Music: On" if self.session.music else "Music: Off"
        exit_label = "Exit to Batocera" if config.on_batocera() else "Quit"
        return {"start": "Start game", "music": music, "exit": exit_label}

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
    """The board freezes and the head blinks briefly, then the red poster.

    Input is ignored while the board blinks, so a button pressed just as the
    snake dies can't skip straight past the result.
    """

    def __init__(self, session, play):
        self.session = session
        self.play = play
        self.menu = Menu(["again", "menu"], audio=session.audio)
        self.hold = DEATH_HOLD_SECONDS
        self._blink = 0
        session.audio.play("gameover" if not play.game.won else "newbest")

    LABELS = {"again": "Play again", "menu": "Main menu"}

    @property
    def new_best(self):
        return self.play.new_best

    @property
    def ready(self):
        return self.hold <= 0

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

    def update(self, dt):
        if self.ready:
            return False
        self.hold -= dt
        if self.ready:
            self.play.flash.clear()
            if self.new_best and not self.play.game.won:
                self.session.audio.play("newbest")
            return True
        blink = int((DEATH_HOLD_SECONDS - self.hold) / BLINK_SECONDS)
        changed = blink != self._blink
        self._blink = blink
        return changed

    def draw(self, surf, text, lay):
        g = self.play.game
        if not self.ready:
            head = theme.INK if self._blink % 2 == 0 else theme.ACCENT
            self.play.draw(surf, text, lay, head=head, hint="")
            return
        self.play.draw(surf, text, lay, footer=self.session.menu_hint(), hint="",
                       show_board=False)
        if self.new_best:
            scores = [("New best", screens.fmt_score(g.score)),
                      ("Previous best", screens.fmt_score(self.play.best_before))]
        else:
            scores = [("Score", screens.fmt_score(g.score)),
                      ("Best", screens.fmt_score(self.session.best))]
        stats = scores + [("Time", screens.fmt_time(g.elapsed)), ("Length", str(len(g.snake)))]
        if g.won:
            title, kicker = "Board cleared", "Every cell filled"
        else:
            title, kicker = "Game over", "Round over"
        screens.draw_poster(surf, text, lay, title, kicker, stats,
                            self.menu.buttons(self.LABELS),
                            best_cell=0 if self.new_best else None)
