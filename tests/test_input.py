import json
import os
import shutil
import tempfile
import unittest

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

import pygame

from snake_game import input as inp
from snake_game import config, storage

UP, DOWN, LEFT, RIGHT = (0, -1), (0, 1), (-1, 0), (1, 0)
PAD = 7  # instance id of the fake pad


def ev(kind, **attrs):
    return pygame.event.Event(kind, **attrs)


def kinds(actions):
    return [(a.kind, a.vec) for a in actions]


class ResolveTest(unittest.TestCase):
    def test_diagonal_turns_perpendicular_to_heading(self):
        self.assertEqual(inp.resolve((1, -1), RIGHT), UP)
        self.assertEqual(inp.resolve((1, -1), LEFT), UP)
        self.assertEqual(inp.resolve((1, -1), UP), RIGHT)
        self.assertEqual(inp.resolve((-1, 1), DOWN), LEFT)

    def test_straight_directions_pass_through(self):
        for d in (UP, DOWN, LEFT, RIGHT):
            self.assertEqual(inp.resolve(d, RIGHT), d)


class StickTest(unittest.TestCase):
    def s(self, x, y, current=None):
        return inp.stick_direction(x, y, current, engage=0.5, release=0.3)

    def test_deadzone(self):
        self.assertIsNone(self.s(0.0, 0.0))
        self.assertIsNone(self.s(0.45, -0.2))
        self.assertEqual(self.s(0.6, 0.1), RIGHT)
        self.assertEqual(self.s(-0.1, -0.9), UP)

    def test_hysteresis_holds_until_release(self):
        self.assertEqual(self.s(0.4, 0.0, RIGHT), RIGHT)   # below engage, above release
        self.assertEqual(self.s(0.31, 0.2, RIGHT), RIGHT)
        self.assertIsNone(self.s(0.25, 0.0, RIGHT))

    def test_other_axis_takes_over_when_it_dominates(self):
        self.assertEqual(self.s(0.5, 0.7, RIGHT), DOWN)
        self.assertEqual(self.s(0.8, 0.45, RIGHT), RIGHT)  # not dominant: keep

    def test_diagonal_with_hysteresis(self):
        self.assertEqual(self.s(0.7, -0.7), (1, -1))
        self.assertEqual(self.s(0.7, -0.45, (1, -1)), (1, -1))  # wobble near 45 degrees
        self.assertEqual(self.s(0.7, -0.2, (1, -1)), RIGHT)


class ControlsFileTest(unittest.TestCase):
    def test_defaults(self):
        c = inp.load_controls(None)
        self.assertEqual(c["stick_deadzone"], 0.5)
        self.assertEqual(c["joystick"], inp.DEFAULT_JOYSTICK)
        self.assertEqual(c["keyboard_with_pad"], "auto")

    def test_shipped_file_matches_defaults(self):
        raw = storage.read_json(os.path.join(config.GAME_DIR, "controls.json"))
        self.assertIsInstance(raw, dict)
        self.assertEqual(inp.load_controls(raw), inp.load_controls(None))

    def test_bad_json_falls_back_to_defaults(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "controls.json")
            with open(path, "w") as fh:
                fh.write('{"stick_deadzone": 0.4,')
            with self.assertLogs("snake", level="WARNING"):
                raw = storage.read_json(path, None)
        finally:
            shutil.rmtree(tmp)
        self.assertEqual(inp.load_controls(raw), inp.load_controls(None))

    def test_bad_values_are_ignored(self):
        c = inp.load_controls({
            "stick_deadzone": "high", "stick_release": True, "use_sdl_controller": 1,
            "keyboard_with_pad": "sometimes", "force_joystick": "8BitDo",
            "joystick": {"confirm": [0, "x"], "hat": -1, "axis_x": 2.5, "invert_y": "yes",
                         "dpad_buttons": {"up": 11, "jump": 3, "down": False}},
            "pads": ["nope"],
        })
        defaults = inp.load_controls(None)
        for k in ("stick_deadzone", "stick_release", "use_sdl_controller",
                  "keyboard_with_pad", "force_joystick", "pads"):
            self.assertEqual(c[k], defaults[k], k)
        j = c["joystick"]
        self.assertEqual(j["confirm"], inp.DEFAULT_JOYSTICK["confirm"])
        self.assertEqual((j["hat"], j["axis_x"], j["invert_y"]), (0, 0, False))
        self.assertEqual(j["dpad_buttons"], {"up": 11})

    def test_overrides(self):
        c = inp.load_controls({
            "stick_deadzone": 0.6, "stick_release": 0.8, "keyboard_with_pad": "allow",
            "joystick": {"confirm": [1], "pause": [11], "invert_y": True},
            "pads": {"Retro": {"hat": 1}},
        })
        self.assertEqual(c["stick_deadzone"], 0.6)
        self.assertLess(c["stick_release"], c["stick_deadzone"])  # repaired
        self.assertEqual(c["keyboard_with_pad"], "allow")
        self.assertEqual(c["joystick"]["confirm"], [1])
        # Per-pad entries inherit the (overridden) general mapping.
        self.assertEqual(c["pads"]["Retro"]["hat"], 1)
        self.assertEqual(c["pads"]["Retro"]["pause"], [11])

    def test_mapping_for_matches_name_fragment(self):
        mgr = inp.InputManager({"pads": {"retro": {"hat": 2}}}, init_controller=False)
        self.assertEqual(mgr.mapping_for("USB RetroPad 2")["hat"], 2)
        self.assertEqual(mgr.mapping_for("Other pad")["hat"], 0)


