"""Tests für mbus.transport — Frame-Empfang und Protokoll-Logik."""

import socket
from unittest.mock import patch, MagicMock, call

import meterbus
import pytest

from mbus.transport import _recv_frame, _recv_exact, _send, mbus_request, mbus_request_multi


# ======================== Hilfs-Funktionen ========================

def _mock_sock(data: bytes):
    """Erstelle Mock-Socket der gegebene Bytes sequenziell liefert."""
    sock = MagicMock()
    remaining = bytearray(data)

    def recv(n):
        chunk = bytes(remaining[:n])
        del remaining[:n]
        return chunk

    sock.recv = recv
    return sock


def _mock_sock_responses(*responses):
    """Mock-Socket der auf jeden recv()-Aufruf die nächste Response liefert.

    Jede Response ist ein bytes-Objekt das in einem recv() geliefert wird.
    Für _recv_frame muss jede Response das komplette Frame sein.
    """
    sock = MagicMock()
    all_data = bytearray()
    for r in responses:
        all_data.extend(r)
    remaining = bytearray(all_data)

    def recv(n):
        chunk = bytes(remaining[:n])
        del remaining[:n]
        return chunk

    sock.recv = recv
    return sock


# ======================== _recv_frame ========================

class TestRecvFrame:

    def test_ack_frame(self):
        sock = _mock_sock(b"\xe5")
        result = _recv_frame(sock)
        assert result == [0xE5]

    def test_short_frame(self):
        data = bytes([0x10, 0x5B, 0x01, 0x5C, 0x16])
        sock = _mock_sock(data)
        result = _recv_frame(sock)
        assert result == list(data)

    def test_long_frame(self):
        payload = bytes([0x08, 0x01, 0x72])
        length = len(payload)
        frame = bytes([0x68, length, length, 0x68]) + payload + bytes([0x00, 0x16])
        sock = _mock_sock(frame)
        result = _recv_frame(sock)
        assert result == list(frame)

    def test_empty_recv_raises(self):
        sock = MagicMock()
        sock.recv = MagicMock(return_value=b"")
        with pytest.raises(ConnectionError):
            _recv_frame(sock)

    def test_unknown_start_byte(self):
        sock = _mock_sock(b"\x99")
        with pytest.raises(meterbus.MBusFrameDecodeError):
            _recv_frame(sock)


# ======================== _recv_exact ========================

class TestRecvExact:

    def test_single_chunk(self):
        sock = MagicMock()
        sock.recv = MagicMock(return_value=b"\x01\x02\x03")
        result = _recv_exact(sock, 3)
        assert result == b"\x01\x02\x03"

    def test_fragmented_recv(self):
        sock = MagicMock()
        sock.recv = MagicMock(side_effect=[b"\x01", b"\x02", b"\x03"])
        result = _recv_exact(sock, 3)
        assert result == b"\x01\x02\x03"

    def test_closed_socket_raises(self):
        sock = MagicMock()
        sock.recv = MagicMock(return_value=b"")
        with pytest.raises(ConnectionError):
            _recv_exact(sock, 5)


# ======================== _send ========================

class TestSend:

    def test_sends_bytearray(self):
        sock = MagicMock()
        frame = MagicMock()
        frame.__iter__ = MagicMock(return_value=iter([0x10, 0x40, 0x01, 0x41, 0x16]))
        _send(sock, frame)
        sock.sendall.assert_called_once()
        sent = sock.sendall.call_args[0][0]
        assert isinstance(sent, bytearray)


# ======================== mbus_request ========================

