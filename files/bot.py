import logging
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ConversationHandler, ContextTypes, filters,
)
from glpi_client import GLPIClient
from config import Config

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# ── Estados conversación ──────────────────────────────────
(
    TICKET_TITULO, TICKET_DESCRIPCION, TICKET_URGENCIA,
    TICKET_TIPO, TICKET_GRUPO, TICKET_CONFIRMAR,
    ACTUALIZAR_ID, ACTUALIZAR_ACCION, ACTUALIZAR_COMENTARIO,
    CERRAR_ID, CERRAR_MOTIVO,
) = range(11)

# ── Grupos ────────────────────────────────────────────────
GRUPOS = {
    "SMX - Clase A":  1,
    "ASIX - Clase B": 2,
    "DAM - Clase C":  3,
}

# Grupo por defecto por usuario de Telegram
USER_DEFAULT_GROUP: dict[int, int] = {}


def get_glpi(context):
    if "glpi" not in context.bot_data:
        context.bot_data["glpi"] = GLPIClient(
            Config.GLPI_URL, Config.GLPI_APP_TOKEN, Config.GLPI_USER_TOKEN,
        )
    return context.bot_data["glpi"]


# ── /start y /ayuda ───────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 Bienvenido al sistema de soporte\n\n"
        "       \n\n"
        "📝 /nuevo — Crear un ticket\n"
        "📋 /mis_tickets — Ver tickets abiertos\n"
        "🔍 /ticket <?> — Ver detalle\n"
        "🔧 /actualizar <?> — Actualizar\n"
        "🔒 /cerrar <?> — Cerrar un ticket\n"
        "📊 /stats — Estadisticas\n"
        "📋 /informe — Informe semanal\n"
        "👥 /migrupo — Tu grupo por defecto\n"
        "🟢 /estado — Conexion con GLPI\n"
        "❓ /ayuda — Ver esta ayuda\n"      
        " \n\n"
        "Cambia el simbolo '❓' por tu numero de ticket."

    )
    await update.message.reply_text(text)

async def ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)