class PadToKeyboardFileTest(unittest.TestCase):
    """snake.pygame.keys: what Batocera's pad-to-keyboard sends for each button.

    Batocera merges it over its own pygame mapping (first file wins per
    button), so every button the system file maps must be overridden here.
    """

    EVDEV_TO_PYGAME = {"KEY_UP": pygame.K_UP, "KEY_DOWN": pygame.K_DOWN,
                       "KEY_LEFT": pygame.K_LEFT, "KEY_RIGHT": pygame.K_RIGHT,
                       "KEY_ENTER": pygame.K_RETURN, "KEY_BACKSPACE": pygame.K_BACKSPACE,
                       "KEY_SPACE": pygame.K_SPACE, "KEY_F13": pygame.K_F13}
    # Buttons in Batocera's /usr/share/evmapy/pygame.keys (except the mouse stick).
    SYSTEM_TRIGGERS = {"start", "select", "hotkey", "a", "b", "x", "y", "pageup", "pagedown",
                       "l2", "r2", "l3", "r3", "left", "right", "up", "down", "joystick1left",
                       "joystick1right", "joystick1up", "joystick1down"}
    EXPECTED = {"up": (inp.MOVE, UP), "joystick1up": (inp.MOVE, UP),
                "down": (inp.MOVE, DOWN), "left": (inp.MOVE, LEFT), "right": (inp.MOVE, RIGHT),
                "a": (inp.CONFIRM, None), "x": (inp.CONFIRM, None), "y": (inp.CONFIRM, None),
                "b": (inp.BACK, None), "select": (inp.BACK, None), "start": (inp.PAUSE, None),
                "hotkey": None, "pageup": None, "r2": None}

    def setUp(self):
        with open(os.path.join(config.GAME_DIR, "snake.pygame.keys")) as fh:
            self.actions = {a["trigger"]: a for a in json.load(fh)["actions_player1"]}

    def test_overrides_every_system_button(self):
        self.assertEqual(set(self.actions), self.SYSTEM_TRIGGERS)
        for action in self.actions.values():
            self.assertEqual(action["type"], "key")
            self.assertEqual(len(action["target"]), 1)
            self.assertIn(action["target"][0], self.EVDEV_TO_PYGAME)

    def test_keys_mean_the_same_as_the_buttons(self):
        for trigger, expected in self.EXPECTED.items():
            mgr = inp.InputManager(init_controller=False, batocera=True)
            key = self.EVDEV_TO_PYGAME[self.actions[trigger]["target"][0]]
            out = mgr.process(ev(pygame.KEYDOWN, key=key, mod=0))
            self.assertEqual(kinds(out), [expected] if expected else [], trigger)
            self.assertFalse(out and out[0].escape, trigger)


