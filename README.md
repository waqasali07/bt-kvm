
# Bluetooth KVM (BLE HID) for Raspberry Pi Zero W

This project turns a Raspberry Pi Zero W into a **multi-host Bluetooth LE HID keyboard + mouse** that you can switch among **3 slots** using **Ctrl+Alt+1/2/3**. It captures input from your **USB keyboard/mouse** plugged into the Pi and forwards them over BLE to the selected, previously paired host.

## Features
- BLE HID over GATT (Keyboard + Mouse + Consumer Control for side buttons)
- Multi-device **slot switching** (1/2/3) with **Ctrl+Alt+1/2/3**
- Auto-bonding: first three unique peers that connect are remembered as slots
- Reconnect logic via **directed advertising** (when supported)
- Configurable input event paths
- Systemd service
- Logging to file and console

> Tested on Raspberry Pi OS (Bookworm) with BlueZ (>=5.64). Older versions should work but directed advertising may fall back to general advertising.

## Hardware
- Raspberry Pi Zero W v1.1
- Powered USB OTG hub
- USB keyboard + mouse
- Solid 5V/2A power supply

## Install

```bash
sudo apt update
sudo apt install -y bluetooth bluez bluez-tools python3-dbus python3-evdev python3-gi dbus

# (Recommended) enable experimental for bluetoothd (for HOGP stability)
# Edit /etc/systemd/system/bluetooth.target.wants/bluetooth.service and set:
# ExecStart=/usr/lib/bluetooth/bluetoothd --experimental
sudo systemctl daemon-reload
sudo systemctl restart bluetooth

# Deploy project
cd ~
mkdir -p ~/bt-kvm
# Copy the files from this repo into ~/bt-kvm (use scp or editor)

# Configure
cp config.example.json config.json
# Edit input devices if needed (see /dev/input/by-id/)

# Enable service
sudo cp systemd/bt-kvm.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now bt-kvm
```

## Usage
- On first boot, the device advertises as `Pi-BT-KVM` (appearance: HID Keyboard+Mouse).
- Pair it from **Host #1**. Once connected, press some keys/move mouse to confirm.
- Disconnect or power-off Host #1, then pair from **Host #2**, then **Host #3**.
- The daemon stores the first three unique peer addresses into slots 1..3.
- Use **Ctrl+Alt+1**, **Ctrl+Alt+2**, **Ctrl+Alt+3** to switch active slot.

> If your environment doesn't support directed advertising via D-Bus, switching will disconnect the current host and re-advertise. Usually the selected host will auto-reconnect; otherwise click its BT connection manually once. The Pi remains a bonded keyboard/mouse on each host.

## Files
- `kvm_daemon.py` — main process; input capture, slot switching, report sending
- `ble_hid.py` — BlueZ D-Bus GATT server, HID service, advertisement, agent
- `hid_descriptors.py` — HID Report Map (Keyboard + Mouse + Consumer Control)
- `input_mapper.py` — Linux input keycodes → HID usages; evdev reading loops
- `config.example.json` — sample configuration
- `systemd/bt-kvm.service` — systemd unit for autostart

## Notes
- BLE peripheral devices cannot truly *initiate* a connection; we use **directed advertising** to prompt the selected host to connect. If unsupported, we fall back to general advertising and rely on host auto-reconnect behavior.
- Some hosts may limit HID report rate. We coalesce mouse movement to reduce traffic.
- Consumer Control media keys require OS support. Side buttons on your mouse often map to Browser Navigate Back/Forward.

## Troubleshooting
- Check logs: `journalctl -u bt-kvm -f`
- Clear bonds on the Pi: remove peer dirs under `/var/lib/bluetooth/<adapter>/<peer>/` (careful!) and restart `bluetooth`.
- BlueZ version: `bluetoothd -v`
- Ensure only one host is trying to reconnect when switching if you don't have directed advertising.
