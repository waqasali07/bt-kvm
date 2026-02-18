import dbus
import dbus.exceptions
import dbus.service
import dbus.mainloop.glib
from gi.repository import GLib
import struct
from typing import Optional, Callable, Dict, Any

# BlueZ D-Bus constants
BLUEZ_SERVICE_NAME = 'org.bluez'
GATT_MANAGER_IFACE = 'org.bluez.GattManager1'
LE_ADVERTISING_MANAGER_IFACE = 'org.bluez.LEAdvertisingManager1'
GATT_SERVICE_IFACE = 'org.bluez.GattService1'
GATT_CHRC_IFACE = 'org.bluez.GattCharacteristic1'
GATT_DESC_IFACE = 'org.bluez.GattDescriptor1'
LE_ADVERTISEMENT_IFACE = 'org.bluez.LEAdvertisement1'
PROPERTIES_IFACE = 'org.freedesktop.DBus.Properties'
DEVICE_IFACE = 'org.bluez.Device1'
ADAPTER_IFACE = 'org.bluez.Adapter1'
AGENT_MANAGER_IFACE = 'org.bluez.AgentManager1'
AGENT_IFACE = 'org.bluez.Agent1'

MAIN_LOOP: Optional[GLib.MainLoop] = None

class InvalidArgsException(dbus.exceptions.DBusException):
    _dbus_error_name = 'org.freedesktop.DBus.Error.InvalidArgs'

class NotSupportedException(dbus.exceptions.DBusException):
    _dbus_error_name = 'org.bluez.Error.NotSupported'

class AlreadyExistsException(dbus.exceptions.DBusException):
    _dbus_error_name = 'org.bluez.Error.AlreadyExists'

class Application(dbus.service.Object):
    def __init__(self, bus):
        self.path = '/'
        self.services = []
        dbus.service.Object.__init__(self, bus, self.path)

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def add_service(self, service):
        self.services.append(service)

    @dbus.service.method(dbus_interface='org.freedesktop.DBus.ObjectManager', out_signature='a{oa{sa{sv}}}')
    def GetManagedObjects(self):
        response = {}
        for service in self.services:
            response[service.get_path()] = service.get_properties()
            chrcs = service.get_characteristics()
            for chrc in chrcs:
                response[chrc.get_path()] = chrc.get_properties()
                descs = chrc.get_descriptors()
                for desc in descs:
                    response[desc.get_path()] = desc.get_properties()
        return response

class Service(dbus.service.Object):
    def __init__(self, bus, index, uuid, primary):
        self.path = f"/org/bluez/example/service{index}"
        self.bus = bus
        self.uuid = uuid
        self.primary = primary
        self.characteristics = []
        dbus.service.Object.__init__(self, bus, self.path)

    def get_properties(self):
        return {
            GATT_SERVICE_IFACE: {
                'UUID': self.uuid,
                'Primary': self.primary,
                'Characteristics': dbus.Array([chrc.get_path() for chrc in self.characteristics], signature='o')
            }
        }

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def add_characteristic(self, characteristic):
        self.characteristics.append(characteristic)

    def get_characteristics(self):
        return self.characteristics

class Characteristic(dbus.service.Object):
    def __init__(self, bus, index, uuid, flags, service):
        self.path = service.get_path() + f"/char{index}"
        self.bus = bus
        self.uuid = uuid
        self.service = service
        self.flags = flags
        self.descriptors = []
        self.notifying = False
        self.value = []
        dbus.service.Object.__init__(self, bus, self.path)

    def get_properties(self):
        return {
            GATT_CHRC_IFACE: {
                'Service': self.service.get_path(),
                'UUID': self.uuid,
                'Flags': dbus.Array(self.flags, signature='s'),
                'Descriptors': dbus.Array([d.get_path() for d in self.descriptors], signature='o'),
            }
        }

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def add_descriptor(self, descriptor):
        self.descriptors.append(descriptor)

    def get_descriptors(self):
        return self.descriptors

    @dbus.service.method(dbus_interface=GATT_CHRC_IFACE, in_signature='a{sv}', out_signature='ay')
    def ReadValue(self, options):
        return dbus.Array(self.value, signature='y')

    @dbus.service.method(dbus_interface=GATT_CHRC_IFACE, in_signature='aya{sv}')
    def WriteValue(self, value, options):
        raise NotSupportedException()

    @dbus.service.method(dbus_interface=GATT_CHRC_IFACE)
    def StartNotify(self):
        if self.notifying:
            return
        self.notifying = True

    @dbus.service.method(dbus_interface=GATT_CHRC_IFACE)
    def StopNotify(self):
        self.notifying = False

    def send_notify(self, value_bytes: bytes):
        if not self.notifying:
            return
        self.value = [dbus.Byte(b) for b in value_bytes]
        self.PropertiesChanged(GATT_CHRC_IFACE, { 'Value': dbus.Array(self.value, signature='y') }, [])

    @dbus.service.signal(dbus_interface=PROPERTIES_IFACE, signature='sa{sv}as')
    def PropertiesChanged(self, interface, changed, invalidated):
        pass

