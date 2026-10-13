"""Start-up, display setup, main loop, crash screen and exit."""

import argparse
import logging
import os
import signal
import sys
import time

import pygame

from . import audio, config, layout, states, storage, theme
from . import input as inp

log = logging.getLogger("snake")

SCREENS = ("start", "play")
CONTROLS_FILE = os.path.join(config.GAME_DIR, "controls.json")
CRASH_SECONDS = 5
PERF_INTERVAL = 10
MAX_FRAME_DT = 0.25  # after a stall, don't fast-forward the snake several cells


class Display:
    """Opens the best available display mode and presents the logical canvas.

    Preferred: SCALED fullscreen, where SDL's GPU renderer scales the logical
    canvas to the TV. If the driver refuses, fall back to a plain fullscreen
    (or developer window) and scale the canvas ourselves.
    """

    def __init__(self, logical, windowed=False, window_size=(1280, 720), safe_margin=0.0):
        self.logical = logical
        self.safe_margin = safe_margin
        attempts = []
        if not windowed:
            attempts += [
                ("scaled fullscreen + vsync", logical, pygame.SCALED | pygame.FULLSCREEN, 1),
                ("scaled fullscreen", logical, pygame.SCALED | pygame.FULLSCREEN, 0),
                # A real mode change to the logical size: the TV scales.
                ("fullscreen at logical size", logical, pygame.FULLSCREEN, 0),
                ("fullscreen, manual scaling", (0, 0), pygame.FULLSCREEN, 0),
            ]
        attempts.append(("window, manual scaling", window_size, 0, 0))

        pygame.display.set_caption("Snake")
        self.window = None
        for name, size, flags, vsync in attempts:
            try:
                self.window = pygame.display.set_mode(size, flags, vsync=vsync)
            except pygame.error as exc:
                log.warning("Display mode '%s' failed: %s", name, exc)
                continue
            self.mode = name
            self.scaled = bool(flags & pygame.SCALED)
            break
        if self.window is None:
            raise RuntimeError("No usable display mode")

        log.info("Display: %s, window %s, logical %s, driver %s", self.mode,
                 self.window.get_size(), logical, pygame.display.get_driver())
        if not windowed:
            pygame.mouse.set_visible(False)
        if not safe_margin and self.window.get_size() == logical:
            self.canvas = self.window
        else:
            self.canvas = pygame.Surface(logical).convert()

    def target_rect(self):
        """Where the canvas goes on the window: aspect-fit inside the safe area."""
        ww, wh = self.window.get_size()
        mx, my = int(ww * self.safe_margin), int(wh * self.safe_margin)
        aw, ah = ww - 2 * mx, wh - 2 * my
        lw, lh = self.logical
        scale = min(aw / lw, ah / lh)
        tw, th = int(lw * scale), int(lh * scale)
        return pygame.Rect(mx + (aw - tw) // 2, my + (ah - th) // 2, tw, th)

    def present(self):
        if self.canvas is not self.window:
            rect = self.target_rect()
            self.window.fill(theme.BG)
            lw, lh = self.logical
            if rect.size == self.logical:
                self.window.blit(self.canvas, rect)
            elif rect.w % lw == 0 and rect.h % lh == 0 and rect.w // lw == rect.h // lh:
                # Exact 2x/3x (1080p canvas on a 4K screen): pixel doubling
                # looks identical and is about twice as fast.
                pygame.transform.scale(self.canvas, rect.size, self.window.subsurface(rect))
            else:
                pygame.transform.smoothscale(self.canvas, rect.size,
                                             self.window.subsurface(rect))
        pygame.display.flip()


class Perf:
    """Frame statistics for the log: how steady the loop is and what redraws cost.

    Totals are logged at exit; with an interval (--perf or "perf_log") a
    summary of the last few seconds is logged as well.
    """

    LATE = 1.5 / config.FPS  # a frame this long means a missed vsync/tick

    def __init__(self, interval=None, clock=time.perf_counter):
        self.interval = interval
        self.clock = clock
        self.window = self._empty()
        self.total = self._empty()
        self.started = self.window_start = clock()

    @staticmethod
    def _empty():
        return {"frames": 0, "late": 0, "max_dt": 0.0, "redraws": 0, "draw_ms": 0.0,
                "max_draw_ms": 0.0}

    def frame(self, dt):
        for st in (self.window, self.total):
            st["frames"] += 1
            st["late"] += dt > self.LATE
            st["max_dt"] = max(st["max_dt"], dt)
        if self.interval and self.clock() - self.window_start >= self.interval:
            log.info("Perf (last %ds): %s", self.interval, self.describe(self.window,
                                                                        self.interval))
            self.window = self._empty()
            self.window_start = self.clock()

    def redraw(self, ms):
        for st in (self.window, self.total):
            st["redraws"] += 1
            st["draw_ms"] += ms
            st["max_draw_ms"] = max(st["max_draw_ms"], ms)

    @staticmethod
    def describe(st, seconds):
        fps = st["frames"] / seconds if seconds > 0 else 0.0
        avg = st["draw_ms"] / st["redraws"] if st["redraws"] else 0.0
        return ("%.1f loops/s, %d late (worst %.0f ms), %d redraws averaging %.1f ms "
                "(worst %.1f ms)" % (fps, st["late"], st["max_dt"] * 1000, st["redraws"],
                                     avg, st["max_draw_ms"]))

    def summary(self):
        return self.describe(self.total, self.clock() - self.started)


class App:
    def __init__(self, display, screen="start", crash_test=False, controls=None, store=None,
                 sound=None, perf_interval=None, debug_keys=False):
        self.display = display
        self.debug_keys = debug_keys
        self.perf = Perf(perf_interval)
        self.lay = layout.Layout(*display.logical)
        self.text = theme.Text(theme.Fonts())
        self.input = inp.InputManager(controls)
        self.input.scan()
        self.session = states.Session(pad_count=lambda: self.input.pad_count, store=store,
                                      audio=sound)
        if screen == "play":
            self.session.new_game()
        else:
            self.session.to_menu()
        self.crash_test = crash_test
        self.dirty = True

    @property
    def running(self):
        return self.session.running

    def stop(self):
        self.session.quit()

    def handle(self, event):
        if event.type == pygame.QUIT:
            self.stop()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F4 and \
                event.mod & pygame.KMOD_ALT:
            self.stop()  # Batocera's Hotkey+Start exit arrives as Alt+F4
            return
        if event.type in _EXPOSE_EVENTS:
            self.dirty = True
        # Letter keys type while a name is being entered (instead of WASD
        # steering, R restart, P pause).
        self.input.text_mode = getattr(self.session.state, "wants_text", False)
        actions = self.input.process(event)
        if self.debug_keys and event.type in (pygame.KEYDOWN, pygame.KEYUP):
            log.info("Key %s: %s (key %d, scancode %s, mod 0x%04x, held %s) on %s -> %s",
                     "down" if event.type == pygame.KEYDOWN else "up",
                     pygame.key.name(event.key), event.key, getattr(event, "scancode", "?"),
                     getattr(event, "mod", 0),
                     sorted(k for k, v in self.input.modifiers.items() if v) or "none",
                     type(self.session.state).__name__,
                     [a.kind for a in actions] or "nothing")
        for action in actions:
            self.dispatch(action)

    def dispatch(self, action):
        if action.kind == inp.QUIT:
            self.stop()
            return
        if self.session.note(action):
            self.dirty = True  # control hints switch between pad and keyboard
        before = self.session.state
        if before.handle(action) or self.session.state is not before:
            self.dirty = True

    def step(self, dt):
        """One pass of the loop: events, timed input, update, redraw if needed."""
        for event in pygame.event.get():
            self.handle(event)
            if not self.running:
                return
        for action in self.input.tick():
            self.dispatch(action)
        state = self.session.state
        if state.update(dt) or self.session.state is not state:
            self.dirty = True
        if self.dirty and self.running:
            start = time.perf_counter()
            self.session.state.draw(self.display.canvas, self.text, self.lay)
            self.display.present()
            self.perf.redraw((time.perf_counter() - start) * 1000)
            self.dirty = False
            if self.crash_test:
                raise RuntimeError("Crash test requested with --crash-test")

    def run(self):
        clock = pygame.time.Clock()
        dt = 0.0
        while self.running:
            self.step(dt)
            if not self.running:
                return
            raw = clock.tick(config.FPS) / 1000.0
            self.perf.frame(raw)
            dt = min(raw, MAX_FRAME_DT)


_EXPOSE_EVENTS = tuple(t for t in (getattr(pygame, "VIDEOEXPOSE", None),
                                   getattr(pygame, "WINDOWEXPOSED", None)) if t)


def show_crash(display, log_path, seconds=None):
    """Tell the player something went wrong instead of leaving a black screen."""
    if seconds is None:
        seconds = CRASH_SECONDS
    if display is None or not pygame.display.get_init():
        return
    try:
        lay = layout.Layout(*display.logical)
        text = theme.Text(theme.Fonts())
        surf = display.canvas
        surf.fill(theme.BG)
        x = lay.margin_x
        y = lay.height // 3
        tick_w, tick_h = lay.px(6), lay.px(40)
        surf.fill(theme.ACCENT, (x, y, tick_w, tick_h))
        r = text.draw(surf, "Something went wrong", (x + tick_w + lay.px(12), y + tick_h // 2),
                      800, lay.px(40), theme.INK, anchor="midleft")
        y = r.bottom + lay.px(24)
        lines = ["Press any button to return."]
        if log_path:
            lines.append("Details were saved to " + log_path)
        for line in lines:
            r = text.draw(surf, line, (x, y), 400, lay.text_px(16), theme.MUTED)
            y = r.bottom + lay.px(8)
        display.present()

        pygame.event.clear()
        clock = pygame.time.Clock()
        waited = 0
        while waited < seconds * 1000:
            for event in pygame.event.get():
                if event.type in (pygame.QUIT, pygame.KEYDOWN, pygame.JOYBUTTONDOWN):
                    return
            waited += clock.tick(30)
    except Exception:  # never let the crash screen itself crash
        log.exception("Crash screen failed")


def _install_signal_handlers(app):
    """SIGTERM (e.g. from Batocera) and Ctrl+C end the loop, so pygame shuts down cleanly."""
    def stop(signum, _frame):
        log.info("Signal %d received: exiting", signum)
        app.stop()
    for name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, name, None)
        if sig is not None:
            try:
                signal.signal(sig, stop)
            except (ValueError, OSError):  # not in the main thread
                pass


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="snake.pygame", description="Snake for Batocera")
    parser.add_argument("--windowed", action="store_true", help="run in a window (development)")
    parser.add_argument("--window", default="1280x720", help="window size WxH with --windowed")
    parser.add_argument("--height", type=int, choices=config.SUPPORTED_RENDER_HEIGHTS,
                        help="logical render height (overrides settings.json)")
    parser.add_argument("--screen", choices=SCREENS, default="start",
                        help="open on the main menu (default) or straight into a game")
    parser.add_argument("--crash-test", action="store_true", help="raise after the first frame")
    parser.add_argument("--info", action="store_true",
                        help="print versions, controllers, audio and paths, then exit "
                             "(no window; works over SSH)")
    parser.add_argument("--debug-keys", action="store_true",
                        help="log every key press and what it did (to snake.log)")
    parser.add_argument("--perf", action="store_true",
                        help="log frame statistics every %d seconds" % PERF_INTERVAL)
    # Ignore anything unexpected a launcher might append.
    args, _unknown = parser.parse_known_args(argv)
    return args


