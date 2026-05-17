import struct
import logging
from dataclasses import dataclass, field
from typing import Optional, Dict, Any
import pyaes

logger = logging.getLogger(__name__)

# Growatt protocol message types
MSG_ANNOUNCE = 0x03
MSG_DATA = 0x04
MSG_PING = 0x16
MSG_CONFIG = 0x18
MSG_DATA_NEW = 0x50
MSG_DATA_BUFFERED = 0x51
MSG_SMART_METER = 0x1b

GROWATT_KEY = b'Growatt'


def decrypt_data(data: bytes) -> bytes:
    """Decrypt Growatt data using XOR with 'Growatt' key."""
    key = GROWATT_KEY
    result = bytearray(data)
    for i in range(len(result)):
        result[i] ^= key[i % len(key)]
    return bytes(result)


@dataclass
class GrowattMessage:
    msg_type: int = 0
    serial_number: str = ""
    inverter_serial: str = ""
    raw_data: bytes = b""
    payload: bytes = b""


@dataclass 
class InverterData:
    """Parsed inverter data structure."""
    serial_number: str = ""
    inverter_serial: str = ""
    
    # Power data
    status: int = 0
    ppv: float = 0.0          # Total PV power (W)
    ppv1: float = 0.0         # PV1 power (W)
    ppv2: float = 0.0         # PV2 power (W)
    
    vpv1: float = 0.0         # PV1 voltage (V)
    ipv1: float = 0.0         # PV1 current (A)
    vpv2: float = 0.0         # PV2 voltage (V)
    ipv2: float = 0.0         # PV2 current (A)
    
    # AC output
    pac: float = 0.0          # AC output power (W)
    vac1: float = 0.0         # AC voltage L1 (V)
    iac1: float = 0.0         # AC current L1 (A)
    fac1: float = 0.0         # AC frequency (Hz)
    
    # Energy
    energy_today: float = 0.0  # kWh today
    energy_total: float = 0.0  # kWh total
    
    # Temperature & other
    temperature: float = 0.0   # Inverter temperature (°C)
    
    # Grid / Feed-in
    e_to_grid_today: float = 0.0
    e_to_grid_total: float = 0.0
    e_from_grid_today: float = 0.0
    e_from_grid_total: float = 0.0
    
    # Battery (for hybrid inverters)
    battery_soc: float = 0.0
    battery_voltage: float = 0.0
    battery_charge_power: float = 0.0
    battery_discharge_power: float = 0.0
    
    # Load
    load_power: float = 0.0
    
    raw_fields: Dict[str, Any] = field(default_factory=dict)