class Descriptor(dbus.service.Object):
    def __init__(self, bus, index, uuid, flags, characteristic):
        self.path = characteristic.get_path() + f"/desc{index}"
        self.bus = bus
        self.uuid = uuid
        self.flags = flags
        self.chrc = characteristic
        self.value = []
        dbus.service.Object.__init__(self, bus, self.path)

    def get_properties(self):
        return {
            GATT_DESC_IFACE: {
                'Characteristic': self.chrc.get_path(),
                'UUID': self.uuid,
                'Flags': dbus.Array(self.flags, signature='s'),
            }
        }

    def get_path(self):
        return dbus.ObjectPath(self.path)

    @dbus.service.method(dbus_interface=GATT_DESC_IFACE, in_signature='a{sv}', out_signature='ay')
    def ReadValue(self, options):
        return dbus.Array(self.value, signature='y')

    @dbus.service.method(dbus_interface=GATT_DESC_IFACE, in_signature='aya{sv}')
    def WriteValue(self, value, options):
        self.value = value

# HID Service UUIDs and chars
HID_UUID = '00001812-0000-1000-8000-00805f9b34fb'
REPORT_MAP_UUID = '00002a4b-0000-1000-8000-00805f9b34fb'
HID_INFO_UUID = '00002a4a-0000-1000-8000-00805f9b34fb'
HID_CONTROL_POINT_UUID = '00002a4c-0000-1000-8000-00805f9b34fb'
PROTOCOL_MODE_UUID = '00002a4e-0000-1000-8000-00805f9b34fb'
REPORT_UUID = '00002a4d-0000-1000-8000-00805f9b34fb'
REPORT_REF_UUID = '00002908-0000-1000-8000-00805f9b34fb'
CLIENT_CHAR_CFG_UUID = '00002902-0000-1000-8000-00805f9b34fb'

class ReportReferenceDescriptor(Descriptor):
    def __init__(self, bus, index, characteristic, report_id: int, report_type: int):
        super().__init__(bus, index, REPORT_REF_UUID, ['read'], characteristic)
        # Report Reference value: 2 bytes (Report ID, Report Type)
        self.value = [dbus.Byte(report_id), dbus.Byte(report_type)]

class ClientCharCfgDescriptor(Descriptor):
    def __init__(self, bus, index, characteristic):
        super().__init__(bus, index, CLIENT_CHAR_CFG_UUID, ['read', 'write'], characteristic)
        self.value = [dbus.Byte(0x00), dbus.Byte(0x00)]  # notifications disabled by default

class HidReportCharacteristic(Characteristic):
    def __init__(self, bus, index, service, report_id: int):
        super().__init__(bus, index, REPORT_UUID, ['read', 'notify'], service)
        self.report_id = report_id
        self.add_descriptor(ClientCharCfgDescriptor(bus, 0, self))
        # Report Type: 1 = Input
        self.add_descriptor(ReportReferenceDescriptor(bus, 1, self, report_id, 0x01))
        self.value = [dbus.Byte(0x00)]

class HidControlPointCharacteristic(Characteristic):
    def __init__(self, bus, index, service):
        super().__init__(bus, index, HID_CONTROL_POINT_UUID, ['write-without-response'], service)

    @dbus.service.method(dbus_interface=GATT_CHRC_IFACE, in_signature='aya{sv}')
    def WriteValue(self, value, options):
        # 0x00 = Suspend, 0x01 = Exit Suspend
        pass

