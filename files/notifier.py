"""
Notificador: comprueba cambios en GLPI y avisa por Telegram.
Se ejecuta en background mediante el JobQueue de python-telegram-bot.
"""

import logging
from datetime import datetime, timedelta
from telegram import Bot
from telegram.ext import ContextTypes
from glpi_client import GLPIClient
from config import Config

logger = logging.getLogger(__name__)

STATUS_LABELS = {
    1: "🆕 Nuevo",
    2: "⚙️ En proceso (asignado)",
    3: "⏳ En proceso (planificado)",
    4: "🔄 Pendiente",
    5: "✅ Resuelto",
    6: "❌ Cerrado",
}


class GLPINotifier:
    """Monitoriza GLPI y envía notificaciones a los chats configurados."""

    def __init__(self, bot: Bot, glpi: GLPIClient):
        self.bot = bot
        self.glpi = glpi
        self._last_check: datetime = datetime.now() - timedelta(minutes=1)
        self._notified_ids: set = set()  # evitar duplicados en arranque

    async def check_and_notify(self, context: ContextTypes.DEFAULT_TYPE):
        """Job periódico: busca tickets nuevos o actualizados y notifica."""
        if not Config.NOTIFICATION_CHAT_IDS:
            return

        since = self._last_check.strftime("%Y-%m-%d %H:%M:%S")
        self._last_check = datetime.now()

        try:
            tickets = self.glpi.get_recent_tickets(since)
        except Exception as e:
            logger.error(f"Error al consultar GLPI para notificaciones: {e}")
            return

        for ticket in tickets:
            ticket_id = ticket.get("id")
            if ticket_id in self._notified_ids:
                continue  # ya notificado antes

            status = ticket.get("status", 0)
            status_label = STATUS_LABELS.get(status, f"Estado {status}")
            date_mod = ticket.get("date_mod", "")
            date_open = ticket.get("date", "")
            is_new = date_open == date_mod or date_open >= since

            if is_new:
                icon = "🆕"
                accion = "Nuevo ticket creado"
            else:
                icon = "🔔"
                accion = "Ticket actualizado"

            msg = (
                f"{icon} *{accion}*\n\n"
                f"🎫 *Ticket #{ticket_id}*\n"
                f"📌 *Título:* {ticket.get('name', 'Sin título')}\n"
                f"📊 *Estado:* {status_label}\n"
                f"🕐 *Modificado:* {date_mod}\n\n"
                f"Usa /ticket {ticket_id} para ver el detalle."
            )

            for chat_id in Config.NOTIFICATION_CHAT_IDS:
                try:
                    await self.bot.send_message(
                        chat_id=chat_id,
                        text=msg,
                        parse_mode="Markdown",
                    )
                    logger.info(f"Notificación enviada al chat {chat_id}: ticket #{ticket_id}")
                except Exception as e:
                    logger.error(f"Error enviando notificación al chat {chat_id}: {e}")

            self._notified_ids.add(ticket_id)

        # Limitar el conjunto de IDs en memoria (guardar últimos 1000)
        if len(self._notified_ids) > 1000:
            self._notified_ids = set(list(self._notified_ids)[-500:])