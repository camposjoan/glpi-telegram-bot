"""
Cliente para la API REST de GLPI
"""

import requests
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class GLPIClient:

    def __init__(self, url: str, app_token: str, user_token: str):
        self.base_url = url.rstrip("/")
        self.api_url = f"{self.base_url}/apirest.php"
        self.app_token = app_token
        self.user_token = user_token
        self._session_token: Optional[str] = None

    def _get_headers(self, with_session: bool = True) -> dict:
        headers = {"Content-Type": "application/json", "App-Token": self.app_token}
        if with_session and self._session_token:
            headers["Session-Token"] = self._session_token
        return headers

    def init_session(self) -> str:
        resp = requests.get(
            f"{self.api_url}/initSession",
            headers={"Content-Type": "application/json", "App-Token": self.app_token,
                     "Authorization": f"user_token {self.user_token}"},
            timeout=10,
        )
        resp.raise_for_status()
        self._session_token = resp.json()["session_token"]
        return self._session_token

    def kill_session(self):
        if not self._session_token:
            return
        try:
            requests.get(f"{self.api_url}/killSession", headers=self._get_headers(), timeout=5)
        except Exception:
            pass
        finally:
            self._session_token = None

    def _ensure_session(self):
        if not self._session_token:
            self.init_session()

    def _request(self, method: str, endpoint: str, **kwargs) -> requests.Response:
        self._ensure_session()
        url = f"{self.api_url}/{endpoint.lstrip('/')}"
        resp = requests.request(method, url, headers=self._get_headers(), timeout=15, **kwargs)
        if resp.status_code == 401:
            self._session_token = None
            self.init_session()
            resp = requests.request(method, url, headers=self._get_headers(), timeout=15, **kwargs)
        resp.raise_for_status()
        return resp

    def test_connection(self) -> bool:
        try:
            self.init_session()
            return True
        except Exception as e:
            logger.error(f"Error de conexion GLPI: {e}")
            return False

    def create_ticket(self, title: str, description: str, urgency: int = 2,
                      ticket_type: int = 1, group_id: Optional[int] = None) -> int:
        """
        Crea un ticket en GLPI.
        Si se indica group_id, asigna el ticket al grupo correspondiente.
        """
        payload = {
            "input": {
                "name": title,
                "content": description,
                "urgency": urgency,
                "type": ticket_type,
                "status": 1,
            }
        }
        resp = self._request("POST", "/Ticket", json=payload)
        ticket_id = resp.json()["id"]
        logger.info(f"Ticket #{ticket_id} creado: {title}")

        # Asignar grupo si se ha indicado
        if group_id:
            try:
                self.assign_group_to_ticket(ticket_id, group_id)
                logger.info(f"Ticket #{ticket_id} asignado al grupo {group_id}")
            except Exception as e:
                logger.warning(f"No se pudo asignar grupo al ticket #{ticket_id}: {e}")

        return ticket_id

    def assign_group_to_ticket(self, ticket_id: int, group_id: int):
        """Asigna un grupo solicitante a un ticket."""
        payload = {
            "input": {
                "tickets_id": int(ticket_id),
                "groups_id": group_id,
                "type": 1,  # 1 = Requester group
            }
        }
        self._request("POST", "/Group_Ticket", json=payload)

    def get_ticket_groups(self, ticket_id) -> list:
        """Obtiene los grupos asignados a un ticket."""
        try:
            resp = self._request("GET", f"/Ticket/{ticket_id}/Group_Ticket")
            result = resp.json()
            return result if isinstance(result, list) else []
        except Exception:
            return []

    def get_ticket(self, ticket_id) -> dict:
        resp = self._request("GET", f"/Ticket/{ticket_id}")
        return resp.json()

    def get_my_tickets(self, status_filter: Optional[list] = None) -> list:
        params = {"range": "0-49", "sort": "date_mod", "order": "DESC", "is_deleted": 0}
        resp = self._request("GET", "/Ticket", params=params)
        tickets = resp.json()
        if isinstance(tickets, dict):
            return []
        if status_filter:
            tickets = [t for t in tickets if t.get("status") in status_filter]
        else:
            tickets = [t for t in tickets if t.get("status") not in [5, 6]]
        return tickets

    def get_recent_tickets(self, since_timestamp: str) -> list:
        params = {"range": "0-99", "sort": "date_mod", "order": "DESC", "is_deleted": 0}
        resp = self._request("GET", "/Ticket", params=params)
        tickets = resp.json()
        if isinstance(tickets, dict):
            return []
        return [t for t in tickets if t.get("date_mod", "") >= since_timestamp]

    def update_ticket_status(self, ticket_id, status: int):
        payload = {"input": {"status": status}}
        self._request("PUT", f"/Ticket/{ticket_id}", json=payload)

    def add_followup(self, ticket_id, content: str, is_private: bool = False):
        payload = {
            "input": {
                "items_id": int(ticket_id),
                "itemtype": "Ticket",
                "content": content,
                "is_private": 1 if is_private else 0,
            }
        }
        self._request("POST", "/ITILFollowup", json=payload)