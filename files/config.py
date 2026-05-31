"""
Configuración del bot — carga variables desde .env o entorno del sistema.
"""

import os
from dotenv import load_dotenv

load_dotenv()

import os

class Config:
    TELEGRAM_TOKEN: str = "8719812273:AAFvON85wm5Fjr0PusYNzvArG4Vp4oC8McY"

    GLPI_URL: str = "http://localhost"
    GLPI_APP_TOKEN: str = "jemJNXdFLiWMFXO0g1TRgVS7JmlsIuet0eccBedb"
    GLPI_USER_TOKEN: str = "VR3Y8n78fIUeMgOo5J7bpkyI2vWTUdjX1mL7BydJ"

    NOTIFICATION_CHAT_IDS: list = []
    POLL_INTERVAL: int = 60
    AUTHORIZED_USERS: list = []

    @classmethod
    def validate(cls):
        errors = []
        if not cls.TELEGRAM_TOKEN:
            errors.append("TELEGRAM_TOKEN")
        if not cls.GLPI_URL:
            errors.append("GLPI_URL")
        if not cls.GLPI_APP_TOKEN:
            errors.append("GLPI_APP_TOKEN")
        if not cls.GLPI_USER_TOKEN:
            errors.append("GLPI_USER_TOKEN")
        if errors:
            raise ValueError(
                f"Faltan variables de configuración obligatorias: {', '.join(errors)}\n"
                f"Revisa tu archivo .env"
            )


    # Intervalo de sondeo para notificaciones (segundos)
    POLL_INTERVAL: int = int(os.getenv("POLL_INTERVAL", "60"))

    # ── Seguridad ────────────────────────────────────────────────────────
    # IDs de Telegram autorizados. Vacío = todos pueden usar el bot.
    # Ej: "111111111,222222222"
    _auth_raw: str = os.getenv("AUTHORIZED_USERS", "")
    AUTHORIZED_USERS: list = (
        [int(x.strip()) for x in _auth_raw.split(",") if x.strip()]
        if _auth_raw else []
    )

    @classmethod
    def validate(cls):
        """Valida que las variables críticas estén configuradas."""
        errors = []
        if not cls.TELEGRAM_TOKEN:
            errors.append("TELEGRAM_TOKEN")
        if not cls.GLPI_URL:
            errors.append("GLPI_URL")
        if not cls.GLPI_APP_TOKEN:
            errors.append("GLPI_APP_TOKEN")
        if not cls.GLPI_USER_TOKEN:
            errors.append("GLPI_USER_TOKEN")

        if errors:
            raise ValueError(
                f"Faltan variables de configuración obligatorias: {', '.join(errors)}\n"
                f"Revisa tu archivo .env"
            )