#  Bot de Telegram + GLPI

Bot de Telegram para gestionar tickets de soporte GLPI directamente desde el chat.

##  Funcionalidades

| Comando | Descripción |
| Comando            | Descripción                                                                          |
| ------------------ | ------------------------------------------------------------------------------------ |
| `/nuevo`           | Inicia un proceso guiado para crear un nuevo ticket de soporte.                      |
| `/mis_tickets`     | Muestra la lista de tickets abiertos asociados al usuario.                           |
| `/ticket <id>`     | Consulta la información detallada de un ticket específico mediante su identificador. |
| `/actualizar <id>` | Permite añadir comentarios o modificar el estado de un ticket existente.             |
| `/cerrar <id>`     | Cierra un ticket indicando el motivo de la resolución.                               |
| `/stats`           | Muestra estadísticas generales sobre los tickets gestionados por el sistema.         |
| `/informe`         | Genera y muestra un informe semanal con la actividad de incidencias.                 |
| `/migrupo`         | Consulta o establece el grupo de trabajo predeterminado del usuario.                 |
| `/estado`          | Comprueba el estado de la conexión entre el bot y el servidor GLPI.                  |
| `/ayuda`           | Muestra la lista de comandos disponibles y una breve explicación de cada uno.        |

 **Notificaciones automáticas**: el bot monitoriza GLPI cada N segundos y avisa de tickets nuevos o actualizados.

---

##  Instalación

### 1. Requisitos previos

- Python 3.10+
- Instancia de GLPI accesible por red (local o en internet)
- Un bot de Telegram creado con [@BotFather](https://t.me/BotFather)

### 2. Clonar y preparar el entorno

```bash
# Crear entorno virtual
python3 -m venv venv
source venv/bin/activate        # Linux/Mac
# venv\Scripts\activate         # Windows

# Instalar dependencias
pip install -r requirements.txt
```

### 3. Configurar variables

```bash
cp .env.example .env
nano .env   # (o cualquier editor)
```

Rellena los 4 valores obligatorios:

| Variable | Dónde se obtiene |
|---|---|
| `TELEGRAM_TOKEN` | [@BotFather](https://t.me/BotFather) → `/newbot` |
| `GLPI_URL` | URL de tu GLPI, ej: `https://glpi.empresa.com` |
| `GLPI_APP_TOKEN` | GLPI → Configuración → General → API → Clientes API → App Token |
| `GLPI_USER_TOKEN` | GLPI → (usuario administrador) → Mi perfil → Token API |

### 4. Habilitar la API en GLPI

1. Ve a **Configuración → General → pestaña API**
2. Activa **"Activar API REST"** 
3. Añade un cliente API con tu IP (o `*` para todas)
4. Copia el **App Token** generado

Para el **User Token**:
1. En GLPI, haz clic en tu nombre (arriba derecha) → **Mi perfil**
2. Pestaña **API** → Regenerar → copia el token

### 5. Iniciar el bot

```bash
python bot.py
```

Verás en la consola: `Bot iniciado. Esperando mensajes...`

---

##  Notificaciones automáticas

Para recibir alertas de tickets nuevos en un chat o grupo:

1. Averigua tu **Chat ID** hablando con [@userinfobot](https://t.me/userinfobot)
2. Para grupos: añade el bot al grupo y envía `/start`; el ID del grupo será negativo
3. Rellena `NOTIFICATION_CHAT_IDS` en `.env`:
   ```
   NOTIFICATION_CHAT_IDS=123456789,-1001234567890
   ```
4. Ajusta el intervalo con `POLL_INTERVAL=60` (segundos)

---

##  Restringir acceso

Si no quieres que cualquiera use el bot, añade los IDs de Telegram autorizados:

```
AUTHORIZED_USERS=123456789,987654321
```

Si se deja vacío, cualquier usuario puede interactuar con el bot.

---

##  Ejecutar como servicio (systemd)

Crea el archivo `/etc/systemd/system/glpi-bot.service`:

```ini
[Unit]
Description=Bot de Telegram GLPI
After=network.target

[Service]
Type=simple
User=tu_usuario
WorkingDirectory=/ruta/al/bot
ExecStart=/ruta/al/bot/venv/bin/python bot.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Luego:
```bash
sudo systemctl daemon-reload
sudo systemctl enable glpi-bot
sudo systemctl start glpi-bot
sudo systemctl status glpi-bot
```

---

##  Estructura del proyecto

```
glpi-telegram-bot/
├── bot.py          # Lógica principal del bot (handlers, conversaciones)
├── glpi_client.py  # Cliente de la API REST de GLPI
├── notifier.py     # Notificaciones automáticas (polling)
├── config.py       # Carga y validación de configuración
├── requirements.txt
├── .env.example    # Plantilla de configuración
└── .env            # Tu configuración (NO subir a git)
```