"""Controller, joystick and keyboard input, translated into logical actions.

Game code never sees raw buttons. Every source is turned into an `Action`:
MOVE (with a direction vector, possibly diagonal), CONFIRM, BACK, PAUSE,
RESTART, QUIT, and PAD_ADDED / PAD_REMOVED when controllers come and go.

Backends, per connected device:
  1. SDL GameController: SDL's built-in database maps Xbox, PlayStation,
     8BitDo and most other pads to one standard layout.
  2. Raw joystick: for pads SDL doesn't recognise, using the mapping in
     controls.json.
  3. Keyboard: development fallback. On Batocera it is ignored while a pad is
     connected (except Esc), because pad-to-keyboard and some arcade encoders
     send key presses alongside the pad's own events. Elsewhere it always
     works, so a laptop can be used for testing with or without a pad
     ("keyboard_with_pad" in controls.json overrides this).
"""

import logging

import pygame

from . import config

log = logging.getLogger("snake")

MOVE = "move"
CONFIRM = "confirm"
BACK = "back"
PAUSE = "pause"
RESTART = "restart"
QUIT = "quit"
PAD_ADDED = "pad_added"
PAD_REMOVED = "pad_removed"
TEXT = "text"            # a typed character (only in text mode)
SECRET = "secret"        # the hidden key combo (opens the secret menu)

REPEAT_DELAY_MS = 350
REPEAT_INTERVAL_MS = 120
DEBOUNCE_MS = 80
CHORD_HOLD_MS = 500
SECRET_HOLD_MS = 2000

# Buttons held together for a while: (buttons, hold time, action, log line).
CHORDS = (
    (frozenset(("back", "pause")), CHORD_HOLD_MS, QUIT, "Select+Start held: exiting"),
    (frozenset(("l", "r")), SECRET_HOLD_MS, SECRET, "L+R held: secret menu"),
)

# SDL GameController button and axis numbers (stable across SDL 2 releases).
SDL_A, SDL_B, SDL_X, SDL_Y, SDL_BACK, SDL_GUIDE, SDL_START = 0, 1, 2, 3, 4, 5, 6
SDL_L, SDL_R = 9, 10  # shoulder buttons
SDL_DPAD = {11: (0, -1), 12: (0, 1), 13: (-1, 0), 14: (1, 0)}
SDL_AXIS_LEFTX, SDL_AXIS_LEFTY = 0, 1

_EV = {name: getattr(pygame, name, None) for name in (
    "CONTROLLERBUTTONDOWN", "CONTROLLERBUTTONUP", "CONTROLLERAXISMOTION", "WINDOWFOCUSLOST")}

# Modifier keys, tracked from their own key presses: some desktops (seen on
# KDE Wayland through XWayland) don't report them in the letter key's `mod`.
MODIFIER_KEYS = {pygame.K_LCTRL: "ctrl", pygame.K_RCTRL: "ctrl",
                 pygame.K_LSHIFT: "shift", pygame.K_RSHIFT: "shift"}
SCANCODE_A = 4  # SDL_SCANCODE_A: the A key's position, whatever the layout