class TestMbusRequest:

    @patch("mbus.transport.socket.socket")
    @patch("mbus.transport.meterbus.load")
    def test_successful_request(self, mock_load, mock_socket_cls):
        """Erfolgreicher Single-Request: SND_NKE → ACK → REQ_UD2 → RSP_UD."""
        sock = MagicMock()
        mock_socket_cls.return_value = sock

        # Erste recv_frame → ACK (0xE5)
        # Zweite recv_frame → Long Frame
        long_frame_data = bytes([0x68, 0x03, 0x03, 0x68, 0x08, 0x01, 0x72, 0x00, 0x16])
        sock.recv = MagicMock(side_effect=[
            b"\xe5",                     # ACK
            long_frame_data[0:1],        # 0x68
            long_frame_data[1:4],        # L, L, 0x68
            long_frame_data[4:],         # Payload + CRC + Stop
        ])

        mock_ack = MagicMock(spec=meterbus.TelegramACK)
        mock_rsp = MagicMock(spec=meterbus.TelegramLong)
        mock_load.side_effect = [mock_ack, mock_rsp]

        result = mbus_request("localhost", 8099, 4)

        assert result is mock_rsp
        # Socket wurde geöffnet, verbunden und geschlossen
        sock.connect.assert_called_once_with(("localhost", 8099))
        sock.settimeout.assert_called_once_with(4.0)
        sock.close.assert_called_once()
        # Zwei sendall-Aufrufe: SND_NKE + REQ_UD2
        assert sock.sendall.call_count == 2

    @patch("mbus.transport.time.sleep")
    @patch("mbus.transport.socket.socket")
    def test_retry_on_timeout(self, mock_socket_cls, mock_sleep):
        """Bei Timeout wird 1x wiederholt, dann Exception."""
        sock = MagicMock()
        mock_socket_cls.return_value = sock
        sock.connect.side_effect = socket.timeout("timeout")

        with pytest.raises(socket.timeout):
            mbus_request("localhost", 8099, 4)

        # 2 Versuche (1 + 1 Retry)
        assert sock.connect.call_count == 2
        mock_sleep.assert_called_once_with(0.5)
        # Socket wird bei jedem Versuch geschlossen
        assert sock.close.call_count == 2

    @patch("mbus.transport.time.sleep")
    @patch("mbus.transport.socket.socket")
    @patch("mbus.transport.meterbus.load")
    def test_no_ack_raises(self, mock_load, mock_socket_cls, mock_sleep):
        """Wenn kein ACK kommt sondern ein anderes Frame → Fehler."""
        sock = MagicMock()
        mock_socket_cls.return_value = sock
        # Genug Daten für 2 Versuche (1 + 1 Retry)
        sock.recv = MagicMock(side_effect=[
            b"\xe5", b"\xe5",
        ])
        # load gibt kein TelegramACK zurück
        mock_load.return_value = MagicMock(spec=meterbus.TelegramLong)

        with pytest.raises(meterbus.MBusFrameDecodeError, match="Kein ACK"):
            mbus_request("localhost", 8099, 4)

    @patch("mbus.transport.socket.socket")
    @patch("mbus.transport.meterbus.load")
    def test_socket_always_closed(self, mock_load, mock_socket_cls):
        """Socket wird auch bei Fehler geschlossen."""
        sock = MagicMock()
        mock_socket_cls.return_value = sock
        sock.recv = MagicMock(side_effect=ConnectionError("closed"))

        with pytest.raises(ConnectionError):
            mbus_request("localhost", 8099, 4)

        assert sock.close.call_count == 2  # 2 Versuche, jeder mit close


# ======================== mbus_request_multi ========================

