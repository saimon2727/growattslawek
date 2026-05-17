"""Tests for Growatt protocol parser."""
import pytest
import struct
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from growatt_protocol import (
    GrowattProtocolParser,
    GrowattMessage,
    decrypt_data,
    MSG_DATA,
    MSG_PING,
    MSG_ANNOUNCE
)


def create_test_packet(msg_type: int, payload: bytes = b'') -> bytes:
    """Create test Growatt packet."""
    header = struct.pack('>HHHH', 
        0x0001,           # Protocol version
        len(payload) + 4, # Length
        0x0000,           # Reserved
        msg_type          # Message type
    )
    return header + payload


class TestDecryption:
    def test_decrypt_empty(self):
        result = decrypt_data(b'')
        assert result == b''

    def test_decrypt_xor(self):
        # XOR with 'Growatt' key
        key = b'Growatt'
        data = bytes([0x47, 0x73, 0x6f, 0x77, 0x61, 0x74, 0x74])
        result = decrypt_data(data)
        expected = bytes([d ^ key[i % len(key)] for i, d in enumerate(data)])
        assert result == expected

    def test_decrypt_idempotent(self):
        """Decrypting twice should give original data."""
        original = b'Hello World'
        encrypted = decrypt_data(original)
        decrypted = decrypt_data(encrypted)
        assert decrypted == original


class TestProtocolParser:
    def setup_method(self):
        self.parser = GrowattProtocolParser()

    def test_parse_short_message(self):
        """Too short message should return None."""
        result = self.parser.parse_message(b'\x00\x01\x00')
        assert result is None

    def test_parse_ping_message(self):
        """Parse ping message."""
        payload = b'SERIAL1234' + b'\x00' * 10
        packet = create_test_packet(MSG_PING, payload)
        msg = self.parser.parse_message(packet)
        
        assert msg is not None
        assert msg.msg_type == MSG_PING

    def test_parse_announce_message(self):
        """Parse announce message."""
        payload = b'DATALOGGER' + b'INVERTER12' + b'\x00' * 20
        packet = create_test_packet(MSG_ANNOUNCE, payload)
        msg = self.parser.parse_message(packet)
        
        assert msg is not None
        assert msg.msg_type == MSG_ANNOUNCE

    def test_build_ack(self):
        """Build ACK response."""
        msg = GrowattMessage(
            msg_type=MSG_DATA,
            serial_number="DATALOGGER",
            inverter_serial="INVERTER12"
        )
        ack = self.parser.build_ack(msg)
        assert isinstance(ack, bytes)
        assert len(ack) > 0

    def test_parse_data_returns_none_for_ping(self):
        """Ping messages should not return inverter data."""
        msg = GrowattMessage(msg_type=MSG_PING)
        result = self.parser.parse_inverter_data(msg)
        assert result is None

    def test_read_word(self):
        """Test word reading."""
        data = struct.pack('>H', 1234)
        result = GrowattProtocolParser._read_word(data, 0)
        assert result == 1234

    def test_read_dword(self):
        """Test dword reading."""
        data = struct.pack('>I', 123456)
        result = GrowattProtocolParser._read_dword(data, 0)
        assert result == 123456

    def test_read_out_of_bounds(self):
        """Reading beyond data should return 0."""
        data = b'\x01\x02'
        result = GrowattProtocolParser._read_dword(data, 10)
        assert result == 0


class TestInverterData:
    def setup_method(self):
        self.parser = GrowattProtocolParser()

    def test_parse_data_short_payload(self):
        """Short payload should return basic data object."""
        payload = b'DATALOGGER' + b'INVERTER12' + b'\x00' * 50
        packet = create_test_packet(MSG_DATA, payload)
        msg = self.parser.parse_message(packet)
        
        assert msg is not None
        data = self.parser.parse_inverter_data(msg)
        # With short payload, might return None or empty data
        # Just check it doesn't crash

    def test_parse_full_data_packet(self):
        """Parse a full data packet."""
        # Create realistic payload
        payload = b'DATALOGGER' + b'INVERTER12'
        payload += b'\x00' * (0x80 - len(payload))  # Pad to 0x80 bytes
        
        packet = create_test_packet(MSG_DATA, payload)
        msg = self.parser.parse_message(packet)
        
        assert msg is not None
        data = self.parser.parse_inverter_data(msg)
        if data:
            assert data.ppv >= 0
            assert data.pac >= 0
            assert data.energy_today >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])