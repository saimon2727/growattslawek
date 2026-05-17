import socket
import threading
import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)


class DataForwarder:
    """Forward raw Growatt data to remote server (e.g., server.growatt.com)."""

    def __init__(self, forward_host: str, forward_port: int):
        self.forward_host = forward_host
        self.forward_port = forward_port
        self._socket: Optional[socket.socket] = None
        self._lock = threading.Lock()
        self._connected = False
        self._buffer = []
        self._max_buffer = 100

    def connect(self) -> bool:
        """Connect to remote Growatt server."""
        try:
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._socket.settimeout(10)
            self._socket.connect((self.forward_host, self.forward_port))
            self._socket.settimeout(None)
            self._connected = True
            logger.info(f"✅ Connected to Growatt server {self.forward_host}:{self.forward_port}")

            # Flush buffered data
            self._flush_buffer()
            return True

        except Exception as e:
            logger.error(f"Cannot connect to {self.forward_host}:{self.forward_port}: {e}")
            self._connected = False
            return False

    def _flush_buffer(self):
        """Send buffered data after reconnection."""
        if not self._buffer:
            return
        logger.info(f"Flushing {len(self._buffer)} buffered packets")
        for data in self._buffer:
            self._send_raw(data)
        self._buffer.clear()

    def forward(self, data: bytes) -> bool:
        """Forward data to remote server."""
        with self._lock:
            if not self._connected:
                # Buffer data
                if len(self._buffer) < self._max_buffer:
                    self._buffer.append(data)
                    logger.debug(f"Buffered packet ({len(self._buffer)} in buffer)")
                
                # Try to reconnect
                threading.Thread(
                    target=self._reconnect,
                    daemon=True
                ).start()
                return False

            return self._send_raw(data)

    def _send_raw(self, data: bytes) -> bool:
        """Send raw bytes to remote server."""
        try:
            self._socket.sendall(data)
            logger.debug(f"Forwarded {len(data)} bytes to Growatt server")
            return True
        except Exception as e:
            logger.error(f"Forward failed: {e}")
            self._connected = False
            return False

    def _reconnect(self):
        """Reconnect to remote server."""
        time.sleep(5)
        logger.info("Attempting to reconnect to Growatt server...")
        self.connect()

    def receive_response(self) -> Optional[bytes]:
        """Receive response from remote server."""
        try:
            if self._connected and self._socket:
                self._socket.settimeout(5)
                data = self._socket.recv(4096)
                self._socket.settimeout(None)
                return data if data else None
        except socket.timeout:
            return None
        except Exception as e:
            logger.error(f"Error receiving from Growatt server: {e}")
            self._connected = False
            return None

    def close(self):
        """Close connection."""
        if self._socket:
            try:
                self._socket.close()
            except Exception:
                pass
        self._connected = False
        logger.info("Forwarder connection closed")