class ProtocolModeCharacteristic(Characteristic):
    def __init__(self, bus, index, service):
        super().__init__(bus, index, PROTOCOL_MODE_UUID, ['read', 'write-without-response'], service)
        # Default to Report Protocol (0x01). Boot mode (0x00) not used here.
        self.value = [dbus.Byte(0x01)]

    @dbus.service.method(dbus_interface=GATT_CHRC_IFACE, in_signature='aya{sv}')
    def WriteValue(self, value, options):
        # Accept but remain in Report Protocol (hosts rarely change this for HOGP)
        if value and value[0] in (0x00, 0x01):
            self.value = [dbus.Byte(value[0])]

class HidInfoCharacteristic(Characteristic):
    def __init__(self, bus, index, service):
        super().__init__(bus, index, HID_INFO_UUID, ['read'], service)
        # bcdHID=0x0111, bCountryCode=0x00, Flags=0x02 (normally connectable)
        self.value = [dbus.Byte(x) for x in struct.pack('<HBB', 0x0111, 0x00, 0x02)]

class ReportMapCharacteristic(Characteristic):
    def __init__(self, bus, index, service, report_map_bytes: bytes):
        super().__init__(bus, index, REPORT_MAP_UUID, ['read'], service)
        self.value = [dbus.Byte(b) for b in report_map_bytes]

class HidService(Service):
    def __init__(self, bus, index, report_map_bytes: bytes):
        super().__init__(bus, index, HID_UUID, True)
        # Characteristics
        self.report_map = ReportMapCharacteristic(bus, 0, self, report_map_bytes)
        self.add_characteristic(self.report_map)

        self.hid_info = HidInfoCharacteristic(bus, 1, self)
        self.add_characteristic(self.hid_info)

        self.protocol_mode = ProtocolModeCharacteristic(bus, 2, self)
        self.add_characteristic(self.protocol_mode)

        self.control_point = HidControlPointCharacteristic(bus, 3, self)
        self.add_characteristic(self.control_point)

        # Input Reports: Keyboard(1), Mouse(2), Consumer(3)
        self.kb_input = HidReportCharacteristic(bus, 4, self, report_id=1)
        self.add_characteristic(self.kb_input)

        self.mouse_input = HidReportCharacteristic(bus, 5, self, report_id=2)
        self.add_characteristic(self.mouse_input)

        self.cons_input = HidReportCharacteristic(bus, 6, self, report_id=3)
        self.add_characteristic(self.cons_input)

# Advertisement
class Advertisement(dbus.service.Object):
    PATH_BASE = '/org/bluez/example/advertisement'

    def __init__(self, bus, index, ad_type):
        self.path = self.PATH_BASE + str(index)
        self.bus = bus
        self.ad_type = ad_type
        self.service_uuids = []
        self.manufacturer_data = {}
        self.solicit_uuids = []
        self.service_data = {}
        self.local_name = None
        self.include_tx_power = True
        self.appearance = 0
        self.duration = 0
        self.timeout = 0
        self.secondary_channel = None
        # Directed advertising fields (optional)
        self.direct_address = None
        self.direct_address_type = None
        dbus.service.Object.__init__(self, bus, self.path)

    def get_properties(self):
        props = {
            LE_ADVERTISEMENT_IFACE: {
                'Type': self.ad_type,
                'ServiceUUIDs': dbus.Array(self.service_uuids, signature='s'),
                'SolicitUUIDs': dbus.Array(self.solicit_uuids, signature='s'),
                'ManufacturerData': dbus.Dictionary(self.manufacturer_data, signature='qv'),
                'ServiceData': dbus.Dictionary(self.service_data, signature='sv'),
                'IncludeTxPower': dbus.Boolean(self.include_tx_power),
            }
        }
        if self.local_name:
            props[LE_ADVERTISEMENT_IFACE]['LocalName'] = dbus.String(self.local_name)
        if self.appearance:
            props[LE_ADVERTISEMENT_IFACE]['Appearance'] = dbus.UInt16(self.appearance)
        if self.duration:
            props[LE_ADVERTISEMENT_IFACE]['Duration'] = dbus.UInt16(self.duration)
        if self.timeout:
            props[LE_ADVERTISEMENT_IFACE]['Timeout'] = dbus.UInt16(self.timeout)
        if self.secondary_channel:
            props[LE_ADVERTISEMENT_IFACE]['SecondaryChannel'] = dbus.String(self.secondary_channel)
        # Directed advertising (supported in newer BlueZ)
        if self.direct_address and self.direct_address_type:
            props[LE_ADVERTISEMENT_IFACE]['DirectAddress'] = dbus.String(self.direct_address)
            props[LE_ADVERTISEMENT_IFACE]['DirectAddressType'] = dbus.String(self.direct_address_type)
        return props

    def get_path(self):
        return dbus.ObjectPath(self.path)

    @dbus.service.method(dbus_interface=LE_ADVERTISEMENT_IFACE, in_signature='', out_signature='')
    def Release(self):
        pass