KEY_MOVES = {
    pygame.K_UP: (0, -1), pygame.K_w: (0, -1),
    pygame.K_DOWN: (0, 1), pygame.K_s: (0, 1),
    pygame.K_LEFT: (-1, 0), pygame.K_a: (-1, 0),
    pygame.K_RIGHT: (1, 0), pygame.K_d: (1, 0),
}
# In text mode (typing a name) these keys type instead of steering or
# pausing. Arrows still move, Enter confirms, Backspace deletes, Esc cancels.
TEXT_KEYS = {getattr(pygame, "K_" + c.lower()): c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
TEXT_KEYS.update({getattr(pygame, "K_%d" % n): str(n) for n in range(10)})
TEXT_KEYS.update({getattr(pygame, "K_KP%d" % n): str(n) for n in range(10)
                  if hasattr(pygame, "K_KP%d" % n)})
TEXT_KEYS.update({pygame.K_SPACE: " ", pygame.K_MINUS: "-", pygame.K_PERIOD: "."})

KEY_ACTIONS = {
    pygame.K_RETURN: CONFIRM, pygame.K_KP_ENTER: CONFIRM,
    pygame.K_SPACE: PAUSE, pygame.K_p: PAUSE,
    pygame.K_ESCAPE: BACK, pygame.K_BACKSPACE: BACK,
    pygame.K_r: RESTART,
}

DEFAULT_JOYSTICK = {
    # Linux numbers a standard pad's buttons A=0, B=1, X=2, Y=3, L=4, R=5,
    # Select=6, Start=7, so B (1) goes back like it does on recognised pads.
    "confirm": [0, 2, 3],      # A, X, Y
    "back": [1, 6, 8],         # B, and Select / Back on common layouts
    "pause": [7, 9],           # Start on common layouts
    "l": [4],                  # shoulder buttons (only used for the L+R combo)
    "r": [5],
    "hat": 0,
    "axis_x": 0,
    "axis_y": 1,
    "invert_y": False,
    "dpad_buttons": {},        # e.g. {"up": 11, "down": 12, "left": 13, "right": 14}
}
DEFAULT_CONTROLS = {
    "stick_deadzone": 0.5,     # how far the stick must move to register
    "stick_release": 0.3,      # how far back it must return to let go
    "use_sdl_controller": True,
    "keyboard_with_pad": "auto",  # "auto" (ignore on Batocera), "ignore" or "allow"
    "force_joystick": [],      # pad-name fragments that should use the raw mapping
    "joystick": DEFAULT_JOYSTICK,
    "pads": {},                # pad-name fragment -> raw mapping overrides
}
_DPAD_NAMES = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


class Action:
    __slots__ = ("kind", "vec", "repeat", "source", "pads", "escape", "text")

    def __init__(self, kind, vec=None, repeat=False, source="key", pads=0, escape=False,
                 text=""):
        self.kind = kind
        self.vec = vec
        self.repeat = repeat
        self.source = source   # "key" or "pad"
        self.pads = pads       # connected pad count, for PAD_ADDED / PAD_REMOVED
        self.escape = escape   # BACK from the Esc key itself (quits from the main menu)
        self.text = text       # the character, for TEXT

    def __repr__(self):
        return "Action(%s, %s%s, %s)" % (self.kind, self.vec, " repeat" if self.repeat else "",
                                         self.source)


def resolve(vec, heading):
    """Turn a diagonal into a single direction for the snake.

    A diagonal always means "turn": take the component perpendicular to the
    heading (the last queued direction).
    """
    dx, dy = vec
    if dx and dy:
        return (0, dy) if heading[0] else (dx, 0)
    return vec


def _sign(v):
    return (v > 0) - (v < 0)


def stick_direction(x, y, current, engage=0.5, release=0.3):
    """Direction for an analogue stick, with hysteresis.

    Returns an axis vector, a diagonal (both axes past the diagonal threshold)
    or None for centred. Holding a direction only lets go once the stick falls
    below `release`, so it doesn't flicker around the dead zone edge.
    """
    ax, ay = abs(x), abs(y)
    diagonal = max(engage, 0.6)
    if ax >= diagonal and ay >= diagonal:
        return (_sign(x), _sign(y))
    if current is not None and current[0] and current[1]:
        # Keep a diagonal until either axis falls back below `release`, so a
        # stick held near 45 degrees doesn't alternate between turns.
        if x * current[0] >= release and y * current[1] >= release:
            return current
    if current is not None and not (current[0] and current[1]):
        # Keep an axis direction until the stick falls below `release` along
        # it, unless the other axis now clearly dominates.
        along = x * current[0] + y * current[1]
        across = ay if current[0] else ax
        if along >= release and across < max(engage, along):
            return current
    if max(ax, ay) < engage:
        return None
    return (_sign(x), 0) if ax >= ay else (0, _sign(y))


def _int_list(value, default):
    if isinstance(value, list) and all(isinstance(v, int) and not isinstance(v, bool)
                                       for v in value):
        return value
    return default


def _mapping(raw, base):
    """Validate a raw-joystick mapping, keeping `base` for anything malformed."""
    m = dict(base)
    if not isinstance(raw, dict):
        return m
    for key in ("confirm", "back", "pause", "l", "r"):
        if key in raw:
            m[key] = _int_list(raw[key], base[key])
    for key in ("hat", "axis_x", "axis_y"):
        v = raw.get(key)
        if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
            m[key] = v
    if isinstance(raw.get("invert_y"), bool):
        m["invert_y"] = raw["invert_y"]
    dpad = raw.get("dpad_buttons")
    if isinstance(dpad, dict):
        m["dpad_buttons"] = {k: v for k, v in dpad.items()
                             if k in _DPAD_NAMES and isinstance(v, int) and not isinstance(v, bool)}
    return m


def load_controls(raw):
    """Merge a parsed controls.json (or None) over the defaults."""
    c = dict(DEFAULT_CONTROLS)
    c["joystick"] = dict(DEFAULT_JOYSTICK)
    c["pads"] = {}
    if not isinstance(raw, dict):
        return c
    for key in ("stick_deadzone", "stick_release"):
        v = raw.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and 0.05 <= v <= 0.95:
            c[key] = float(v)
    if c["stick_release"] >= c["stick_deadzone"]:
        c["stick_release"] = c["stick_deadzone"] * 0.6
    if raw.get("keyboard_with_pad") in ("auto", "ignore", "allow"):
        c["keyboard_with_pad"] = raw["keyboard_with_pad"]
    if isinstance(raw.get("use_sdl_controller"), bool):
        c["use_sdl_controller"] = raw["use_sdl_controller"]
    force = raw.get("force_joystick")
    if isinstance(force, list):
        c["force_joystick"] = [s for s in force if isinstance(s, str) and s]
    c["joystick"] = _mapping(raw.get("joystick"), DEFAULT_JOYSTICK)
    pads = raw.get("pads")
    if isinstance(pads, dict):
        c["pads"] = {name: _mapping(m, c["joystick"]) for name, m in pads.items()
                     if isinstance(name, str) and name}
    return c


class Pad:
    """One connected device."""

    def __init__(self, instance_id, name="", kind="joystick", mapping=None, objects=()):
        self.instance_id = instance_id
        self.name = name
        self.kind = kind                       # "controller" or "joystick"
        self.mapping = mapping or dict(DEFAULT_JOYSTICK)
        self.objects = objects                 # keep pygame device objects alive
        self.axes = [0.0, 0.0]
        self.stick = None
        self.hat = (0, 0)
        self.held = set()                      # "back", "pause", "l", "r" for CHORDS
        self.chord_since = {}                  # chord action -> time it started
        self.chord_fired = set()


class InputManager:
    def __init__(self, controls=None, clock=None, init_controller=True, batocera=None):
        self.controls = load_controls(controls)
        self.clock = clock or pygame.time.get_ticks
        policy = self.controls["keyboard_with_pad"]
        if policy == "auto":
            policy = "ignore" if (config.on_batocera() if batocera is None else batocera) else "allow"
        self.ignore_keyboard_with_pad = policy == "ignore"
        self.pads = {}
        self.text_mode = False     # set by the app while a name is being typed
        self.modifiers = {}        # "ctrl"/"shift" -> set of physical keys held
        self._held = None          # (source key, vec, source, next repeat time)
        self._last = {}            # (kind, vec) -> time, for de-duplication
        self._sdl = None
        if init_controller and self.controls["use_sdl_controller"]:
            try:
                from pygame._sdl2 import controller as sdl_controller
                sdl_controller.init()
                self._sdl = sdl_controller
            except Exception as exc:  # missing or broken in this pygame build
                log.warning("SDL GameController unavailable (%s); using raw joysticks", exc)

    @property
    def pad_count(self):
        return len(self.pads)

    # -- devices -----------------------------------------------------------
    def scan(self):
        """Open every connected device. Startup only: emits no actions."""
        try:
            count = pygame.joystick.get_count()
        except pygame.error:
            return
        for index in range(count):
            self._open(index)

    def mapping_for(self, name):
        lowered = name.lower()
        for fragment, mapping in self.controls["pads"].items():
            if fragment.lower() in lowered:
                return mapping
        return self.controls["joystick"]

    def _forced_joystick(self, name):
        lowered = name.lower()
        return any(f.lower() in lowered for f in self.controls["force_joystick"])

    def _open(self, index):
        try:
            joy = pygame.joystick.Joystick(index)
            joy.init()
            iid = joy.get_instance_id()
            name = joy.get_name() or "Unknown controller"
        except pygame.error as exc:
            log.warning("Could not open joystick %d: %s", index, exc)
            return None
        if iid in self.pads:
            return None
        ctrl = None
        if self._sdl is not None and not self._forced_joystick(name):
            try:
                if self._sdl.is_controller(index):
                    ctrl = self._sdl.Controller(index)
            except Exception as exc:
                log.warning("GameController open failed for %s: %s", name, exc)
        pad = Pad(iid, name, "controller" if ctrl else "joystick",
                  self.mapping_for(name), (joy, ctrl))
        self.add_pad(pad)
        log.info("Controller connected: %s (%s, instance %d)", name, pad.kind, iid)
        return pad

    def add_pad(self, pad):
        self.pads[pad.instance_id] = pad

    def remove_pad(self, instance_id):
        pad = self.pads.pop(instance_id, None)
        if pad is None:
            return None
        if self._held is not None and self._held[0][:2] == ("pad", instance_id):
            self._held = None
        log.info("Controller disconnected: %s", pad.name)
        return pad

    # -- events ------------------------------------------------------------
    def process(self, event):
        """Translate one pygame event into a list of actions."""
        out = []
        t = event.type
        if t == pygame.KEYDOWN:
            if event.key in MODIFIER_KEYS:
                self.modifiers.setdefault(MODIFIER_KEYS[event.key], set()).add(event.key)
            self._key_down(event, out)
        elif t == pygame.KEYUP:
            if event.key in MODIFIER_KEYS:
                self.modifiers.get(MODIFIER_KEYS[event.key], set()).discard(event.key)
            self._release(("key", event.key))
        elif t == _EV["WINDOWFOCUSLOST"] and t is not None:
            self.modifiers.clear()  # their key-up events go to another window
        elif t == pygame.JOYDEVICEADDED:
            if self._open(event.device_index):
                out.append(Action(PAD_ADDED, source="pad", pads=self.pad_count))
        elif t == pygame.JOYDEVICEREMOVED:
            if self.remove_pad(event.instance_id):
                out.append(Action(PAD_REMOVED, source="pad", pads=self.pad_count))
        elif t in (_EV["CONTROLLERBUTTONDOWN"], _EV["CONTROLLERBUTTONUP"],
                   _EV["CONTROLLERAXISMOTION"]) and t is not None:
            pad = self.pads.get(getattr(event, "instance_id", None))
            if pad is not None and pad.kind == "controller":
                self._controller_event(pad, event, out)
        elif t in (pygame.JOYBUTTONDOWN, pygame.JOYBUTTONUP, pygame.JOYHATMOTION,
                   pygame.JOYAXISMOTION):
            pad = self.pads.get(getattr(event, "instance_id", None))
            if pad is not None and pad.kind == "joystick":
                self._joystick_event(pad, event, out)
        return out

    def tick(self):
        """Time-based actions: menu auto-repeat and the Select+Start exit chord."""
        now = self.clock()
        out = []
        if self._held is not None:
            key, vec, source, due = self._held
            if now >= due:
                self._held = (key, vec, source, now + REPEAT_INTERVAL_MS)
                out.append(Action(MOVE, vec, repeat=True, source=source))
        for pad in self.pads.values():
            for _buttons, hold, kind, message in CHORDS:
                since = pad.chord_since.get(kind)
                if since is not None and kind not in pad.chord_fired and now - since >= hold:
                    pad.chord_fired.add(kind)
                    log.info(message)
                    out.append(Action(kind, source="pad"))
        return out

    # -- helpers -----------------------------------------------------------
    def _emit(self, out, kind, vec=None, source="pad"):
        now = self.clock()
        key = (kind, vec)
        last = self._last.get(key)
        if last is not None and now - last < DEBOUNCE_MS:
            return
        self._last[key] = now
        out.append(Action(kind, vec, source=source))

    def _press(self, out, key, vec, source):
        self._held = (key, vec, source, self.clock() + REPEAT_DELAY_MS)
        self._emit(out, MOVE, vec, source)

    def _release(self, key):
        if self._held is not None and self._held[0] == key:
            self._held = None

    def held_modifier(self, name, mod):
        flag = pygame.KMOD_CTRL if name == "ctrl" else pygame.KMOD_SHIFT
        return bool(mod & flag) or bool(self.modifiers.get(name))

    def is_secret_key(self, event):
        """Ctrl+Shift+A, from the event's own modifier flags or the
        modifier keys seen held; A by key or by position."""
        mod = getattr(event, "mod", 0)
        a = event.key == pygame.K_a or getattr(event, "scancode", None) == SCANCODE_A
        return a and self.held_modifier("ctrl", mod) and self.held_modifier("shift", mod)

    def _key_down(self, event, out):
        if self.is_secret_key(event):
            out.append(Action(SECRET, source="key"))  # Ctrl+Shift+A
            return
        if self.pads and self.ignore_keyboard_with_pad and event.key != pygame.K_ESCAPE:
            return  # see module docstring: avoid duplicate pad + key input
        if self.text_mode and event.key in TEXT_KEYS:
            # Not de-duplicated: typing the same letter twice quickly is real.
            out.append(Action(TEXT, source="key", text=TEXT_KEYS[event.key]))
        elif event.key in KEY_MOVES:
            self._press(out, ("key", event.key), KEY_MOVES[event.key], "key")
        elif event.key in KEY_ACTIONS:
            self._emit(out, KEY_ACTIONS[event.key], source="key")
            if out and event.key == pygame.K_ESCAPE:
                out[-1].escape = True

    def _button(self, pad, out, logical, down):
        """Buttons that are part of a chord: back/pause also act on their own;
        the shoulders do nothing alone."""
        if down:
            pad.held.add(logical)
            if logical in ("back", "pause"):
                self._emit(out, BACK if logical == "back" else PAUSE)
        else:
            pad.held.discard(logical)
        for buttons, _hold, kind, _message in CHORDS:
            if buttons <= pad.held:
                pad.chord_since.setdefault(kind, self.clock())
            else:
                pad.chord_since.pop(kind, None)
                pad.chord_fired.discard(kind)

    def _controller_event(self, pad, event, out):
        iid = pad.instance_id
        if event.type == _EV["CONTROLLERAXISMOTION"]:
            if event.axis in (SDL_AXIS_LEFTX, SDL_AXIS_LEFTY):
                value = event.value / 32767.0 if abs(event.value) > 1 else float(event.value)
                pad.axes[event.axis] = max(-1.0, min(1.0, value))
                self._stick(pad, out)
            return
        down = event.type == _EV["CONTROLLERBUTTONDOWN"]
        b = event.button
        if b in SDL_DPAD:
            if down:
                self._press(out, ("pad", iid, "dpad", b), SDL_DPAD[b], "pad")
            else:
                self._release(("pad", iid, "dpad", b))
        elif b in (SDL_A, SDL_X, SDL_Y):
            if down:
                self._emit(out, CONFIRM)
        elif b == SDL_B:
            if down:
                self._emit(out, BACK)
        elif b == SDL_BACK:
            self._button(pad, out, "back", down)
        elif b == SDL_START:
            self._button(pad, out, "pause", down)
        elif b == SDL_L:
            self._button(pad, out, "l", down)
        elif b == SDL_R:
            self._button(pad, out, "r", down)

    def _joystick_event(self, pad, event, out):
        m = pad.mapping
        iid = pad.instance_id
        if event.type == pygame.JOYHATMOTION:
            if event.hat != m["hat"]:
                return
            vec = (event.value[0], -event.value[1])  # pygame hats report up as +1
            if vec == (0, 0):
                self._release(("pad", iid, "hat"))
            elif vec != pad.hat:
                self._press(out, ("pad", iid, "hat"), vec, "pad")
            pad.hat = vec
        elif event.type == pygame.JOYAXISMOTION:
            if event.axis == m["axis_x"]:
                pad.axes[0] = event.value
            elif event.axis == m["axis_y"]:
                pad.axes[1] = -event.value if m["invert_y"] else event.value
            else:
                return
            self._stick(pad, out)
        else:
            down = event.type == pygame.JOYBUTTONDOWN
            b = event.button
            for name, button in m["dpad_buttons"].items():
                if b == button:
                    if down:
                        self._press(out, ("pad", iid, "btn", b), _DPAD_NAMES[name], "pad")
                    else:
                        self._release(("pad", iid, "btn", b))
                    return
            if b in m["confirm"]:
                if down:
                    self._emit(out, CONFIRM)
            elif b in m["back"]:
                self._button(pad, out, "back", down)
            elif b in m["pause"]:
                self._button(pad, out, "pause", down)
            elif b in m["l"]:
                self._button(pad, out, "l", down)
            elif b in m["r"]:
                self._button(pad, out, "r", down)

    def _stick(self, pad, out):
        new = stick_direction(pad.axes[0], pad.axes[1], pad.stick,
                              self.controls["stick_deadzone"], self.controls["stick_release"])
        if new == pad.stick:
            return
        pad.stick = new
        key = ("pad", pad.instance_id, "stick")
        if new is None:
            self._release(key)
        else:
            self._press(out, key, new, "pad")