def _window_size(value):
    try:
        w, h = (int(n) for n in value.lower().split("x"))
        if w > 0 and h > 0:
            return (w, h)
    except ValueError:
        pass
    return (1280, 720)


def describe_leaderboard(store):
    """Where the leaderboard is kept and how many players it has (loads it)."""
    from .leaderboard import Leaderboard
    count = len(Leaderboard.from_json(store.load_leaderboard()).players)
    if store.leaderboard_backend == "sqlite":
        where = "SQLite database %s" % store.leaderboard_db_path
    else:
        reason = "sqlite3 module not available" if storage.sqlite3 is None else \
            "database unavailable"
        where = "JSON file %s (%s)" % (store.leaderboard_path, reason)
    return "%s, %d player%s" % (where, count, "" if count == 1 else "s")


def info(out=print):
    """Diagnostics for the device checklist: nothing here opens a window."""
    out("Snake diagnostics")
    out("  Python      %s" % sys.version.split()[0])
    flavour = "pygame-ce" if getattr(pygame, "IS_CE", False) else "pygame"
    out("  %-11s %s, SDL %s" % (flavour, pygame.version.ver,
                                 ".".join(str(n) for n in pygame.get_sdl_version())))
    out("  Game folder %s" % config.GAME_DIR)
    directory = config.save_dir()
    writable = os.access(directory if os.path.isdir(directory) else
                         os.path.dirname(directory), os.W_OK)
    out("  Save folder %s (%s)" % (directory, "writable" if writable else "NOT writable"))
    store = storage.Store(directory)
    out("  Settings    %s" % config.validate_settings(store.load_settings()))
    out("  Best score  %d" % store.load_best())
    out("  Leaderboard %s" % describe_leaderboard(store))
    missing = [os.path.join(config.FONTS_DIR, f) for f in theme.FONT_FILES.values()]
    missing += [os.path.join(config.SOUNDS_DIR, n + ".wav")
                for n in list(audio.EFFECTS) + [audio.MUSIC]]
    missing += [CONTROLS_FILE, os.path.join(config.GAME_DIR, "snake.pygame.keys")]
    missing = [p for p in missing if not os.path.isfile(p)]
    out("  Files       %s" % ("all present" if not missing else "MISSING: " + ", ".join(missing)))

    try:
        from pygame._sdl2 import controller as sdl_controller
        sdl_controller.init()
    except Exception as exc:
        sdl_controller = None
        out("  Controller  SDL GameController support unavailable (%s)" % exc)
    else:
        out("  Controller  SDL GameController support available")
    try:
        pygame.joystick.init()
        count = pygame.joystick.get_count()
    except pygame.error as exc:
        count = 0
        out("  Joysticks   unavailable: %s" % exc)
    out("  Pads        %d connected" % count)
    for index in range(count):
        try:
            joy = pygame.joystick.Joystick(index)
            joy.init()
            known = sdl_controller is not None and sdl_controller.is_controller(index)
            guid = joy.get_guid() if hasattr(joy, "get_guid") else "?"
            out("    %d: %s - %s (%d buttons, %d hats, %d axes, GUID %s)" % (
                index, joy.get_name(),
                "recognised by SDL" if known else "raw joystick: uses controls.json mapping",
                joy.get_numbuttons(), joy.get_numhats(), joy.get_numaxes(), guid))
        except pygame.error as exc:
            out("    %d: could not open (%s)" % (index, exc))

    audio.pre_init()
    try:
        pygame.mixer.init()
        out("  Audio       %s, driver %s" % (pygame.mixer.get_init(), audio._audio_driver()))
    except pygame.error as exc:
        out("  Audio       unavailable: %s" % exc)
    out("  Video       not opened (run the game normally to test the display)")
    pygame.quit()
    return 0


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.info:
        return info()
    directory = config.save_dir()
    log_path = storage.setup_logging(directory)
    store = storage.Store(directory)
    settings = config.validate_settings(store.load_settings())
    if args.height:
        settings["render_height"] = args.height
    log.info("Python %s, pygame %s, SDL %s", sys.version.split()[0],
             pygame.version.ver, ".".join(str(n) for n in pygame.get_sdl_version()))
    log.info("Game dir %s, save dir %s, settings %s, best %d", config.GAME_DIR, directory,
             settings, store.load_best())

    display = None
    code = 0
    try:
        audio.pre_init()
        pygame.init()
        display = Display(layout.logical_size(settings["render_height"]),
                          windowed=args.windowed, window_size=_window_size(args.window),
                          safe_margin=settings["safe_margin"])
        controls = storage.read_json(CONTROLS_FILE, None)
        sound = audio.Audio(music=settings["music"])
        perf = PERF_INTERVAL if (args.perf or settings["perf_log"]) else None
        app = App(display, screen=args.screen, crash_test=args.crash_test, controls=controls,
                  store=store, sound=sound, perf_interval=perf, debug_keys=args.debug_keys)
        log.info("Leaderboard: %s, %d players", store.leaderboard_backend,
                 len(app.session.leaderboard.players))
        _install_signal_handlers(app)
        try:
            app.run()
        finally:
            log.info("Perf (whole session): %s", app.perf.summary())
    except Exception:
        log.exception("Unhandled error")
        show_crash(display, log_path)
        code = 1
    finally:
        pygame.quit()
    log.info("Exit with code %d", code)
    return code