class GrowattProtocolParser:
    """Parse Growatt inverter protocol messages."""

    def parse_message(self, data: bytes) -> Optional[GrowattMessage]:
        """Parse raw TCP data into GrowattMessage."""
        try:
            if len(data) < 8:
                return None

            # Growatt protocol header:
            # Bytes 0-1: 0x00 0x01 (protocol version)
            # Bytes 2-3: Packet length
            # Bytes 4-5: Message type (e.g., 0x0004 for data)
            # Bytes 6+:  Payload

            protocol = struct.unpack('>H', data[0:2])[0]
            pkt_len = struct.unpack('>H', data[2:4])[0]
            msg_type = struct.unpack('>H', data[4:6])[0]
            
            logger.debug(f"Protocol: {protocol:#06x}, Length: {pkt_len}, Type: {msg_type:#06x}")

            payload = data[8:]

            if len(payload) > 0:
                try:
                    payload = decrypt_data(payload)
                except Exception as e:
                    logger.debug(f"Decryption failed, using raw payload: {e}")

            msg = GrowattMessage(
                msg_type=msg_type,
                raw_data=data,
                payload=payload
            )

            # Extract serial numbers from payload
            if len(payload) >= 20:
                try:
                    msg.serial_number = payload[0:10].decode('ascii', errors='replace').strip('\x00')
                    msg.inverter_serial = payload[10:20].decode('ascii', errors='replace').strip('\x00')
                except Exception:
                    pass

            return msg

        except Exception as e:
            logger.error(f"Error parsing Growatt message: {e}")
            return None

    def parse_inverter_data(self, msg: GrowattMessage) -> Optional[InverterData]:
        """Parse inverter data from message payload."""
        if msg.msg_type not in [MSG_DATA, MSG_DATA_NEW, MSG_DATA_BUFFERED]:
            return None

        try:
            data = InverterData(
                serial_number=msg.serial_number,
                inverter_serial=msg.inverter_serial,
            )

            payload = msg.payload

            if len(payload) < 100:
                logger.warning(f"Payload too short: {len(payload)} bytes")
                return data

            # Parse based on Growatt SPF/SPH/MIN protocol
            # Offsets based on reverse-engineered Growatt protocol
            offset = 20  # After serial numbers

            if len(payload) > offset + 2:
                data.status = self._read_word(payload, offset)

            # PV data
            data.ppv = self._read_dword(payload, 0x28) / 10.0  # Total PV power
            data.vpv1 = self._read_word(payload, 0x29) / 10.0
            data.ipv1 = self._read_word(payload, 0x2b) / 10.0
            data.ppv1 = self._read_dword(payload, 0x2d) / 10.0
            data.vpv2 = self._read_word(payload, 0x31) / 10.0
            data.ipv2 = self._read_word(payload, 0x33) / 10.0
            data.ppv2 = self._read_dword(payload, 0x35) / 10.0

            # AC output
            data.pac = self._read_dword(payload, 0x4e) / 10.0
            data.fac1 = self._read_word(payload, 0x51) / 100.0
            data.vac1 = self._read_word(payload, 0x52) / 10.0
            data.iac1 = self._read_word(payload, 0x54) / 10.0

            # Energy
            data.energy_today = self._read_dword(payload, 0x70) / 10.0
            data.energy_total = self._read_dword(payload, 0x72) / 10.0

            # Temperature
            data.temperature = self._read_word(payload, 0x5b) / 10.0

            # Store all raw fields
            data.raw_fields = self._parse_all_registers(payload)

            logger.info(
                f"Inverter {data.inverter_serial}: "
                f"PV={data.ppv}W, AC={data.pac}W, "
                f"Today={data.energy_today}kWh, Total={data.energy_total}kWh, "
                f"Temp={data.temperature}°C"
            )

            return data

        except Exception as e:
            logger.error(f"Error parsing inverter data: {e}", exc_info=True)
            return None

    def _parse_all_registers(self, payload: bytes) -> Dict[str, Any]:
        """Parse all available registers."""
        registers = {}
        try:
            # Parse word registers
            for i in range(0, min(len(payload) - 1, 256), 2):
                reg_num = i // 2
                value = self._read_word(payload, i)
                registers[f"reg_{reg_num:03d}"] = value
        except Exception:
            pass
        return registers

    @staticmethod
    def _read_word(data: bytes, offset: int) -> int:
        """Read 16-bit unsigned integer."""
        if offset + 2 > len(data):
            return 0
        return struct.unpack('>H', data[offset:offset+2])[0]

    @staticmethod
    def _read_dword(data: bytes, offset: int) -> int:
        """Read 32-bit unsigned integer."""
        if offset + 4 > len(data):
            return 0
        return struct.unpack('>I', data[offset:offset+4])[0]

    @staticmethod
    def _read_int(data: bytes, offset: int) -> int:
        """Read 16-bit signed integer."""
        if offset + 2 > len(data):
            return 0
        return struct.unpack('>h', data[offset:offset+2])[0]

    def build_ack(self, msg: GrowattMessage) -> bytes:
        """Build acknowledgment response for inverter."""
        try:
            # Standard Growatt ACK response
            if msg.msg_type == MSG_ANNOUNCE:
                # ACK for announce message
                response_type = MSG_ANNOUNCE
            elif msg.msg_type in [MSG_DATA, MSG_DATA_NEW]:
                response_type = msg.msg_type
            elif msg.msg_type == MSG_PING:
                response_type = MSG_PING
            else:
                response_type = msg.msg_type

            # Build response: header + serial numbers
            serial = msg.serial_number.encode('ascii').ljust(10, b'\x00')
            
            payload = serial + b'\x00' * 2
            header = struct.pack('>HHHH', 0x0001, len(payload) + 4, 0x0000, response_type)
            
            return header + payload

        except Exception as e:
            logger.error(f"Error building ACK: {e}")
            return b''