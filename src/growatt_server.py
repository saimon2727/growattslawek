import socket
import threading
import logging
import time
from typing import Optional, Callable

from growatt_protocol import GrowattProtocolParser, GrowattMessage, InverterData
from data_forwarder import DataForwarder
from config import GrowattConfig

logger = logging.getLogger(__name__)


class GrowattClientHandler:
    """Handle individual inverter TCP connection."""

    def __init__(
        self,
        conn: socket.socket,
        addr: tuple,
        parser: GrowattProtocolParser,
        forwarder: Optional[DataForwarder],
        on_data_callback: Callable[[InverterData], None]
    ):
        self.conn = conn
        self.addr = addr
        self.parser = parser
        self.forwarder = forwarder
        self.on_data_callback = on_data_callback
        self._running = True

    def handle(self):
        """Handle inverter connection."""
        logger.info(f"🔌 New inverter connection from {self.addr}")
        
        try:
            while self._running:
                try:
                    # Receive data from inverter
                    data = self._receive_data()
                    if not data:
                        logger.info(f"Inverter {self.addr} disconnected")
                        break

                    logger.debug(
                        f"Received {len(data)} bytes from {self.addr}: "
                        f"{data[:20].hex()}"
                    )

                    # Forward to original Growatt server
                    if self.forwarder:
                        self.forwarder.forward(data)

                    # Parse message
                    msg = self.parser.parse_message(data)
                    if not msg:
                        logger.warning("Failed to parse message")
                        continue

                    logger.debug(
                        f"Message type: {msg.msg_type:#06x}, "
                        f"Serial: {msg.serial_number}, "
                        f"Inverter: {msg.inverter_serial}"
                    )

                    # Build and send ACK to inverter
                    ack = self.parser.build_ack(msg)
                    
                    # If forwarding enabled, get response from Growatt server
                    if self.forwarder and self.forwarder._connected:
                        server_response = self.forwarder.receive_response()
                        if server_response:
                            ack = server_response

                    if ack:
                        try:
                            self.conn.sendall(ack)
                            logger.debug(f"Sent ACK to inverter ({len(ack)} bytes)")
                        except Exception as e:
                            logger.error(f"Failed to send ACK: {e}")
                            break

                    # Parse inverter data
                    inverter_data = self.parser.parse_inverter_data(msg)
                    if inverter_data and self.on_data_callback:
                        self.on_data_callback(inverter_data)

                except socket.timeout:
                    continue
                except ConnectionResetError:
                    logger.info(f"Inverter {self.addr} reset connection")
                    break
                except Exception as e:
                    logger.error(f"Error handling data from {self.addr}: {e}", exc_info=True)
                    break

        finally:
            try:
                self.conn.close()
            except Exception:
                pass
            logger.info(f"Connection from {self.addr} closed")

    def _receive_data(self) -> Optional[bytes]:
        """Receive complete packet from inverter."""
        try:
            self.conn.settimeout(300)  # 5 minute timeout
            
            # Read header first (6 bytes minimum)
            header = b''
            while len(header) < 6:
                chunk = self.conn.recv(6 - len(header))
                if not chunk:
                    return None
                header += chunk

            if len(header) < 4:
                return None

            # Get packet length from header bytes 2-3
            import struct
            pkt_len = struct.unpack('>H', header[2:4])[0]
            
            # Read remaining data
            remaining = pkt_len - 2  # Already have 2 bytes of type in header
            
            body = b''
            while len(body) < remaining:
                chunk = self.conn.recv(min(4096, remaining - len(body)))
                if not chunk:
                    return None
                body += chunk

            return header + body

        except socket.timeout:
            return None
        except Exception as e:
            logger.error(f"Error receiving data: {e}")
            return None

    def stop(self):
        self._running = False


class GrowattServer:
    """TCP server for Growatt inverter connections."""

    def __init__(
        self,
        config: GrowattConfig,
        on_data_callback: Callable[[InverterData], None]
    ):
        self.config = config
        self.on_data_callback = on_data_callback
        self.parser = GrowattProtocolParser()
        self._server_socket: Optional[socket.socket] = None
        self._running = False
        self._client_threads = []
        self._forwarder: Optional[DataForwarder] = None

        if config.forward_enabled:
            self._forwarder = DataForwarder(
                config.forward_host,
                config.forward_port
            )

    def start(self):
        """Start the Growatt TCP server."""
        # Connect forwarder
        if self._forwarder:
            logger.info(
                f"Connecting forwarder to "
                f"{self.config.forward_host}:{self.config.forward_port}"
            )
            self._forwarder.connect()

        # Create TCP server
        self._server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_socket.bind(('0.0.0.0', self.config.port))
        self._server_socket.listen(10)
        self._running = True

        logger.info(f"🌐 Growatt server listening on port {self.config.port}")

        try:
            while self._running:
                try:
                    self._server_socket.settimeout(1.0)
                    conn, addr = self._server_socket.accept()
                    
                    handler = GrowattClientHandler(
                        conn=conn,
                        addr=addr,
                        parser=self.parser,
                        forwarder=self._forwarder,
                        on_data_callback=self.on_data_callback
                    )

                    thread = threading.Thread(
                        target=handler.handle,
                        daemon=True,
                        name=f"inverter-{addr[0]}"
                    )
                    thread.start()
                    self._client_threads.append(thread)

                    # Clean up finished threads
                    self._client_threads = [
                        t for t in self._client_threads if t.is_alive()
                    ]

                except socket.timeout:
                    continue
                except Exception as e:
                    if self._running:
                        logger.error(f"Server error: {e}", exc_info=True)
                        time.sleep(1)

        finally:
            self.stop()

    def stop(self):
        """Stop the server."""
        self._running = False
        if self._server_socket:
            try:
                self._server_socket.close()
            except Exception:
                pass
        if self._forwarder:
            self._forwarder.close()
        logger.info("Growatt server stopped")