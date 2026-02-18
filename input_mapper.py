import asyncio
from evdev import InputDevice, categorize, ecodes
from typing import List, Tuple, Optional, Set

# --- Linux KEY_* -> HID Usage IDs for Keyboard (0x07 page) ---
# Only common keys shown; extend as needed.
LINUX_KEY_TO_HID = {
    ecodes.KEY_A: 0x04, ecodes.KEY_B: 0x05, ecodes.KEY_C: 0x06, ecodes.KEY_D: 0x07,
    ecodes.KEY_E: 0x08, ecodes.KEY_F: 0x09, ecodes.KEY_G: 0x0A, ecodes.KEY_H: 0x0B,
    ecodes.KEY_I: 0x0C, ecodes.KEY_J: 0x0D, ecodes.KEY_K: 0x0E, ecodes.KEY_L: 0x0F,
    ecodes.KEY_M: 0x10, ecodes.KEY_N: 0x11, ecodes.KEY_O: 0x12, ecodes.KEY_P: 0x13,
    ecodes.KEY_Q: 0x14, ecodes.KEY_R: 0x15, ecodes.KEY_S: 0x16, ecodes.KEY_T: 0x17,
    ecodes.KEY_U: 0x18, ecodes.KEY_V: 0x19, ecodes.KEY_W: 0x1A, ecodes.KEY_X: 0x1B,
    ecodes.KEY_Y: 0x1C, ecodes.KEY_Z: 0x1D,
    ecodes.KEY_1: 0x1E, ecodes.KEY_2: 0x1F, ecodes.KEY_3: 0x20, ecodes.KEY_4: 0x21,
    ecodes.KEY_5: 0x22, ecodes.KEY_6: 0x23, ecodes.KEY_7: 0x24, ecodes.KEY_8: 0x25,
    ecodes.KEY_9: 0x26, ecodes.KEY_0: 0x27,
    ecodes.KEY_ENTER: 0x28, ecodes.KEY_ESC: 0x29, ecodes.KEY_BACKSPACE: 0x2A,
    ecodes.KEY_TAB: 0x2B, ecodes.KEY_SPACE: 0x2C,
    ecodes.KEY_MINUS: 0x2D, ecodes.KEY_EQUAL: 0x2E, ecodes.KEY_LEFTBRACE: 0x2F, ecodes.KEY_RIGHTBRACE: 0x30,
    ecodes.KEY_BACKSLASH: 0x31, ecodes.KEY_SEMICOLON: 0x33, ecodes.KEY_APOSTROPHE: 0x34,
    ecodes.KEY_GRAVE: 0x35, ecodes.KEY_COMMA: 0x36, ecodes.KEY_DOT: 0x37, ecodes.KEY_SLASH: 0x38,
    ecodes.KEY_CAPSLOCK: 0x39,
    ecodes.KEY_F1: 0x3A, ecodes.KEY_F2: 0x3B, ecodes.KEY_F3: 0x3C, ecodes.KEY_F4: 0x3D,
    ecodes.KEY_F5: 0x3E, ecodes.KEY_F6: 0x3F, ecodes.KEY_F7: 0x40, ecodes.KEY_F8: 0x41,
    ecodes.KEY_F9: 0x42, ecodes.KEY_F10: 0x43, ecodes.KEY_F11: 0x44, ecodes.KEY_F12: 0x45,
    ecodes.KEY_SYSRQ: 0x46, ecodes.KEY_SCROLLLOCK: 0x47, ecodes.KEY_PAUSE: 0x48,
    ecodes.KEY_INSERT: 0x49, ecodes.KEY_HOME: 0x4A, ecodes.KEY_PAGEUP: 0x4B,
    ecodes.KEY_DELETE: 0x4C, ecodes.KEY_END: 0x4D, ecodes.KEY_PAGEDOWN: 0x4E,
    ecodes.KEY_RIGHT: 0x4F, ecodes.KEY_LEFT: 0x50, ecodes.KEY_DOWN: 0x51, ecodes.KEY_UP: 0x52,
    ecodes.KEY_NUMLOCK: 0x53,
}

# Modifiers bitfield (HID keyboard report byte 0)
MODIFIER_BITS = {
    'LCTRL': 0x01,
    'LSHIFT': 0x02,
    'LALT': 0x04,
    'LGUI': 0x08,
    'RCTRL': 0x10,
    'RSHIFT': 0x20,
    'RALT': 0x40,
    'RGUI': 0x80,
}

LINUX_KEY_TO_MOD = {
    ecodes.KEY_LEFTCTRL: 'LCTRL', ecodes.KEY_RIGHTCTRL: 'RCTRL',
    ecodes.KEY_LEFTSHIFT: 'LSHIFT', ecodes.KEY_RIGHTSHIFT: 'RSHIFT',
    ecodes.KEY_LEFTALT: 'LALT', ecodes.KEY_RIGHTALT: 'RALT',
    ecodes.KEY_LEFTMETA: 'LGUI', ecodes.KEY_RIGHTMETA: 'RGUI'
}

