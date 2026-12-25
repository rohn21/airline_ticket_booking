import io
import os
import socket
import base64
import qrcode


def _detect_lan_ip() -> str:
    """Best-effort local LAN IP detection for phone QR scanning during local dev."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


class QRService:
    @staticmethod
    def build_boarding_pass_payload(booking) -> str:
        """
        Builds a scannable URL for the digital boarding pass verification page.
        Phone cameras (iOS/Android) natively open http(s) URLs on scan.
        Uses FRONTEND_PUBLIC_URL if configured, otherwise falls back to LAN IP:5173 in dev.
        """
        public_url = os.environ.get("FRONTEND_PUBLIC_URL", "").strip().rstrip("/")
        if not public_url:
            lan_ip = _detect_lan_ip()
            public_url = f"http://{lan_ip}:5173"
        return f"{public_url}/boarding-pass/{booking.pnr}"

    @staticmethod
    def generate_qr_bytes(data: str) -> bytes:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=4,
        )
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")

        buffer = io.BytesIO()
        img.save(buffer, "PNG")
        return buffer.getvalue()

    @staticmethod
    def generate_qr_base64(data: str) -> str:
        qr_bytes = QRService.generate_qr_bytes(data)
        return base64.b64encode(qr_bytes).decode("utf-8")