async def estado(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Comprobando conexion con GLPI...")
    glpi = get_glpi(context)
    try:
        if glpi.test_connection():
            await update.message.reply_text("Conexion con GLPI: OK")
        else:
            await update.message.reply_text("No se pudo conectar con GLPI.")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


# ── /migrupo ──────────────────────────────────────────────

async def mi_grupo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    grupo_actual = USER_DEFAULT_GROUP.get(uid)
    nombre_actual = next((n for n, i in GRUPOS.items() if i == grupo_actual), "Sin grupo asignado")
    keyboard = [
        [InlineKeyboardButton(nombre, callback_data=f"setgrupo_{gid}")]
        for nombre, gid in GRUPOS.items()
    ]
    keyboard.append([InlineKeyboardButton("Sin grupo por defecto", callback_data="setgrupo_0")])
    await update.message.reply_text(
        f"Tu grupo actual: {nombre_actual}\n\nSelecciona tu grupo por defecto:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def handle_set_grupo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    gid = int(query.data.split("_")[1])
    if gid == 0:
        USER_DEFAULT_GROUP.pop(uid, None)
        await query.edit_message_text("Grupo por defecto eliminado.")
    else:
        USER_DEFAULT_GROUP[uid] = gid
        nombre = next((n for n, i in GRUPOS.items() if i == gid), str(gid))
        await query.edit_message_text(f"Grupo por defecto: {nombre}")


# ── /stats ────────────────────────────────────────────────

def barra(valor, total, ancho=10):
    if total == 0:
        return "----------"
    llenos = round((valor / total) * ancho)
    return "█" * llenos + "░" * (ancho - llenos)

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Calculando estadisticas...")
    glpi = get_glpi(context)
    try:
        resp = glpi._request("GET", "/Ticket", params={
            "range": "0-499", "sort": "id", "order": "DESC", "is_deleted": 0
        })
        todos = resp.json()
        if isinstance(todos, dict):
            todos = []

        total = len(todos)
        if total == 0:
            await update.message.reply_text("No hay tickets en el sistema todavia.")
            return

        # Por estado
        estados = {"1":0,"2":0,"3":0,"4":0,"5":0,"6":0}
        for t in todos:
            s = str(t.get("status","1"))
            if s in estados: estados[s] += 1

        # Por urgencia
        urgencias = {"1":0,"2":0,"3":0,"4":0,"5":0}
        for t in todos:
            u = str(t.get("urgency","2"))
            if u in urgencias: urgencias[u] += 1

        # Por tipo
        incidencias = sum(1 for t in todos if str(t.get("type","1")) == "1")
        solicitudes = sum(1 for t in todos if str(t.get("type","1")) == "2")

        # Por grupo
        tickets_grupo = {1:0, 2:0, 3:0, 0:0}
        for t in todos:
            try:
                gr = glpi.get_ticket_groups(t["id"])
                gid = gr[0].get("groups_id", 0) if gr else 0
                if gid in tickets_grupo:
                    tickets_grupo[gid] += 1
                else:
                    tickets_grupo[0] += 1
            except Exception:
                tickets_grupo[0] += 1

        # Tiempo medio resolución
        tiempos = []
        for t in todos:
            if str(t.get("status","")) in ("5","6"):
                try:
                    ap = datetime.strptime(t["date"][:19],     "%Y-%m-%d %H:%M:%S")
                    re = datetime.strptime(t["date_mod"][:19], "%Y-%m-%d %H:%M:%S")
                    diff = (re - ap).total_seconds() / 3600
                    if 0 < diff < 720:
                        tiempos.append(diff)
                except Exception:
                    pass
        tiempo_medio = round(sum(tiempos)/len(tiempos), 1) if tiempos else None

        # Esta semana
        hace7 = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
        esta_semana = sum(1 for t in todos if t.get("date","") >= hace7)

        abiertos  = estados["1"]+estados["2"]+estados["3"]+estados["4"]
        resueltos = estados["5"]
        cerrados  = estados["6"]
        tasa      = round((resueltos+cerrados)/total*100) if total > 0 else 0

        msg = (
            "ESTADISTICAS DEL SISTEMA\n"
            "=========================\n\n"
            "RESUMEN\n"
            f"  Total tickets:    {total}\n"
            f"  Ultima semana:    {esta_semana}\n"
            f"  Tiempo medio:     {f'{tiempo_medio}h' if tiempo_medio else 'N/A'}\n"
            f"  Tasa resolucion:  {tasa}%\n\n"
            "POR ESTADO\n"
            f"  Nuevos     {barra(estados['1'],total)} {estados['1']}\n"
            f"  En proceso {barra(estados['2']+estados['3'],total)} {estados['2']+estados['3']}\n"
            f"  Pendiente  {barra(estados['4'],total)} {estados['4']}\n"
            f"  Resuelto   {barra(resueltos,total)} {resueltos}\n"
            f"  Cerrado    {barra(cerrados,total)} {cerrados}\n\n"
            "POR URGENCIA\n"
            f"  Baja     {barra(urgencias['1'],total)} {urgencias['1']}\n"
            f"  Media    {barra(urgencias['2'],total)} {urgencias['2']}\n"
            f"  Alta     {barra(urgencias['3'],total)} {urgencias['3']}\n"
            f"  Muy alta {barra(urgencias['4'],total)} {urgencias['4']}\n"
            f"  Critica  {barra(urgencias['5'],total)} {urgencias['5']}\n\n"
            "POR TIPO\n"
            f"  Incidencias: {incidencias}   Solicitudes: {solicitudes}\n\n"
            "POR GRUPO\n"
            f"  SMX  Clase A:  {tickets_grupo.get(1,0)} tickets\n"
            f"  ASIX Clase B:  {tickets_grupo.get(2,0)} tickets\n"
            f"  DAM  Clase C:  {tickets_grupo.get(3,0)} tickets\n"
            f"  Sin grupo:     {tickets_grupo.get(0,0)} tickets\n\n"
            f"Abiertos: {abiertos}  |  Cerrados/Resueltos: {resueltos+cerrados}"
        )
        await update.message.reply_text(msg)

    except Exception as e:
        await update.message.reply_text(f"Error al obtener estadisticas: {e}")
        logger.error(f"Error en /stats: {e}")


# ── /informe semanal ──────────────────────────────────────

async def informe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Generando informe semanal...")
    glpi = get_glpi(context)
    try:
        hace7  = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
        hoy    = datetime.now().strftime("%d/%m/%Y")
        hace7d = (datetime.now() - timedelta(days=7)).strftime("%d/%m/%Y")

        resp = glpi._request("GET", "/Ticket", params={
            "range": "0-499", "sort": "date", "order": "DESC", "is_deleted": 0
        })
        todos = resp.json()
        if isinstance(todos, dict):
            todos = []

        semana   = [t for t in todos if t.get("date","") >= hace7]
        abiertos = [t for t in semana if str(t.get("status","")) in ("1","2","3","4")]
        resueltos= [t for t in semana if str(t.get("status","")) in ("5","6")]

        # Urgencias criticas esta semana
        criticos = [t for t in semana if str(t.get("urgency","")) in ("4","5")]

        # Tickets sin resolver de semanas anteriores
        pendientes_viejos = [t for t in todos
                             if t.get("date","") < hace7
                             and str(t.get("status","")) in ("1","2","3","4")]

        msg = (
            f"INFORME SEMANAL\n"
            f"Periodo: {hace7d} - {hoy}\n"
            f"================================\n\n"
            f"ACTIVIDAD DE LA SEMANA\n"
            f"  Tickets creados:   {len(semana)}\n"
            f"  Abiertos:          {len(abiertos)}\n"
            f"  Resueltos/cerrados:{len(resueltos)}\n"
            f"  Urgentes (alta+):  {len(criticos)}\n\n"
            f"TICKETS URGENTES ESTA SEMANA\n"
        )

        if criticos:
            for t in criticos[:5]:
                urg = {"4":"Muy alta","5":"Critica"}.get(str(t.get("urgency","")), "")
                msg += f"  #{t['id']} [{urg}] {t.get('name','')[:35]}\n"
            if len(criticos) > 5:
                msg += f"  ...y {len(criticos)-5} mas\n"
        else:
            msg += "  Ninguno\n"

        msg += f"\nTICKETS PENDIENTES DE SEMANAS ANTERIORES\n"
        if pendientes_viejos:
            for t in pendientes_viejos[:5]:
                msg += f"  #{t['id']} {t.get('name','')[:35]}\n"
            if len(pendientes_viejos) > 5:
                msg += f"  ...y {len(pendientes_viejos)-5} mas\n"
        else:
            msg += "  Ninguno pendiente\n"

        tasa = round(len(resueltos)/len(semana)*100) if semana else 0
        msg += (
            f"\nRESUMEN\n"
            f"  Tasa resolucion semanal: {tasa}%\n"
            f"  Total acumulado sistema: {len(todos)} tickets\n"
        )

        await update.message.reply_text(msg)

    except Exception as e:
        await update.message.reply_text(f"Error generando informe: {e}")
        logger.error(f"Error en /informe: {e}")


# ── CREAR TICKET ──────────────────────────────────────────

async def nuevo_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Crear ticket\n\nEscribe el titulo del ticket:")
    return TICKET_TITULO

async def recibir_titulo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["titulo"] = update.message.text.strip()
    await update.message.reply_text("Escribe la descripcion del problema:")
    return TICKET_DESCRIPCION

async def recibir_descripcion(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["descripcion"] = update.message.text.strip()
    keyboard = [
        [InlineKeyboardButton("Baja",     callback_data="urg_1"),
         InlineKeyboardButton("Media",    callback_data="urg_2")],
        [InlineKeyboardButton("Alta",     callback_data="urg_3"),
         InlineKeyboardButton("Muy alta", callback_data="urg_4")],
        [InlineKeyboardButton("Critica",  callback_data="urg_5")],
    ]
    await update.message.reply_text("Selecciona la urgencia:", reply_markup=InlineKeyboardMarkup(keyboard))
    return TICKET_URGENCIA

async def recibir_urgencia(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    nivel = int(query.data.split("_")[1])
    labels = {1:"Baja",2:"Media",3:"Alta",4:"Muy alta",5:"Critica"}
    context.user_data["urgencia"] = nivel
    context.user_data["urgencia_label"] = labels[nivel]
    keyboard = [
        [InlineKeyboardButton("Incidencia", callback_data="tipo_1"),
         InlineKeyboardButton("Solicitud",  callback_data="tipo_2")],
    ]
    await query.edit_message_text(
        f"Urgencia: {labels[nivel]}\n\nSelecciona el tipo:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return TICKET_TIPO

async def recibir_tipo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    tipo = int(query.data.split("_")[1])
    labels = {1:"Incidencia",2:"Solicitud"}
    context.user_data["tipo"] = tipo
    context.user_data["tipo_label"] = labels[tipo]
    uid = query.from_user.id
    default_gid = USER_DEFAULT_GROUP.get(uid)
    keyboard = []
    for nombre, gid in GRUPOS.items():
        label = f"{nombre} (por defecto)" if gid == default_gid else nombre
        keyboard.append([InlineKeyboardButton(label, callback_data=f"grp_{gid}")])
    keyboard.append([InlineKeyboardButton("Sin grupo", callback_data="grp_0")])
    await query.edit_message_text(
        f"Tipo: {labels[tipo]}\n\nSelecciona el grupo:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return TICKET_GRUPO

async def recibir_grupo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    gid = int(query.data.split("_")[1])
    nombre = next((n for n, i in GRUPOS.items() if i == gid), "Sin grupo")
    context.user_data["grupo_id"]    = gid if gid != 0 else None
    context.user_data["grupo_label"] = nombre if gid != 0 else "Sin grupo"
    d = context.user_data
    resumen = (
        f"Resumen del ticket:\n\n"
        f"Titulo:      {d['titulo']}\n"
        f"Descripcion: {d['descripcion']}\n"
        f"Urgencia:    {d['urgencia_label']}\n"
        f"Tipo:        {d['tipo_label']}\n"
        f"Grupo:       {d['grupo_label']}\n\n"
        f"Confirmas la creacion?"
    )
    keyboard = [
        [InlineKeyboardButton("Confirmar", callback_data="confirm_yes"),
         InlineKeyboardButton("Cancelar",  callback_data="confirm_no")],
    ]
    await query.edit_message_text(resumen, reply_markup=InlineKeyboardMarkup(keyboard))
    return TICKET_CONFIRMAR

async def confirmar_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "confirm_no":
        await query.edit_message_text("Ticket cancelado.")
        context.user_data.clear()
        return ConversationHandler.END
    glpi = get_glpi(context)
    d = context.user_data
    try:
        ticket_id = glpi.create_ticket(
            title=d["titulo"], description=d["descripcion"],
            urgency=d["urgencia"], ticket_type=d["tipo"],
            group_id=d.get("grupo_id"),
        )
        await query.edit_message_text(
            f"Ticket #{ticket_id} creado correctamente.\n"
            f"Grupo: {d['grupo_label']}\n\n"
            f"Usa /ticket {ticket_id} para ver su estado."
        )
    except Exception as e:
        logger.error(f"Error creando ticket: {e}")
        await query.edit_message_text(f"Error al crear el ticket: {e}")
    context.user_data.clear()
    return ConversationHandler.END


# ── VER TICKETS ───────────────────────────────────────────

async def mis_tickets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Buscando tickets...")
    glpi = get_glpi(context)
    try:
        tickets = glpi.get_my_tickets()
        if not tickets:
            await update.message.reply_text("No hay tickets abiertos.")
            return
        icons = {"1":"NUEVO","2":"EN PROCESO","3":"PLANIF.","4":"PENDIENTE","5":"RESUELTO","6":"CERRADO"}
        lines = ["Tickets abiertos:\n"]
        for t in tickets[:15]:
            icon = icons.get(str(t.get("status","")), "?")
            lines.append(f"[{icon}] #{t['id']} - {t['name']}")
        lines.append("\nUsa /ticket ID para ver el detalle.")
        await update.message.reply_text("\n".join(lines))
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")

async def ver_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Uso: /ticket 123")
        return
    ticket_id = context.args[0]
    glpi = get_glpi(context)
    try:
        t = glpi.get_ticket(ticket_id)
        estado_map   = {"1":"Nuevo","2":"En proceso","3":"Planificado",
                        "4":"Pendiente","5":"Resuelto","6":"Cerrado"}
        urgencia_map = {"1":"Baja","2":"Media","3":"Alta","4":"Muy alta","5":"Critica"}
        grupo_txt = "Sin grupo"
        try:
            gr = glpi.get_ticket_groups(ticket_id)
            if gr:
                nombres = [next((n for n,i in GRUPOS.items() if i==g.get("groups_id")), f"ID {g.get('groups_id')}") for g in gr]
                grupo_txt = ", ".join(nombres)
        except Exception:
            pass
        msg = (
            f"Ticket #{t['id']}\n\n"
            f"Titulo:   {t.get('name','N/A')}\n"
            f"Estado:   {estado_map.get(str(t.get('status','')), str(t.get('status','')))}\n"
            f"Urgencia: {urgencia_map.get(str(t.get('urgency','')), str(t.get('urgency','')))}\n"
            f"Grupo:    {grupo_txt}\n"
            f"Abierto:  {t.get('date','N/A')}\n"
        )
        keyboard = [
            [InlineKeyboardButton("Comentar", callback_data=f"comment_{ticket_id}"),
             InlineKeyboardButton("Cerrar",   callback_data=f"close_{ticket_id}")],
        ]
        await update.message.reply_text(msg, reply_markup=InlineKeyboardMarkup(keyboard))
    except Exception as e:
        await update.message.reply_text(f"Error al obtener ticket #{ticket_id}: {e}")


# ── ACTUALIZAR TICKET ─────────────────────────────────────

async def actualizar_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    if context.args:
        context.user_data["ticket_id"] = context.args[0]
        return await mostrar_opciones_actualizar(update, context)
    await update.message.reply_text("Escribe el ID del ticket a actualizar:")
    return ACTUALIZAR_ID

async def recibir_id_actualizar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["ticket_id"] = update.message.text.strip()
    return await mostrar_opciones_actualizar(update, context)

async def mostrar_opciones_actualizar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ticket_id = context.user_data.get("ticket_id")
    keyboard = [
        [InlineKeyboardButton("Añadir comentario",   callback_data="act_comentario")],
        [InlineKeyboardButton("Marcar en espera",    callback_data="act_pendiente")],
        [InlineKeyboardButton("Marcar como resuelto",callback_data="act_resuelto")],
        [InlineKeyboardButton("Cancelar",            callback_data="act_cancel")],
    ]
    msg = f"Ticket #{ticket_id} - Que quieres hacer?"
    if update.callback_query:
        await update.callback_query.edit_message_text(msg, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.message.reply_text(msg, reply_markup=InlineKeyboardMarkup(keyboard))
    return ACTUALIZAR_ACCION

async def recibir_accion_actualizar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "act_cancel":
        await query.edit_message_text("Cancelado.")
        return ConversationHandler.END
    ticket_id = context.user_data.get("ticket_id")
    glpi = get_glpi(context)
    if query.data == "act_comentario":
        await query.edit_message_text(f"Escribe el comentario para el ticket #{ticket_id}:")
        return ACTUALIZAR_COMENTARIO
    try:
        if query.data == "act_pendiente":
            glpi.update_ticket_status(ticket_id, status=4)
            await query.edit_message_text(f"Ticket #{ticket_id} marcado como Pendiente.")
        elif query.data == "act_resuelto":
            glpi.update_ticket_status(ticket_id, status=5)
            await query.edit_message_text(f"Ticket #{ticket_id} marcado como Resuelto.")
    except Exception as e:
        await query.edit_message_text(f"Error: {e}")
    return ConversationHandler.END

async def recibir_comentario(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ticket_id = context.user_data.get("ticket_id")
    glpi = get_glpi(context)
    try:
        glpi.add_followup(ticket_id, update.message.text.strip())
        await update.message.reply_text(f"Comentario añadido al ticket #{ticket_id}.")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")
    context.user_data.clear()
    return ConversationHandler.END


# ── CERRAR TICKET ─────────────────────────────────────────

async def cerrar_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    if context.args:
        context.user_data["ticket_id"] = context.args[0]
        await update.message.reply_text(f"Escribe el motivo de cierre del ticket #{context.args[0]}:")
        return CERRAR_MOTIVO
    await update.message.reply_text("Escribe el ID del ticket a cerrar:")
    return CERRAR_ID

async def recibir_id_cerrar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["ticket_id"] = update.message.text.strip()
    await update.message.reply_text("Escribe el motivo de cierre:")
    return CERRAR_MOTIVO

async def recibir_motivo_cierre(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ticket_id = context.user_data.get("ticket_id")
    glpi = get_glpi(context)
    try:
        glpi.add_followup(ticket_id, f"Cierre: {update.message.text.strip()}")
        glpi.update_ticket_status(ticket_id, status=6)
        await update.message.reply_text(f"Ticket #{ticket_id} cerrado.")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")
    context.user_data.clear()
    return ConversationHandler.END


# ── CALLBACKS INLINE ──────────────────────────────────────

async def handle_inline_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    if data.startswith("comment_"):
        ticket_id = data.split("_")[1]
        context.user_data["ticket_id"] = ticket_id
        context.user_data["awaiting_comment"] = True
        await query.edit_message_text(f"Escribe el comentario para el ticket #{ticket_id}:")
    elif data.startswith("close_"):
        ticket_id = data.split("_")[1]
        context.user_data["ticket_id"] = ticket_id
        context.user_data["awaiting_close"] = True
        await query.edit_message_text(f"Escribe el motivo de cierre del ticket #{ticket_id}:")

async def handle_free_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("awaiting_comment"):
        ticket_id = context.user_data.get("ticket_id")
        glpi = get_glpi(context)
        try:
            glpi.add_followup(ticket_id, update.message.text.strip())
            await update.message.reply_text(f"Comentario añadido al ticket #{ticket_id}.")
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")
        context.user_data.clear()
    elif context.user_data.get("awaiting_close"):
        ticket_id = context.user_data.get("ticket_id")
        glpi = get_glpi(context)
        try:
            glpi.add_followup(ticket_id, f"Cierre: {update.message.text.strip()}")
            glpi.update_ticket_status(ticket_id, status=6)
            await update.message.reply_text(f"Ticket #{ticket_id} cerrado.")
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")
        context.user_data.clear()
    else:
        await update.message.reply_text("Usa /ayuda para ver los comandos disponibles.")

async def cancelar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Operacion cancelada.")
    return ConversationHandler.END


# ── MAIN ──────────────────────────────────────────────────

def main():
    Config.validate()
    app = Application.builder().token(Config.TELEGRAM_TOKEN).build()

    crear_conv = ConversationHandler(
        entry_points=[CommandHandler("nuevo", nuevo_ticket)],
        states={
            TICKET_TITULO:      [MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_titulo)],
            TICKET_DESCRIPCION: [MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_descripcion)],
            TICKET_URGENCIA:    [CallbackQueryHandler(recibir_urgencia,  pattern="^urg_")],
            TICKET_TIPO:        [CallbackQueryHandler(recibir_tipo,      pattern="^tipo_")],
            TICKET_GRUPO:       [CallbackQueryHandler(recibir_grupo,     pattern="^grp_")],
            TICKET_CONFIRMAR:   [CallbackQueryHandler(confirmar_ticket,  pattern="^confirm_")],
        },
        fallbacks=[CommandHandler("cancelar", cancelar)],
    )
    actualizar_conv = ConversationHandler(
        entry_points=[CommandHandler("actualizar", actualizar_ticket)],
        states={
            ACTUALIZAR_ID:         [MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_id_actualizar)],
            ACTUALIZAR_ACCION:     [CallbackQueryHandler(recibir_accion_actualizar, pattern="^act_")],
            ACTUALIZAR_COMENTARIO: [MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_comentario)],
        },
        fallbacks=[CommandHandler("cancelar", cancelar)],
    )
    cerrar_conv = ConversationHandler(
        entry_points=[CommandHandler("cerrar", cerrar_ticket)],
        states={
            CERRAR_ID:     [MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_id_cerrar)],
            CERRAR_MOTIVO: [MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_motivo_cierre)],
        },
        fallbacks=[CommandHandler("cancelar", cancelar)],
    )

    app.add_handler(CommandHandler("start",       start))
    app.add_handler(CommandHandler("ayuda",       ayuda))
    app.add_handler(CommandHandler("estado",      estado))
    app.add_handler(CommandHandler("mis_tickets", mis_tickets))
    app.add_handler(CommandHandler("ticket",      ver_ticket))
    app.add_handler(CommandHandler("stats",       stats))
    app.add_handler(CommandHandler("informe",     informe))
    app.add_handler(CommandHandler("migrupo",     mi_grupo))
    app.add_handler(crear_conv)
    app.add_handler(actualizar_conv)
    app.add_handler(cerrar_conv)
    app.add_handler(CallbackQueryHandler(handle_set_grupo,    pattern="^setgrupo_"))
    app.add_handler(CallbackQueryHandler(handle_inline_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_free_text))

    logger.info("Bot iniciado con /stats e /informe.")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()