class ManagerTest(unittest.TestCase):
    """Drives InputManager with synthetic events and a fake clock."""

    def make(self, kind="controller", controls=None, batocera=False, pad=True):
        self.now = 1000
        mgr = inp.InputManager(controls, clock=lambda: self.now, init_controller=False,
                               batocera=batocera)
        if pad:
            mgr.add_pad(inp.Pad(PAD, "Test pad", kind, mgr.mapping_for("Test pad")))
        return mgr

    def wait(self, ms):
        self.now += ms

    # -- controller (SDL GameController) ------------------------------------
    def btn(self, b, down=True):
        t = pygame.CONTROLLERBUTTONDOWN if down else pygame.CONTROLLERBUTTONUP
        return ev(t, instance_id=PAD, button=b)

    def test_controller_buttons(self):
        mgr = self.make()
        expected = {inp.SDL_A: inp.CONFIRM, inp.SDL_X: inp.CONFIRM, inp.SDL_Y: inp.CONFIRM,
                    inp.SDL_B: inp.BACK, inp.SDL_BACK: inp.BACK, inp.SDL_START: inp.PAUSE}
        for button, kind in expected.items():
            self.wait(100)
            out = mgr.process(self.btn(button))
            mgr.process(self.btn(button, down=False))
            self.assertEqual(kinds(out), [(kind, None)], button)
            self.assertEqual(out[0].source, "pad")
        self.assertEqual(mgr.process(self.btn(inp.SDL_GUIDE)), [])

    def test_dpad_auto_repeat(self):
        mgr = self.make()
        self.assertEqual(kinds(mgr.process(self.btn(12))), [(inp.MOVE, DOWN)])
        self.wait(inp.REPEAT_DELAY_MS - 1)
        self.assertEqual(mgr.tick(), [])
        self.wait(1)
        out = mgr.tick()
        self.assertEqual(kinds(out), [(inp.MOVE, DOWN)])
        self.assertTrue(out[0].repeat)
        self.wait(inp.REPEAT_INTERVAL_MS)
        self.assertEqual(len(mgr.tick()), 1)
        mgr.process(self.btn(12, down=False))
        self.wait(1000)
        self.assertEqual(mgr.tick(), [])

    def test_controller_stick_emits_on_change_only(self):
        mgr = self.make()
        axis = pygame.CONTROLLERAXISMOTION
        out = mgr.process(ev(axis, instance_id=PAD, axis=inp.SDL_AXIS_LEFTX, value=30000))
        self.assertEqual(kinds(out), [(inp.MOVE, RIGHT)])
        out = mgr.process(ev(axis, instance_id=PAD, axis=inp.SDL_AXIS_LEFTX, value=20000))
        self.assertEqual(out, [])  # still right
        out = mgr.process(ev(axis, instance_id=PAD, axis=inp.SDL_AXIS_LEFTX, value=0))
        self.assertEqual(out, [])
        self.wait(100)
        out = mgr.process(ev(axis, instance_id=PAD, axis=inp.SDL_AXIS_LEFTY, value=-32768))
        self.assertEqual(kinds(out), [(inp.MOVE, UP)])

    def test_controller_ignores_raw_joystick_events(self):
        """SDL sends both kinds of event for a recognised pad: use only one."""
        mgr = self.make()
        self.assertEqual(mgr.process(ev(pygame.JOYBUTTONDOWN, instance_id=PAD, button=0)), [])
        self.assertEqual(mgr.process(ev(pygame.JOYHATMOTION, instance_id=PAD, hat=0,
                                        value=(0, 1))), [])

    def test_unknown_device_ignored(self):
        mgr = self.make()
        self.assertEqual(mgr.process(ev(pygame.CONTROLLERBUTTONDOWN, instance_id=99,
                                        button=0)), [])

    # -- raw joystick -------------------------------------------------------
    def hat(self, x, y):
        return ev(pygame.JOYHATMOTION, instance_id=PAD, hat=0, value=(x, y))

    def test_hat_directions_and_diagonals(self):
        mgr = self.make("joystick")
        self.assertEqual(kinds(mgr.process(self.hat(0, 1))), [(inp.MOVE, UP)])
        self.wait(100)
        self.assertEqual(kinds(mgr.process(self.hat(1, 1))), [(inp.MOVE, (1, -1))])
        self.wait(100)
        self.assertEqual(kinds(mgr.process(self.hat(1, 0))), [(inp.MOVE, RIGHT)])
        self.assertEqual(mgr.process(self.hat(0, 0)), [])
        self.wait(100)
        self.assertEqual(kinds(mgr.process(self.hat(1, 0))), [(inp.MOVE, RIGHT)])

    def test_other_hats_ignored(self):
        mgr = self.make("joystick")
        self.assertEqual(mgr.process(ev(pygame.JOYHATMOTION, instance_id=PAD, hat=1,
                                        value=(0, 1))), [])

    def test_joystick_axes_and_inversion(self):
        mgr = self.make("joystick", {"joystick": {"axis_x": 3, "axis_y": 4, "invert_y": True}})
        out = mgr.process(ev(pygame.JOYAXISMOTION, instance_id=PAD, axis=0, value=1.0))
        self.assertEqual(out, [])  # not the mapped axis
        out = mgr.process(ev(pygame.JOYAXISMOTION, instance_id=PAD, axis=4, value=1.0))
        self.assertEqual(kinds(out), [(inp.MOVE, UP)])

    def test_joystick_buttons(self):
        mgr = self.make("joystick", {"joystick": {"dpad_buttons": {"left": 13}}})
        cases = [(0, inp.CONFIRM, None), (2, inp.CONFIRM, None), (3, inp.CONFIRM, None),
                 (1, inp.BACK, None), (6, inp.BACK, None),
                 (9, inp.PAUSE, None), (13, inp.MOVE, LEFT)]
        for button, kind, vec in cases:
            self.wait(100)
            out = mgr.process(ev(pygame.JOYBUTTONDOWN, instance_id=PAD, button=button))
            mgr.process(ev(pygame.JOYBUTTONUP, instance_id=PAD, button=button))
            self.assertEqual(kinds(out), [(kind, vec)], button)
        self.assertEqual(mgr.process(ev(pygame.JOYBUTTONDOWN, instance_id=PAD, button=5)), [])

    # -- de-duplication, keyboard and exit chord ----------------------------
    def test_debounce_identical_actions(self):
        mgr = self.make()
        self.assertEqual(len(mgr.process(self.btn(inp.SDL_A))), 1)
        mgr.process(self.btn(inp.SDL_A, down=False))
        self.wait(inp.DEBOUNCE_MS - 1)
        self.assertEqual(mgr.process(self.btn(inp.SDL_X)), [])  # same action, too soon
        self.wait(1)
        self.assertEqual(len(mgr.process(self.btn(inp.SDL_Y))), 1)

    def test_pad_and_key_duplicates_collapse(self):
        mgr = self.make(batocera=False)  # keyboard allowed alongside the pad
        self.assertEqual(len(mgr.process(self.btn(11))), 1)
        out = mgr.process(ev(pygame.KEYDOWN, key=pygame.K_UP, mod=0))
        self.assertEqual(out, [])

    def test_keyboard_ignored_with_pad_on_batocera(self):
        mgr = self.make(batocera=True)
        self.assertEqual(mgr.process(ev(pygame.KEYDOWN, key=pygame.K_UP, mod=0)), [])
        self.assertEqual(mgr.process(ev(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0)), [])
        out = mgr.process(ev(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0))
        self.assertEqual(kinds(out), [(inp.BACK, None)])

    def test_keyboard_works_without_pad_on_batocera(self):
        mgr = self.make(batocera=True, pad=False)
        out = mgr.process(ev(pygame.KEYDOWN, key=pygame.K_UP, mod=0))
        self.assertEqual(kinds(out), [(inp.MOVE, UP)])

    def test_keyboard_works_with_pad_elsewhere(self):
        mgr = self.make(batocera=False)
        out = mgr.process(ev(pygame.KEYDOWN, key=pygame.K_a, mod=0))
        self.assertEqual(kinds(out), [(inp.MOVE, LEFT)])
        self.assertEqual(out[0].source, "key")

    def test_keyboard_policy_override(self):
        mgr = self.make(controls={"keyboard_with_pad": "ignore"}, batocera=False)
        self.assertEqual(mgr.process(ev(pygame.KEYDOWN, key=pygame.K_UP, mod=0)), [])
        mgr = self.make(controls={"keyboard_with_pad": "allow"}, batocera=True)
        self.assertEqual(len(mgr.process(ev(pygame.KEYDOWN, key=pygame.K_UP, mod=0))), 1)

    def test_keyboard_actions(self):
        mgr = self.make(pad=False)
        cases = {pygame.K_RETURN: inp.CONFIRM, pygame.K_SPACE: inp.PAUSE, pygame.K_p: inp.PAUSE,
                 pygame.K_ESCAPE: inp.BACK, pygame.K_r: inp.RESTART}
        for k, kind in cases.items():
            self.wait(100)
            self.assertEqual(kinds(mgr.process(ev(pygame.KEYDOWN, key=k, mod=0))),
                             [(kind, None)], k)
        self.assertEqual(mgr.process(ev(pygame.KEYDOWN, key=pygame.K_q, mod=0)), [])
        self.assertEqual(mgr.process(ev(pygame.KEYDOWN, key=pygame.K_F13, mod=0)), [])
        self.wait(100)
        esc = mgr.process(ev(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0))
        self.wait(100)
        bksp = mgr.process(ev(pygame.KEYDOWN, key=pygame.K_BACKSPACE, mod=0))
        self.assertTrue(esc[0].escape)
        self.assertFalse(bksp[0].escape)

    def test_text_mode(self):
        mgr = self.make(pad=False)
        mgr.text_mode = True
        key = lambda k: mgr.process(ev(pygame.KEYDOWN, key=k, mod=0))  # noqa: E731
        typed = [a.text for k in (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d, pygame.K_r,
                                  pygame.K_p, pygame.K_SPACE, pygame.K_7, pygame.K_MINUS,
                                  pygame.K_PERIOD, pygame.K_w) for a in key(k)]
        self.assertEqual("".join(typed), "WASDRP 7-.W")  # repeats aren't de-duplicated
        self.assertEqual(kinds(key(pygame.K_UP)), [(inp.MOVE, UP)])
        self.wait(100)
        self.assertEqual(kinds(key(pygame.K_RETURN)), [(inp.CONFIRM, None)])
        self.assertEqual(kinds(key(pygame.K_BACKSPACE)), [(inp.BACK, None)])
        mgr.text_mode = False
        self.wait(100)
        self.assertEqual(kinds(key(pygame.K_w)), [(inp.MOVE, UP)])

    def test_text_mode_still_ignores_keyboard_with_pad_on_batocera(self):
        mgr = self.make(batocera=True)
        mgr.text_mode = True
        self.assertEqual(mgr.process(ev(pygame.KEYDOWN, key=pygame.K_a, mod=0)), [])

    def test_held_key_repeats_until_released(self):
        mgr = self.make(pad=False)
        mgr.process(ev(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0))
        self.wait(inp.REPEAT_DELAY_MS)
        self.assertEqual(kinds(mgr.tick()), [(inp.MOVE, DOWN)])
        mgr.process(ev(pygame.KEYUP, key=pygame.K_DOWN, mod=0))
        self.wait(1000)
        self.assertEqual(mgr.tick(), [])

    def test_select_start_chord_quits_once(self):
        mgr = self.make()
        mgr.process(self.btn(inp.SDL_BACK))
        mgr.process(self.btn(inp.SDL_START))
        self.assertEqual(mgr.tick(), [])
        self.wait(inp.CHORD_HOLD_MS - 1)
        self.assertEqual(mgr.tick(), [])
        self.wait(1)
        self.assertEqual(kinds(mgr.tick()), [(inp.QUIT, None)])
        self.wait(1000)
        self.assertEqual(mgr.tick(), [])

    def test_holding_l_and_r_opens_the_secret_menu(self):
        mgr = self.make()
        self.assertEqual(mgr.process(self.btn(inp.SDL_L)), [])   # no action on its own
        self.assertEqual(mgr.process(self.btn(inp.SDL_R)), [])
        self.wait(inp.SECRET_HOLD_MS - 1)
        self.assertEqual(mgr.tick(), [])
        self.wait(1)
        with self.assertLogs("snake", level="INFO"):
            self.assertEqual(kinds(mgr.tick()), [(inp.SECRET, None)])
        self.wait(5000)
        self.assertEqual(mgr.tick(), [])                         # once per hold
        mgr.process(self.btn(inp.SDL_R, down=False))
        mgr.process(self.btn(inp.SDL_R))
        self.wait(inp.SECRET_HOLD_MS)
        with self.assertLogs("snake", level="INFO"):
            self.assertEqual(kinds(mgr.tick()), [(inp.SECRET, None)])  # again after re-pressing

    def test_l_and_r_released_early_or_alone(self):
        mgr = self.make()
        mgr.process(self.btn(inp.SDL_L))
        self.wait(5000)
        self.assertEqual(mgr.tick(), [])                         # L alone
        mgr.process(self.btn(inp.SDL_R))
        self.wait(1000)
        mgr.process(self.btn(inp.SDL_L, down=False))
        self.wait(5000)
        self.assertEqual(mgr.tick(), [])                         # let go after 1 s

    def test_raw_joystick_shoulders(self):
        mgr = self.make("joystick")
        for b in (4, 5):
            self.assertEqual(mgr.process(ev(pygame.JOYBUTTONDOWN, instance_id=PAD, button=b)), [])
        self.wait(inp.SECRET_HOLD_MS)
        with self.assertLogs("snake", level="INFO"):
            self.assertEqual(kinds(mgr.tick()), [(inp.SECRET, None)])

    def test_ctrl_shift_a(self):
        ctrl_shift = pygame.KMOD_LCTRL | pygame.KMOD_LSHIFT
        for batocera, text_mode in ((False, False), (True, False), (False, True)):
            mgr = self.make(batocera=batocera)  # a pad is connected
            mgr.text_mode = text_mode
            out = mgr.process(ev(pygame.KEYDOWN, key=pygame.K_a, mod=ctrl_shift))
            self.assertEqual(kinds(out), [(inp.SECRET, None)], (batocera, text_mode))
        mgr = self.make(pad=False)
        self.assertEqual(kinds(mgr.process(ev(pygame.KEYDOWN, key=pygame.K_a,
                                              mod=pygame.KMOD_LSHIFT))), [(inp.MOVE, LEFT)])

    def test_ctrl_shift_a_without_mod_flags(self):
        """Some desktops send the A key with no modifier flags even while Ctrl
        and Shift are held: the held modifier keys are tracked instead."""
        mgr = self.make(pad=False)
        down = lambda k: mgr.process(ev(pygame.KEYDOWN, key=k, mod=0, scancode=0))  # noqa: E731
        up = lambda k: mgr.process(ev(pygame.KEYUP, key=k, mod=0))  # noqa: E731
        down(pygame.K_RCTRL)
        down(pygame.K_LSHIFT)
        self.assertEqual(kinds(down(pygame.K_a)), [(inp.SECRET, None)])
        up(pygame.K_LSHIFT)
        self.wait(100)
        self.assertEqual(kinds(down(pygame.K_a)), [(inp.MOVE, LEFT)])  # Ctrl+A is just A
        up(pygame.K_RCTRL)

    def test_ctrl_shift_a_by_key_position(self):
        mgr = self.make(pad=False)
        both = pygame.KMOD_LCTRL | pygame.KMOD_LSHIFT
        out = mgr.process(ev(pygame.KEYDOWN, key=pygame.K_q, mod=both, scancode=inp.SCANCODE_A))
        self.assertEqual(kinds(out), [(inp.SECRET, None)])  # e.g. an AZERTY keyboard

    def test_focus_loss_forgets_held_modifiers(self):
        mgr = self.make(pad=False)
        mgr.process(ev(pygame.KEYDOWN, key=pygame.K_LCTRL, mod=0))
        mgr.process(ev(pygame.KEYDOWN, key=pygame.K_LSHIFT, mod=0))
        mgr.process(ev(pygame.WINDOWFOCUSLOST))
        out = mgr.process(ev(pygame.KEYDOWN, key=pygame.K_a, mod=0))
        self.assertEqual(kinds(out), [(inp.MOVE, LEFT)])

    def test_chord_released_early_does_nothing(self):
        mgr = self.make()
        mgr.process(self.btn(inp.SDL_BACK))
        mgr.process(self.btn(inp.SDL_START))
        mgr.tick()
        self.wait(300)
        mgr.process(self.btn(inp.SDL_START, down=False))
        self.wait(1000)
        self.assertEqual(mgr.tick(), [])

    # -- hot-plugging -------------------------------------------------------
    def test_removal(self):
        mgr = self.make()
        mgr.process(self.btn(12))  # hold the d-pad...
        with self.assertLogs("snake", level="INFO"):
            out = mgr.process(ev(pygame.JOYDEVICEREMOVED, instance_id=PAD))
        self.assertEqual(kinds(out), [(inp.PAD_REMOVED, None)])
        self.assertEqual(out[0].pads, 0)
        self.wait(1000)
        self.assertEqual(mgr.tick(), [])  # ...the repeat stops with it
        self.assertEqual(mgr.process(ev(pygame.JOYDEVICEREMOVED, instance_id=PAD)), [])


if __name__ == "__main__":
    unittest.main()
