"""M-Bus TCP-Kommunikation über Socket + pyMeterBus."""

import logging
import socket
import time

import meterbus

log = logging.getLogger(__name__)

TIMEOUT = 4.0
RETRIES = 1


def _recv_frame(sock):
    """Empfange ein komplettes M-Bus Frame vom Socket.

    Erkennt Frame-Typ anhand des ersten Bytes und liest die
    korrekte Anzahl Bytes.
    """
    # Erstes Byte lesen um Frame-Typ zu bestimmen
    first = sock.recv(1)
    if not first:
        raise ConnectionError("Socket geschlossen")

    b = first[0]

    if b == 0xE5:
        # ACK Frame (1 Byte)
        return list(first)

    if b == 0x10:
        # Short Frame: 5 Bytes total (0x10, C, A, CRC, 0x16)
        rest = _recv_exact(sock, 4)
        return list(first + rest)

    if b == 0x68:
        # Long Frame: 0x68, L, L, 0x68, <L Bytes>, CRC, 0x16
        header_rest = _recv_exact(sock, 3)  # L, L, 0x68
        length = header_rest[0]
        payload_crc_stop = _recv_exact(sock, length + 2)  # Payload + CRC + 0x16
        return list(first + header_rest + payload_crc_stop)

    raise meterbus.MBusFrameDecodeError(f"Unbekanntes Start-Byte: 0x{b:02x}")


def _recv_exact(sock, n):
    """Lese exakt n Bytes vom Socket."""
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("Socket geschlossen während Empfang")
        data += chunk
    return data


def _send(sock, frame):
    """Sende ein M-Bus Frame über den Socket."""
    sock.sendall(bytearray(frame))


def mbus_request(host, port, address):
    """Einzelner M-Bus Request (ersetzt mbus-tcp-request-data).

    Sendet SND_NKE, wartet auf ACK, sendet REQ_UD2, empfängt RSP_UD.
    Gibt ein TelegramLong zurück.
    """
    for attempt in range(1 + RETRIES):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(TIMEOUT)
        try:
            sock.connect((host, port))

            # SND_NKE senden
            ping = meterbus.TelegramShort()
            ping.header.cField.parts = [
                meterbus.CONTROL_MASK_SND_NKE | meterbus.CONTROL_MASK_DIR_M2S
            ]
            ping.header.aField.parts = [address]
            _send(sock, ping)

            # ACK empfangen
            ack_data = _recv_frame(sock)
            ack = meterbus.load(ack_data)
            if not isinstance(ack, meterbus.TelegramACK):
                raise meterbus.MBusFrameDecodeError("Kein ACK auf SND_NKE")

            # REQ_UD2 senden
            req = meterbus.TelegramShort()
            req.header.cField.parts = [
                meterbus.CONTROL_MASK_REQ_UD2 | meterbus.CONTROL_MASK_DIR_M2S
            ]
            req.header.aField.parts = [address]
            _send(sock, req)

            # RSP_UD empfangen
            rsp_data = _recv_frame(sock)
            frame = meterbus.load(rsp_data)
            return frame

        except (socket.timeout, ConnectionError, meterbus.MBusFrameDecodeError) as e:
            if attempt < RETRIES:
                log.warning("Retry %s:%d addr=%d: %s", host, port, address, e)
                time.sleep(0.5)
            else:
                raise
        finally:
            sock.close()


def mbus_request_multi(host, port, address, max_frames=16):
    """Multi-Telegramm M-Bus Request (ersetzt mbus-tcp-request-data-multi-reply).

    Sendet SND_NKE, wartet auf ACK, dann wiederholt REQ_UD2 mit FCB-Toggle
    bis keine weiteren Daten kommen. Gibt ein zusammengeführtes TelegramLong zurück.
    """
    for attempt in range(1 + RETRIES):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(TIMEOUT)
        try:
            sock.connect((host, port))

            # SND_NKE senden
            ping = meterbus.TelegramShort()
            ping.header.cField.parts = [
                meterbus.CONTROL_MASK_SND_NKE | meterbus.CONTROL_MASK_DIR_M2S
            ]
            ping.header.aField.parts = [address]
            _send(sock, ping)

            # ACK empfangen
            ack_data = _recv_frame(sock)
            ack = meterbus.load(ack_data)
            if not isinstance(ack, meterbus.TelegramACK):
                raise meterbus.MBusFrameDecodeError("Kein ACK auf SND_NKE")

            # Erster REQ_UD2 mit FCV + FCB
            req = meterbus.TelegramShort()
            req.header.cField.parts = [
                meterbus.CONTROL_MASK_REQ_UD2
                | meterbus.CONTROL_MASK_DIR_M2S
                | meterbus.CONTROL_MASK_FCV
                | meterbus.CONTROL_MASK_FCB
            ]
            req.header.aField.parts = [address]
            _send(sock, req)

            rsp_data = _recv_frame(sock)
            frame = meterbus.load(rsp_data)

            # Multi-Telegramm Loop
            frames_received = 1
            while frame.more_records_follow and frames_received < max_frames:
                req.header.cField.parts[0] ^= meterbus.CONTROL_MASK_FCB
                _send(sock, req)

                rsp_data = _recv_frame(sock)
                next_frame = meterbus.load(rsp_data)
                frame += next_frame
                frames_received += 1

            log.debug("Multi-Request %s:%d addr=%d: %d Frames empfangen",
                      host, port, address, frames_received)
            return frame

        except (socket.timeout, ConnectionError, meterbus.MBusFrameDecodeError) as e:
            if attempt < RETRIES:
                log.warning("Retry multi %s:%d addr=%d: %s", host, port, address, e)
                time.sleep(0.5)
            else:
                raise
        finally:
            sock.close()