class TestMbusRequestMulti:

    @patch("mbus.transport.socket.socket")
    @patch("mbus.transport.meterbus.load")
    def test_single_frame_no_more_records(self, mock_load, mock_socket_cls):
        """Multi-Request mit nur einem Frame (more_records_follow=False)."""
        sock = MagicMock()
        mock_socket_cls.return_value = sock

        long_frame_data = bytes([0x68, 0x03, 0x03, 0x68, 0x08, 0x01, 0x72, 0x00, 0x16])
        sock.recv = MagicMock(side_effect=[
            b"\xe5",                     # ACK
            long_frame_data[0:1],
            long_frame_data[1:4],
            long_frame_data[4:],
        ])

        mock_ack = MagicMock(spec=meterbus.TelegramACK)
        mock_frame = MagicMock(spec=meterbus.TelegramLong)
        mock_frame.more_records_follow = False
        mock_load.side_effect = [mock_ack, mock_frame]

        result = mbus_request_multi("localhost", 8099, 4)

        assert result is mock_frame
        # SND_NKE + REQ_UD2 (nur 1x, kein Multi-Loop)
        assert sock.sendall.call_count == 2

    @patch("mbus.transport.socket.socket")
    @patch("mbus.transport.meterbus.load")
    def test_multi_frame_follows(self, mock_load, mock_socket_cls):
        """Multi-Request: 2 Frames, beim zweiten more_records_follow=False."""
        sock = MagicMock()
        mock_socket_cls.return_value = sock

        long_data = bytes([0x68, 0x03, 0x03, 0x68, 0x08, 0x01, 0x72, 0x00, 0x16])
        sock.recv = MagicMock(side_effect=[
            b"\xe5",              # ACK
            long_data[0:1],       # Frame 1 start
            long_data[1:4],
            long_data[4:],
            long_data[0:1],       # Frame 2 start
            long_data[1:4],
            long_data[4:],
        ])

        mock_ack = MagicMock(spec=meterbus.TelegramACK)
        # Ohne spec=, damit dunder-Methoden zuweisbar sind
        frame1 = MagicMock()
        frame1.more_records_follow = True
        merged = MagicMock()
        merged.more_records_follow = False
        # += ruft __iadd__ auf; Fallback wäre __add__
        frame1.__iadd__ = MagicMock(return_value=merged)
        frame2 = MagicMock()

        mock_load.side_effect = [mock_ack, frame1, frame2]

        result = mbus_request_multi("localhost", 8099, 4)

        frame1.__iadd__.assert_called_once_with(frame2)
        # SND_NKE + REQ_UD2 + REQ_UD2 (FCB toggle)
        assert sock.sendall.call_count == 3

    @patch("mbus.transport.time.sleep")
    @patch("mbus.transport.socket.socket")
    def test_retry_on_timeout(self, mock_socket_cls, mock_sleep):
        """Bei Timeout wird 1x wiederholt."""
        sock = MagicMock()
        mock_socket_cls.return_value = sock
        sock.connect.side_effect = socket.timeout("timeout")

        with pytest.raises(socket.timeout):
            mbus_request_multi("localhost", 8099, 4)

        assert sock.connect.call_count == 2
        mock_sleep.assert_called_once_with(0.5)

    @patch("mbus.transport.socket.socket")
    @patch("mbus.transport.meterbus.load")
    def test_max_frames_limit(self, mock_load, mock_socket_cls):
        """max_frames begrenzt die Anzahl empfangener Frames."""
        sock = MagicMock()
        mock_socket_cls.return_value = sock

        long_data = bytes([0x68, 0x03, 0x03, 0x68, 0x08, 0x01, 0x72, 0x00, 0x16])
        # Genug Daten für viele Frames
        sock.recv = MagicMock(side_effect=[
            b"\xe5",
        ] + [long_data[0:1], long_data[1:4], long_data[4:]] * 5)

        mock_ack = MagicMock(spec=meterbus.TelegramACK)
        frame = MagicMock(spec=meterbus.TelegramLong)
        frame.more_records_follow = True  # Immer mehr Daten
        frame.__add__ = MagicMock(return_value=frame)
        next_frame = MagicMock(spec=meterbus.TelegramLong)

        mock_load.side_effect = [mock_ack, frame, next_frame]

        result = mbus_request_multi("localhost", 8099, 4, max_frames=2)

        # Nur 2 Frames empfangen (max_frames=2)
        assert sock.sendall.call_count == 3  # SND_NKE + 2x REQ_UD2