class BleHidPeripheral:
    def __init__(self, device_name: str, appearance: int, report_map_bytes: bytes):
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        self.bus = dbus.SystemBus()
        self.adapter_path = self._get_adapter_path()
        self.adapter = self.bus.get_object(BLUEZ_SERVICE_NAME, self.adapter_path)
        self.gatt_manager = dbus.Interface(self.adapter, GATT_MANAGER_IFACE)
        self.ad_manager = dbus.Interface(self.adapter, LE_ADVERTISING_MANAGER_IFACE)
        self.devname = device_name
        self.appearance = appearance
        self.report_map_bytes = report_map_bytes

        self.app = Application(self.bus)
        self.hid_service = HidService(self.bus, 0, report_map_bytes)
        self.app.add_service(self.hid_service)

        self.advert = Advertisement(self.bus, 0, 'peripheral')
        self.advert.local_name = self.devname
        self.advert.appearance = self.appearance
        self.advert.service_uuids = ['1812']  # HID Service

        self.agent = SimpleAgent(self.bus)
        self.agent.register()

        self.current_peer: Optional[str] = None
        self.on_connect_cb: Optional[Callable[[str], None]] = None
        self.on_disconnect_cb: Optional[Callable[[str], None]] = None
        # Listen to Device1 property changes to learn peer address & link state
        obj = self.bus.get_object(BLUEZ_SERVICE_NAME, '/')
        self.obj_mgr = dbus.Interface(obj, 'org.freedesktop.DBus.ObjectManager')
        self.bus.add_signal_receiver(self._on_props_changed,
                                   dbus_interface=PROPERTIES_IFACE,
                                   signal_name='PropertiesChanged',
                                   path_keyword='path')

    def _get_adapter_path(self):
        obj = self.bus.get_object(BLUEZ_SERVICE_NAME, '/')
        mgr = dbus.Interface(obj, 'org.freedesktop.DBus.ObjectManager')
        objects = mgr.GetManagedObjects()
        for path, ifaces in objects.items():
            if ADAPTER_IFACE in ifaces:
                return path
        raise RuntimeError('Bluetooth adapter not found')

    def register(self):
        self.gatt_manager.RegisterApplication(self.app.get_path(), {}, reply_handler=self._ok, error_handler=self._fail)
        self.ad_manager.RegisterAdvertisement(self.advert.get_path(), {}, reply_handler=self._ok, error_handler=self._fail)

    def unregister(self):
        try:
            self.ad_manager.UnregisterAdvertisement(self.advert.get_path())
        except Exception:
            pass

    def _ok(self, *args):
        pass

    def _fail(self, error):
        print('D-Bus call failed:', error)

    def run(self):
        global MAIN_LOOP
        MAIN_LOOP = GLib.MainLoop()
        MAIN_LOOP.run()

    def stop(self):
        global MAIN_LOOP
        if MAIN_LOOP:
            MAIN_LOOP.quit()

    # --- Peer management ---
    def disconnect_peer(self, address: str):
        dev_path = f"{self.adapter_path}/dev_{address.replace(':', '_')}"
        try:
            dev = self.bus.get_object(BLUEZ_SERVICE_NAME, dev_path)
            dev_iface = dbus.Interface(dev, DEVICE_IFACE)
            dev_iface.Disconnect()
        except Exception:
            pass

    def set_on_connect(self, cb: Callable[[str], None]):
        self.on_connect_cb = cb

    def set_on_disconnect(self, cb: Callable[[str], None]):
        self.on_disconnect_cb = cb

    def _on_props_changed(self, interface: str, changed: Dict[str, Any], invalidated: list, path: str | None = None):
        # Device1 properties to watch: Connected(boolean), Address(string)
        if interface != DEVICE_IFACE:
            return
        try:
            dev = self.bus.get_object(BLUEZ_SERVICE_NAME, path)
            props_iface = dbus.Interface(dev, PROPERTIES_IFACE)
            addr = str(props_iface.Get(DEVICE_IFACE, 'Address'))
            connected = bool(props_iface.Get(DEVICE_IFACE, 'Connected'))
        except Exception:
            return
        if connected:
            self.current_peer = addr
            if self.on_connect_cb:
                self.on_connect_cb(addr)
        else:
            if self.on_disconnect_cb:
                self.on_disconnect_cb(addr)
    def set_directed_peer(self, address: Optional[str]):
        # unregister and re-register advertisement with directed address when provided
        try:
            self.ad_manager.UnregisterAdvertisement(self.advert.get_path())
        except Exception:
            pass
        # Recreate advert object to update properties cleanly
        self.advert = Advertisement(self.bus, 0, 'peripheral')
        self.advert.local_name = self.devname
        self.advert.appearance = self.appearance
        self.advert.service_uuids = ['1812']
        if address:
            # Public address type assumed; adjust if you know it's random
            self.advert.direct_address = address
            self.advert.direct_address_type = 'public'
        self.ad_manager.RegisterAdvertisement(self.advert.get_path(), {}, reply_handler=self._ok, error_handler=self._fail)

    # --- HID senders ---
    def send_keyboard(self, mods: int, keys: list[int]):
        # Keyboard report: [ReportID=1, mod, reserved, key1..key6]
        arr = bytearray([1, mods & 0xFF, 0x00])
        # pad keys to 6
        keys = (keys + [0]*6)[:6]
        arr.extend(keys)
        self.hid_service.kb_input.send_notify(bytes(arr))

    def send_mouse(self, buttons: int, dx: int, dy: int, wheel: int):
        # Mouse report: [ReportID=2, buttons(1), dx(1), dy(1), wheel(1)]
        arr = bytearray([2, buttons & 0x07, dx & 0xFF, dy & 0xFF, wheel & 0xFF])
        self.hid_service.mouse_input.send_notify(bytes(arr))

    def send_consumer(self, usage_id: int):
        # Consumer Control: 16-bit usage ID
        arr = bytearray([3, usage_id & 0xFF, (usage_id >> 8) & 0xFF])
        self.hid_service.cons_input.send_notify(bytes(arr))