# Consumer control usages (0x0C page)
CONSUMER_USAGES = {
    'AC_HOME': 0x0223,
    'AC_BACK': 0x0224,
    'AC_FORWARD': 0x0225,
    'AC_REFRESH': 0x0227,
    'SCAN_NEXT_TRACK': 0x00B5,
    'SCAN_PREV_TRACK': 0x00B6,
    'STOP': 0x00B7,
    'PLAY_PAUSE': 0x00CD,
    'MUTE': 0x00E2,
    'VOLUME_INCREMENT': 0x00E9,
    'VOLUME_DECREMENT': 0x00EA,
}

LINUX_KEY_TO_CONSUMER = {
    ecodes.KEY_BACK: 'AC_BACK',
    ecodes.KEY_FORWARD: 'AC_FORWARD',
    ecodes.KEY_HOMEPAGE: 'AC_HOME',
    ecodes.KEY_REFRESH: 'AC_REFRESH',
    ecodes.KEY_NEXTSONG: 'SCAN_NEXT_TRACK',
    ecodes.KEY_PREVIOUSSONG: 'SCAN_PREV_TRACK',
    ecodes.KEY_STOPCD: 'STOP',
    ecodes.KEY_PLAYPAUSE: 'PLAY_PAUSE',
    ecodes.KEY_MUTE: 'MUTE',
    ecodes.KEY_VOLUMEUP: 'VOLUME_INCREMENT',
    ecodes.KEY_VOLUMEDOWN: 'VOLUME_DECREMENT',
}

class InputSources:
    def __init__(self, keyboard_path: str, mouse_path: str, mouse_extra_path: str | None = None):
        self.kb = InputDevice(keyboard_path)
        self.ms = InputDevice(mouse_path)
        self.ms_extra = InputDevice(mouse_extra_path) if mouse_extra_path else None

# Helper to build keyboard report: (modifiers, [keys up to 6])
class KbState:
    def __init__(self):
        self.pressed: Set[int] = set()

    def update(self, code: int, down: bool):
        if down:
            self.pressed.add(code)
        else:
            self.pressed.discard(code)

    def build_report(self) -> Tuple[int, list[int]]:
        mods = 0
        keys: list[int] = []
        # modifiers
        for key, modname in LINUX_KEY_TO_MOD.items():
            if key in self.pressed:
                mods |= MODIFIER_BITS[modname]
        # non-mod keys
        for key in list(self.pressed):
            if key in LINUX_KEY_TO_MOD:
                continue
            hid = LINUX_KEY_TO_HID.get(key)
            if hid and hid not in keys:
                keys.append(hid)
            if len(keys) >= 6:
                break
        return mods, keys

async def keyboard_loop(src: InputDevice, send_kb, on_switch_slot):
    """Read keyboard events, detect Ctrl+Alt+1/2/3, send HID keyboard reports."""
    state = KbState()
    CTRL = {ecodes.KEY_LEFTCTRL, ecodes.KEY_RIGHTCTRL}
    ALT = {ecodes.KEY_LEFTALT, ecodes.KEY_RIGHTALT}
    async for event in src.async_read_loop():
        if event.type != ecodes.EV_KEY:
            continue
        key_event = categorize(event)
        code = key_event.scancode
        down = key_event.keystate == key_event.key_down
        state.update(code, down)

        # Hotkeys: Ctrl+Alt+1/2/3 (when key goes down)
        pressed = state.pressed
        is_ctrl = any(k in pressed for k in CTRL)
        is_alt = any(k in pressed for k in ALT)
        if down and is_ctrl and is_alt:
            if code == ecodes.KEY_1:
                await on_switch_slot(0)
                continue
            if code == ecodes.KEY_2:
                await on_switch_slot(1)
                continue
            if code == ecodes.KEY_3:
                await on_switch_slot(2)
                continue

        mods, keys = state.build_report()
        await send_kb(mods, keys)

async def mouse_loop(src: InputDevice, send_mouse):
    buttons = 0
    dx = dy = wheel = 0
    async for event in src.async_read_loop():
        if event.type == ecodes.EV_REL:
            if event.code == ecodes.REL_X:
                dx += event.value
            elif event.code == ecodes.REL_Y:
                dy += event.value
            elif event.code == ecodes.REL_WHEEL:
                wheel += event.value
        elif event.type == ecodes.EV_KEY:
            if event.code == ecodes.BTN_LEFT:
                buttons = (buttons | 0x01) if event.value else (buttons & ~0x01)
            elif event.code == ecodes.BTN_RIGHT:
                buttons = (buttons | 0x02) if event.value else (buttons & ~0x02)
            elif event.code == ecodes.BTN_MIDDLE:
                buttons = (buttons | 0x04) if event.value else (buttons & ~0x04)
        # Throttle: send on meaningful change
        if dx or dy or wheel or event.type == ecodes.EV_KEY:
            await send_mouse(buttons, max(-127, min(127, dx)), max(-127, min(127, dy)), max(-127, min(127, wheel)))
            dx = dy = wheel = 0

async def mouse_extra_loop(src: InputDevice, send_consumer):
    async for event in src.async_read_loop():
        if event.type != ecodes.EV_KEY:
            continue
        key_event = categorize(event)
        code = key_event.scancode
        down = key_event.keystate == key_event.key_down
        if not down:
            # Consumer control is typically sent as press+release with value
            # We send 0 on key-up
            await send_consumer(0)
            continue
        usage_name = LINUX_KEY_TO_CONSUMER.get(code)
        if usage_name:
            usage_id = CONSUMER_USAGES[usage_name]
            await send_consumer(usage_id)
