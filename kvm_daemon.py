#!/usr/bin/env python3
import asyncio
import json
import os
import signal
import sys
import logging
from typing import Optional

from evdev import InputDevice

from input_mapper import InputSources, keyboard_loop, mouse_loop, mouse_extra_loop
from hid_descriptors import KEYBOARD_MOUSE_CONSUMER_REPORT_MAP
from ble_hid import BleHidPeripheral

CONFIG_PATH = os.path.join(os.path.dirname(__file__), 'config.json')

logger = logging.getLogger('bt-kvm')

class SlotManager:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.slots = cfg.get('slots', [])
        self.active_idx = 0

    def save(self):
        with open(CONFIG_PATH, 'w') as f:
            json.dump(self.cfg, f, indent=2)

    def get_active_address(self) -> Optional[str]:
        addr = self.slots[self.active_idx].get('address')
        return addr or None

    def set_slot_address_if_empty(self, address: str):
        for s in self.slots:
            if s.get('address') == address:
                return
        for s in self.slots:
            if not s.get('address'):
                s['address'] = address
                self.save()
                logger.info('Assigned new peer %s to %s', address, s.get('label'))
                return
        logger.info('All slots already populated; not assigning %s', address)

    async def switch_to(self, idx: int, ble: BleHidPeripheral):
        idx = max(0, min(2, idx))
        if idx == self.active_idx:
            return
        old_addr = self.get_active_address()
        self.active_idx = idx
        new_addr = self.get_active_address()
        logger.info('Switching slot: %s -> %s', old_addr, new_addr)
        if old_addr:
            ble.disconnect_peer(old_addr)
        # Directed advertising to target, if available
        if new_addr:
            ble.set_directed_peer(new_addr)
        else:
            ble.set_directed_peer(None)

async def main():
    # Load config
    if not os.path.exists(CONFIG_PATH):
        # Bootstrap from example
        ex_path = os.path.join(os.path.dirname(__file__), 'config.example.json')
        if os.path.exists(ex_path):
            with open(ex_path, 'r') as f:
                cfg = json.load(f)
            with open(CONFIG_PATH, 'w') as f:
                json.dump(cfg, f, indent=2)
        else:
            print('Missing config.json and config.example.json')
            sys.exit(1)
    with open(CONFIG_PATH, 'r') as f:
        cfg = json.load(f)

    # Logging
    level = getattr(logging, cfg.get('logging', {}).get('level', 'INFO'))
    logging.basicConfig(level=level, format='[%(asctime)s] %(levelname)s %(name)s: %(message)s')
    logfile = cfg.get('logging', {}).get('file')
    if logfile:
        fh = logging.FileHandler(logfile)
        fh.setLevel(level)
        fh.setFormatter(logging.Formatter('[%(asctime)s] %(levelname)s %(name)s: %(message)s'))
        logging.getLogger().addHandler(fh)

    logger.info('Starting BT-KVM')

    # BLE HID peripheral
    ble = BleHidPeripheral(cfg.get('device_name', 'Pi-BT-KVM'), int(cfg.get('appearance', 960)), KEYBOARD_MOUSE_CONSUMER_REPORT_MAP)
    ble.register()

    # Auto-assign newly connected peers to first empty slot
    def _on_connect(addr: str):
        logger.info('Connected peer: %s', addr)
        slots.set_slot_address_if_empty(addr)
    def _on_disconnect(addr: str):
        logger.info('Peer disconnected: %s', addr)
    ble.set_on_connect(_on_connect)
    ble.set_on_disconnect(_on_disconnect)

    # Input sources
    sources = InputSources(cfg['keyboard_event'], cfg['mouse_event'], cfg.get('mouse_extra_event'))

    slots = SlotManager(cfg)

    # Start with directed advertising for active slot (if defined)
    addr = slots.get_active_address()
    ble.set_directed_peer(addr)

    loop = asyncio.get_event_loop()

    async def send_kb(mods, keys):
        ble.send_keyboard(mods, keys)

    async def send_mouse(buttons, dx, dy, wheel):
        ble.send_mouse(buttons, dx, dy, wheel)

    async def send_consumer(usage_id):
        ble.send_consumer(usage_id)

    async def on_switch_slot(idx: int):
        await slots.switch_to(idx, ble)

    # Capture tasks
    tasks = [
        loop.create_task(keyboard_loop(sources.kb, send_kb, on_switch_slot)),
        loop.create_task(mouse_loop(sources.ms, send_mouse)),
    ]
    if sources.ms_extra:
        tasks.append(loop.create_task(mouse_extra_loop(sources.ms_extra, send_consumer)))

    # Run GLib mainloop for D-Bus alongside asyncio
    from threading import Thread
    from ble_hid import MAIN_LOOP
    def run_glib():
        from ble_hid import GLib
        from ble_hid import MAIN_LOOP as ML
        ml = GLib.MainLoop()
        import builtins
        builtins.__dict__['__glib_loop__'] = ml
        ml.run()
    glib_thread = Thread(target=run_glib, daemon=True)
    glib_thread.start()

    # Graceful shutdown
    stop_event = asyncio.Event()
    def handle_sig(*args):
        stop_event.set()
    loop.add_signal_handler(signal.SIGINT, handle_sig)
    loop.add_signal_handler(signal.SIGTERM, handle_sig)

    await stop_event.wait()
    logger.info('Shutting down...')
    for t in tasks:
        t.cancel()

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