# --- Pairing Agent ---
class SimpleAgent(dbus.service.Object):
    PATH = "/org/bluez/example/agent"
    def __init__(self, bus):
        super().__init__(bus, self.PATH)
        self.bus = bus
        self.mgr = dbus.Interface(bus.get_object(BLUEZ_SERVICE_NAME, '/org/bluez'), AGENT_MANAGER_IFACE)

    def register(self):
        try:
            self.mgr.RegisterAgent(self.PATH, 'NoInputNoOutput')
        except dbus.DBusException:
            pass
        try:
            self.mgr.RequestDefaultAgent(self.PATH)
        except dbus.DBusException:
            pass

    @dbus.service.method(AGENT_IFACE, in_signature='o')
    def Release(self):
        pass

    @dbus.service.method(AGENT_IFACE, in_signature='o', out_signature='s')
    def RequestPinCode(self, device):
        raise Rejected('No pincode')

    @dbus.service.method(AGENT_IFACE, in_signature='ouq', out_signature='')
    def DisplayPinCode(self, device, pincode, entered):
        pass

    @dbus.service.method(AGENT_IFACE, in_signature='o', out_signature='u')
    def RequestPasskey(self, device):
        raise Rejected('No passkey')

    @dbus.service.method(AGENT_IFACE, in_signature='ou', out_signature='')
    def DisplayPasskey(self, device, passkey):
        pass

    @dbus.service.method(AGENT_IFACE, in_signature='ou', out_signature='')
    def RequestConfirmation(self, device, passkey):
        # Just Works
        return

    @dbus.service.method(AGENT_IFACE, in_signature='o', out_signature='')
    def AuthorizeService(self, device, uuid):
        return

    @dbus.service.method(AGENT_IFACE, in_signature='', out_signature='')
    def Cancel(self):
        pass
