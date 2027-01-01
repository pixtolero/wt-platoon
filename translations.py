# SPDX-License-Identifier: MIT
"""Interface translations for WT-Platoon.

English texts are the keys. ``tr()`` returns the text in the current language
and falls back to English, so a missing translation is never fatal.
Messages with ``{name}`` fields are formatted with keyword arguments; wording
avoids plural-dependent nouns (they use "days: 5" style forms) because
Russian and others change the noun with the number.
"""
import os

LANGUAGES = {
    "en": "English",
    "fr": "Français",
    "es": "Español",
    "it": "Italiano",
    "de": "Deutsch",
    "ru": "Русский",
}

MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"],
    "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
           "août", "septembre", "octobre", "novembre", "décembre"],
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
           "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
    "it": ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
           "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"],
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
           "August", "September", "Oktober", "November", "Dezember"],
    "ru": ["января", "февраля", "марта", "апреля", "мая", "июня", "июля",
           "августа", "сентября", "октября", "ноября", "декабря"],
}
MONTHS_ABBR = {
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep",
           "Oct", "Nov", "Dec"],
    "fr": ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
           "sept.", "oct.", "nov.", "déc."],
    "es": ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep",
           "oct", "nov", "dic"],
    "it": ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set",
           "ott", "nov", "dic"],
    "de": ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep",
           "Okt", "Nov", "Dez"],
    "ru": ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен",
           "окт", "ноя", "дек"],
}

_current = "en"


def detect_language(environ=None) -> str:
    """Language of the desktop session, or "en" when it is not supported."""
    environ = os.environ if environ is None else environ
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        for entry in environ.get(var, "").split(":"):
            code = entry.split(".")[0].split("_")[0].split("@")[0].lower()
            if code in LANGUAGES:
                return code  # first supported language in order of preference
    return "en"


def set_language(code: str | None) -> str:
    """Select the language ("auto" or None = desktop language)."""
    global _current
    if code in (None, "", "auto") or code not in LANGUAGES:
        code = detect_language()
    _current = code
    return code


def current_language() -> str:
    return _current


def month_names(abbr: bool = False) -> list[str]:
    table = MONTHS_ABBR if abbr else MONTHS
    return table.get(_current, table["en"])


def N_(msgid: str) -> str:
    """Marks a text for translation without translating it yet."""
    return msgid


def tr(msgid: str, **fields) -> str:
    text = CATALOG.get(_current, {}).get(msgid, msgid)
    return text.format(**fields) if fields else text


CATALOG: dict[str, dict[str, str]] = {}

CATALOG["fr"] = {
    "Export": "Exporter",
    "Members (CSV)": "Membres (CSV)",
    "Inactive members (CSV)": "Membres inactifs (CSV)",
    "Season report (JSON)": "Bilan de saison (JSON)",
    "Season calendar (.ics)": "Calendrier de saison (.ics)",
    "History backup (JSON)": "Sauvegarde de l'historique (JSON)",
    "Loading…": "Chargement…",
    "War Thunder forum and GitHub file unavailable.": "Forum War Thunder et fichier GitHub indisponibles.",
    "Season dates are out of date. New dates are announced on Discord.": "Les dates de saison sont périmées. Les nouvelles dates sont annoncées sur Discord.",
    "War Thunder forum unavailable: season dates come from GitHub.": "Forum War Thunder indisponible : les dates de saison viennent de GitHub.",
    "From GitHub · updated {date}": "Source GitHub · mis à jour le {date}",
    "Welcome to WT-Platoon": "Bienvenue dans WT-Platoon",
    "Enter your squadron tag below — it's the short identifier shown in brackets in War Thunder (e.g. PIXTO).\nData is fetched from the public page on warthunder.com.":
        "Saisissez ci-dessous le tag de votre escadron — c'est l'identifiant court affiché entre crochets dans War Thunder (ex. PIXTO).\nLes données sont récupérées sur la page publique de warthunder.com.",
    "Squadron tag": "Tag de l'escadron",
    "Save and fetch squadron": "Enregistrer et charger l'escadron",
    "General": "Général",
    "Squadron": "Escadron",
    "Low personal rating threshold": "Seuil de rating personnel bas",
    "Members at or below this personal clan rating are flagged.": "Les membres dont le rating personnel est inférieur ou égal à ce seuil sont signalés.",
    "Inactivity alert (days)": "Alerte d'inactivité (jours)",
    "Members at zero activity for this many recorded days are counted in the list header.": "Les membres à zéro activité depuis ce nombre de jours enregistrés sont comptés dans l'en-tête de la liste.",
    "Discord (optional)": "Discord (facultatif)",
    "Webhook URL": "URL du webhook",
    "Language": "Langue",
    "Automatic": "Automatique",
    "Restart the app to apply the language.": "Relancez l'application pour appliquer la langue.",
    "Open settings": "Ouvrir les réglages",
    "Refresh": "Actualiser",
    "Preferences…": "Préférences…",
    "Send stats to Discord": "Envoyer les stats sur Discord",
    "Filter members…": "Filtrer les membres…",
    "Sort by": "Trier par",
    "Reverse order": "Inverser l'ordre",
    "Rating": "Rating",
    "Activity": "Activité",
    "Name": "Nom",
    "Rank": "Rang",
    "Date joined": "Date d'arrivée",
    "Members": "Membres",
    "Overview": "Aperçu",
    "SRE": "SRE",
    "History": "Historique",
    "Commander": "Commandant",
    "Deputy": "Adjoint",
    "Officer": "Officier",
    "Sergeant": "Sergent",
    "Private": "Soldat",
    "Filter by {rank}": "Filtrer : {rank}",
    "Clear rank filter": "Retirer le filtre de rang",
    "Fetching squadron '{tag}'…": "Chargement de l'escadron « {tag} »…",
    "Incomplete list: not saved to history.": "Liste incomplète : non enregistrée dans l'historique.",
    "Could not save history.": "Impossible d'enregistrer l'historique.",
    "Loaded {count} members.": "{count} membres chargés.",
    "SRE — season schedule unavailable": "SRE — calendrier de saison indisponible",
    "Could not load the season schedule": "Impossible de charger le calendrier de la saison",
    "Add a Discord webhook URL in Preferences first.": "Ajoutez d'abord une URL de webhook Discord dans les préférences.",
    "Nothing to send yet.": "Rien à envoyer pour l'instant.",
    "Stats sent to Discord.": "Stats envoyées sur Discord.",
    "Nothing to export yet.": "Rien à exporter pour l'instant.",
    "CSV exported: {path}": "CSV exporté : {path}",
    "{count} shown": "{count} affichés",
    "rank: {rank}": "rang : {rank}",
    "{count} at or below rating {rating}": "{count} à {rating} de rating ou moins",
    "{count} with no activity": "{count} sans activité",
    "{count} for {days}+ days": "{count} depuis {days}+ j",
    "joined {date}": "arrivé le {date}",
    "SRE rating {rating}": "rating SRE {rating}",
    "⚠ No activity": "⚠ Aucune activité",
    "recorded since {date} ({days} days)": "relevé depuis le {date} ({days} jours)",
    "Activity: {value} / {max}": "Activité : {value} / {max}",
    "At or below rating threshold": "Rating au seuil ou en dessous",
    "Updated {date}": "Mis à jour le {date}",
    "From forum.warthunder.com · updated {date}": "Depuis forum.warthunder.com · mis à jour le {date}",
    "With activity": "Avec activité",
    "Avg activity (active members)": "Activité moy. (membres actifs)",
    "Avg SRE rating": "Rating SRE moyen",
    "distribution of activity: none, then steps of {step} up to {max}": "répartition de l'activité : aucune, puis par paliers de {step} jusqu'à {max}",
    "No data yet": "Pas encore de données",
    "Arrivals and departures": "Arrivées et départs",
    "Average activity (members with activity)": "Activité moyenne (membres avec activité)",
    "Members with activity": "Membres avec activité",
    "Activity of one member": "Activité d'un membre",
    "Average SRE rating (current season)": "Rating SRE moyen (saison en cours)",
    "SRE ranking (clan rating)": "Classement SRE (Clan Rating)",
    "No member has taken part in the SRE yet.": "Aucun membre n'a pour le moment participé à la SRE.",
    "Participants: {count} of {total}": "Participants : {count} sur {total}",
    "Clan rating": "Clan Rating",
    "Joined: {names}": "Arrivés : {names}",
    "Left: {names}": "Partis : {names}",
    "No change recorded": "Aucun changement enregistré",
    "Needs at least two recorded days": "Il faut au moins deux jours enregistrés",
    "Could not read history: {error}": "Impossible de lire l'historique : {error}",
    "Recorded days: {count}": "Jours enregistrés : {count}",
    "Season ended": "Saison terminée",
    "Season not started yet": "La saison n'a pas commencé",
    "Season start": "Début de saison",
    "Season end": "Fin de saison",
    "Status": "Statut",
    "Current max BR": "BR max actuel",
    "Week {num} (max BR {br})": "Semaine {num} (BR max {br})",
    "End-of-season bracket (max BR {br})": "Palier de fin de saison (BR max {br})",
    "Day {day} of {total} · {left} days left · {week}": "Jour {day} sur {total} · {left} jours restants · {week}",
    "Week {num} — Max BR {br}": "Semaine {num} — BR max {br}",
    "End of season — Max BR {br}": "Fin de saison — BR max {br}",
    "Current week": "Semaine en cours",
    "Past": "Terminée",
    "No activity": "Sans activité",
    "Avg activity": "Activité moy.",
    "Max activity": "Activité max.",
    "Ranks": "Rangs",
    "Invalid Discord webhook URL.": "URL de webhook Discord invalide.",
    "Could not reach Discord.": "Impossible de joindre Discord.",
    "Discord refused the message (HTTP {status}).": "Discord a refusé le message (HTTP {status}).",
    "No members parsed (HTTP {status}, {size} bytes). Raw page saved to {path}.": "Aucun membre lu (HTTP {status}, {size} octets). Page brute enregistrée dans {path}.",
    "Could not parse season dates from title: {title}": "Dates de saison illisibles dans le titre : {title}",
    "RSS feed has no item": "Le flux RSS ne contient aucun élément",
}

CATALOG["es"] = {
    "Export": "Exportar",
    "Members (CSV)": "Miembros (CSV)",
    "Inactive members (CSV)": "Miembros inactivos (CSV)",
    "Season report (JSON)": "Informe de temporada (JSON)",
    "Season calendar (.ics)": "Calendario de temporada (.ics)",
    "History backup (JSON)": "Copia del historial (JSON)",
    "Loading…": "Cargando…",
    "War Thunder forum and GitHub file unavailable.": "Foro de War Thunder y archivo de GitHub no disponibles.",
    "Season dates are out of date. New dates are announced on Discord.": "Las fechas de la temporada están desactualizadas. Las nuevas se anuncian en Discord.",
    "War Thunder forum unavailable: season dates come from GitHub.": "Foro de War Thunder no disponible: las fechas de la temporada vienen de GitHub.",
    "From GitHub · updated {date}": "Desde GitHub · actualizado {date}",
    "Welcome to WT-Platoon": "Bienvenido a WT-Platoon",
    "Enter your squadron tag below — it's the short identifier shown in brackets in War Thunder (e.g. PIXTO).\nData is fetched from the public page on warthunder.com.":
        "Introduce abajo la etiqueta de tu escuadrón: es el identificador corto que aparece entre corchetes en War Thunder (p. ej. PIXTO).\nLos datos se obtienen de la página pública de warthunder.com.",
    "Squadron tag": "Etiqueta del escuadrón",
    "Save and fetch squadron": "Guardar y cargar el escuadrón",
    "General": "General",
    "Squadron": "Escuadrón",
    "Low personal rating threshold": "Umbral de rating personal bajo",
    "Members at or below this personal clan rating are flagged.": "Se señala a los miembros con un rating personal igual o inferior a este umbral.",
    "Inactivity alert (days)": "Alerta de inactividad (días)",
    "Members at zero activity for this many recorded days are counted in the list header.": "Los miembros con actividad cero durante este número de días registrados se cuentan en el encabezado de la lista.",
    "Discord (optional)": "Discord (opcional)",
    "Webhook URL": "URL del webhook",
    "Language": "Idioma",
    "Automatic": "Automático",
    "Restart the app to apply the language.": "Reinicia la aplicación para aplicar el idioma.",
    "Open settings": "Abrir ajustes",
    "Refresh": "Actualizar",
    "Preferences…": "Preferencias…",
    "Send stats to Discord": "Enviar estadísticas a Discord",
    "Filter members…": "Filtrar miembros…",
    "Sort by": "Ordenar por",
    "Reverse order": "Invertir el orden",
    "Rating": "Rating",
    "Activity": "Actividad",
    "Name": "Nombre",
    "Rank": "Rango",
    "Date joined": "Fecha de ingreso",
    "Members": "Miembros",
    "Overview": "Resumen",
    "SRE": "SRE",
    "History": "Historial",
    "Commander": "Comandante",
    "Deputy": "Adjunto",
    "Officer": "Oficial",
    "Sergeant": "Sargento",
    "Private": "Soldado",
    "Filter by {rank}": "Filtrar: {rank}",
    "Clear rank filter": "Quitar el filtro de rango",
    "Fetching squadron '{tag}'…": "Cargando el escuadrón «{tag}»…",
    "Incomplete list: not saved to history.": "Lista incompleta: no se guardó en el historial.",
    "Could not save history.": "No se pudo guardar el historial.",
    "Loaded {count} members.": "{count} miembros cargados.",
    "SRE — season schedule unavailable": "SRE — calendario de temporada no disponible",
    "Could not load the season schedule": "No se pudo cargar el calendario de la temporada",
    "Add a Discord webhook URL in Preferences first.": "Añade primero una URL de webhook de Discord en las preferencias.",
    "Nothing to send yet.": "Todavía no hay nada que enviar.",
    "Stats sent to Discord.": "Estadísticas enviadas a Discord.",
    "Nothing to export yet.": "Todavía no hay nada que exportar.",
    "CSV exported: {path}": "CSV exportado: {path}",
    "{count} shown": "{count} mostrados",
    "rank: {rank}": "rango: {rank}",
    "{count} at or below rating {rating}": "{count} con rating {rating} o menos",
    "{count} with no activity": "{count} sin actividad",
    "{count} for {days}+ days": "{count} desde hace {days}+ d",
    "joined {date}": "ingresó el {date}",
    "SRE rating {rating}": "rating SRE {rating}",
    "⚠ No activity": "⚠ Sin actividad",
    "recorded since {date} ({days} days)": "registrado desde el {date} ({days} días)",
    "Activity: {value} / {max}": "Actividad: {value} / {max}",
    "At or below rating threshold": "Rating igual o inferior al umbral",
    "Updated {date}": "Actualizado el {date}",
    "From forum.warthunder.com · updated {date}": "De forum.warthunder.com · actualizado el {date}",
    "With activity": "Con actividad",
    "Avg activity (active members)": "Actividad media (miembros activos)",
    "Avg SRE rating": "Rating SRE medio",
    "distribution of activity: none, then steps of {step} up to {max}": "distribución de la actividad: ninguna, luego tramos de {step} hasta {max}",
    "No data yet": "Aún no hay datos",
    "Arrivals and departures": "Altas y bajas",
    "Average activity (members with activity)": "Actividad media (miembros con actividad)",
    "Members with activity": "Miembros con actividad",
    "Activity of one member": "Actividad de un miembro",
    "Average SRE rating (current season)": "Rating SRE medio (temporada actual)",
    "SRE ranking (clan rating)": "Clasificación SRE (rating de clan)",
    "No member has taken part in the SRE yet.": "Ningún miembro ha participado todavía en la SRE.",
    "Participants: {count} of {total}": "Participantes: {count} de {total}",
    "Clan rating": "Rating de clan",
    "Joined: {names}": "Altas: {names}",
    "Left: {names}": "Bajas: {names}",
    "No change recorded": "Ningún cambio registrado",
    "Needs at least two recorded days": "Hacen falta al menos dos días registrados",
    "Could not read history: {error}": "No se pudo leer el historial: {error}",
    "Recorded days: {count}": "Días registrados: {count}",
    "Season ended": "Temporada terminada",
    "Season not started yet": "La temporada aún no ha empezado",
    "Season start": "Inicio de temporada",
    "Season end": "Fin de temporada",
    "Status": "Estado",
    "Current max BR": "BR máx. actual",
    "Week {num} (max BR {br})": "Semana {num} (BR máx. {br})",
    "End-of-season bracket (max BR {br})": "Tramo de fin de temporada (BR máx. {br})",
    "Day {day} of {total} · {left} days left · {week}": "Día {day} de {total} · quedan {left} días · {week}",
    "Week {num} — Max BR {br}": "Semana {num} — BR máx. {br}",
    "End of season — Max BR {br}": "Fin de temporada — BR máx. {br}",
    "Current week": "Semana actual",
    "Past": "Pasada",
    "No activity": "Sin actividad",
    "Avg activity": "Actividad media",
    "Max activity": "Actividad máx.",
    "Ranks": "Rangos",
    "Invalid Discord webhook URL.": "URL de webhook de Discord no válida.",
    "Could not reach Discord.": "No se pudo contactar con Discord.",
    "Discord refused the message (HTTP {status}).": "Discord rechazó el mensaje (HTTP {status}).",
    "No members parsed (HTTP {status}, {size} bytes). Raw page saved to {path}.": "No se leyó ningún miembro (HTTP {status}, {size} bytes). Página en bruto guardada en {path}.",
    "Could not parse season dates from title: {title}": "No se pudieron leer las fechas de la temporada en el título: {title}",
    "RSS feed has no item": "El canal RSS no contiene ningún elemento",
}

CATALOG["it"] = {
    "Export": "Esporta",
    "Members (CSV)": "Membri (CSV)",
    "Inactive members (CSV)": "Membri inattivi (CSV)",
    "Season report (JSON)": "Resoconto della stagione (JSON)",
    "Season calendar (.ics)": "Calendario della stagione (.ics)",
    "History backup (JSON)": "Backup della cronologia (JSON)",
    "Loading…": "Caricamento…",
    "War Thunder forum and GitHub file unavailable.": "Forum di War Thunder e file su GitHub non disponibili.",
    "Season dates are out of date. New dates are announced on Discord.": "Le date della stagione non sono aggiornate. Le nuove date vengono annunciate su Discord.",
    "War Thunder forum unavailable: season dates come from GitHub.": "Forum di War Thunder non disponibile: le date della stagione provengono da GitHub.",
    "From GitHub · updated {date}": "Da GitHub · aggiornato {date}",
    "Welcome to WT-Platoon": "Benvenuto in WT-Platoon",
    "Enter your squadron tag below — it's the short identifier shown in brackets in War Thunder (e.g. PIXTO).\nData is fetched from the public page on warthunder.com.":
        "Inserisci qui sotto il tag del tuo squadrone: è l'identificativo breve mostrato tra parentesi quadre in War Thunder (es. PIXTO).\nI dati vengono letti dalla pagina pubblica di warthunder.com.",
    "Squadron tag": "Tag dello squadrone",
    "Save and fetch squadron": "Salva e carica lo squadrone",
    "General": "Generale",
    "Squadron": "Squadrone",
    "Low personal rating threshold": "Soglia di rating personale basso",
    "Members at or below this personal clan rating are flagged.": "I membri con un rating personale pari o inferiore a questa soglia vengono segnalati.",
    "Inactivity alert (days)": "Avviso di inattività (giorni)",
    "Members at zero activity for this many recorded days are counted in the list header.": "I membri con attività zero per questo numero di giorni registrati sono contati nell'intestazione dell'elenco.",
    "Discord (optional)": "Discord (facoltativo)",
    "Webhook URL": "URL del webhook",
    "Language": "Lingua",
    "Automatic": "Automatica",
    "Restart the app to apply the language.": "Riavvia l'applicazione per applicare la lingua.",
    "Open settings": "Apri le impostazioni",
    "Refresh": "Aggiorna",
    "Preferences…": "Preferenze…",
    "Send stats to Discord": "Invia statistiche a Discord",
    "Filter members…": "Filtra i membri…",
    "Sort by": "Ordina per",
    "Reverse order": "Inverti l'ordine",
    "Rating": "Rating",
    "Activity": "Attività",
    "Name": "Nome",
    "Rank": "Grado",
    "Date joined": "Data di ingresso",
    "Members": "Membri",
    "Overview": "Panoramica",
    "SRE": "SRE",
    "History": "Cronologia",
    "Commander": "Comandante",
    "Deputy": "Vice",
    "Officer": "Ufficiale",
    "Sergeant": "Sergente",
    "Private": "Soldato",
    "Filter by {rank}": "Filtra: {rank}",
    "Clear rank filter": "Rimuovi il filtro per grado",
    "Fetching squadron '{tag}'…": "Caricamento dello squadrone «{tag}»…",
    "Incomplete list: not saved to history.": "Elenco incompleto: non salvato nella cronologia.",
    "Could not save history.": "Impossibile salvare la cronologia.",
    "Loaded {count} members.": "{count} membri caricati.",
    "SRE — season schedule unavailable": "SRE — calendario della stagione non disponibile",
    "Could not load the season schedule": "Impossibile caricare il calendario della stagione",
    "Add a Discord webhook URL in Preferences first.": "Aggiungi prima un URL di webhook Discord nelle preferenze.",
    "Nothing to send yet.": "Non c'è ancora nulla da inviare.",
    "Stats sent to Discord.": "Statistiche inviate a Discord.",
    "Nothing to export yet.": "Non c'è ancora nulla da esportare.",
    "CSV exported: {path}": "CSV esportato: {path}",
    "{count} shown": "{count} mostrati",
    "rank: {rank}": "grado: {rank}",
    "{count} at or below rating {rating}": "{count} con rating {rating} o inferiore",
    "{count} with no activity": "{count} senza attività",
    "{count} for {days}+ days": "{count} da {days}+ g",
    "joined {date}": "ingresso il {date}",
    "SRE rating {rating}": "rating SRE {rating}",
    "⚠ No activity": "⚠ Nessuna attività",
    "recorded since {date} ({days} days)": "registrato dal {date} ({days} giorni)",
    "Activity: {value} / {max}": "Attività: {value} / {max}",
    "At or below rating threshold": "Rating pari o inferiore alla soglia",
    "Updated {date}": "Aggiornato il {date}",
    "From forum.warthunder.com · updated {date}": "Da forum.warthunder.com · aggiornato il {date}",
    "With activity": "Con attività",
    "Avg activity (active members)": "Attività media (membri attivi)",
    "Avg SRE rating": "Rating SRE medio",
    "distribution of activity: none, then steps of {step} up to {max}": "distribuzione dell'attività: nessuna, poi a scaglioni di {step} fino a {max}",
    "No data yet": "Ancora nessun dato",
    "Arrivals and departures": "Arrivi e partenze",
    "Average activity (members with activity)": "Attività media (membri con attività)",
    "Members with activity": "Membri con attività",
    "Activity of one member": "Attività di un membro",
    "Average SRE rating (current season)": "Rating SRE medio (stagione in corso)",
    "SRE ranking (clan rating)": "Classifica SRE (rating del clan)",
    "No member has taken part in the SRE yet.": "Nessun membro ha ancora partecipato alla SRE.",
    "Participants: {count} of {total}": "Partecipanti: {count} su {total}",
    "Clan rating": "Rating del clan",
    "Joined: {names}": "Arrivati: {names}",
    "Left: {names}": "Usciti: {names}",
    "No change recorded": "Nessuna modifica registrata",
    "Needs at least two recorded days": "Servono almeno due giorni registrati",
    "Could not read history: {error}": "Impossibile leggere la cronologia: {error}",
    "Recorded days: {count}": "Giorni registrati: {count}",
    "Season ended": "Stagione terminata",
    "Season not started yet": "La stagione non è ancora iniziata",
    "Season start": "Inizio stagione",
    "Season end": "Fine stagione",
    "Status": "Stato",
    "Current max BR": "BR max attuale",
    "Week {num} (max BR {br})": "Settimana {num} (BR max {br})",
    "End-of-season bracket (max BR {br})": "Fascia di fine stagione (BR max {br})",
    "Day {day} of {total} · {left} days left · {week}": "Giorno {day} di {total} · mancano {left} giorni · {week}",
    "Week {num} — Max BR {br}": "Settimana {num} — BR max {br}",
    "End of season — Max BR {br}": "Fine stagione — BR max {br}",
    "Current week": "Settimana in corso",
    "Past": "Conclusa",
    "No activity": "Senza attività",
    "Avg activity": "Attività media",
    "Max activity": "Attività max.",
    "Ranks": "Gradi",
    "Invalid Discord webhook URL.": "URL del webhook Discord non valido.",
    "Could not reach Discord.": "Impossibile raggiungere Discord.",
    "Discord refused the message (HTTP {status}).": "Discord ha rifiutato il messaggio (HTTP {status}).",
    "No members parsed (HTTP {status}, {size} bytes). Raw page saved to {path}.": "Nessun membro letto (HTTP {status}, {size} byte). Pagina grezza salvata in {path}.",
    "Could not parse season dates from title: {title}": "Impossibile leggere le date della stagione dal titolo: {title}",
    "RSS feed has no item": "Il feed RSS non contiene elementi",
}

CATALOG["de"] = {
    "Export": "Exportieren",
    "Members (CSV)": "Mitglieder (CSV)",
    "Inactive members (CSV)": "Inaktive Mitglieder (CSV)",
    "Season report (JSON)": "Saisonbericht (JSON)",
    "Season calendar (.ics)": "Saisonkalender (.ics)",
    "History backup (JSON)": "Verlaufssicherung (JSON)",
    "Loading…": "Wird geladen…",
    "War Thunder forum and GitHub file unavailable.": "War-Thunder-Forum und GitHub-Datei nicht verfügbar.",
    "Season dates are out of date. New dates are announced on Discord.": "Die Saisondaten sind veraltet. Neue Termine werden auf Discord angekündigt.",
    "War Thunder forum unavailable: season dates come from GitHub.": "War-Thunder-Forum nicht verfügbar: Die Saisondaten stammen von GitHub.",
    "From GitHub · updated {date}": "Von GitHub · aktualisiert {date}",
    "Welcome to WT-Platoon": "Willkommen bei WT-Platoon",
    "Enter your squadron tag below — it's the short identifier shown in brackets in War Thunder (e.g. PIXTO).\nData is fetched from the public page on warthunder.com.":
        "Gib unten das Kürzel deiner Staffel ein – es ist die kurze Kennung in eckigen Klammern in War Thunder (z. B. PIXTO).\nDie Daten werden von der öffentlichen Seite auf warthunder.com abgerufen.",
    "Squadron tag": "Staffelkürzel",
    "Save and fetch squadron": "Speichern und Staffel laden",
    "General": "Allgemein",
    "Squadron": "Staffel",
    "Low personal rating threshold": "Schwelle für niedriges persönliches Rating",
    "Members at or below this personal clan rating are flagged.": "Mitglieder mit einem persönlichen Rating auf oder unter dieser Schwelle werden markiert.",
    "Inactivity alert (days)": "Inaktivitätswarnung (Tage)",
    "Members at zero activity for this many recorded days are counted in the list header.": "Mitglieder, die so viele aufgezeichnete Tage ohne Aktivität sind, werden in der Kopfzeile der Liste gezählt.",
    "Discord (optional)": "Discord (optional)",
    "Webhook URL": "Webhook-URL",
    "Language": "Sprache",
    "Automatic": "Automatisch",
    "Restart the app to apply the language.": "Starte die App neu, um die Sprache zu übernehmen.",
    "Open settings": "Einstellungen öffnen",
    "Refresh": "Aktualisieren",
    "Preferences…": "Einstellungen…",
    "Send stats to Discord": "Statistik an Discord senden",
    "Filter members…": "Mitglieder filtern…",
    "Sort by": "Sortieren nach",
    "Reverse order": "Reihenfolge umkehren",
    "Rating": "Rating",
    "Activity": "Aktivität",
    "Name": "Name",
    "Rank": "Rang",
    "Date joined": "Beitrittsdatum",
    "Members": "Mitglieder",
    "Overview": "Übersicht",
    "SRE": "SRE",
    "History": "Verlauf",
    "Commander": "Kommandant",
    "Deputy": "Stellvertreter",
    "Officer": "Offizier",
    "Sergeant": "Sergeant",
    "Private": "Soldat",
    "Filter by {rank}": "Filtern: {rank}",
    "Clear rank filter": "Rangfilter entfernen",
    "Fetching squadron '{tag}'…": "Lade Staffel „{tag}“…",
    "Incomplete list: not saved to history.": "Unvollständige Liste: nicht im Verlauf gespeichert.",
    "Could not save history.": "Der Verlauf konnte nicht gespeichert werden.",
    "Loaded {count} members.": "{count} Mitglieder geladen.",
    "SRE — season schedule unavailable": "SRE – Saisonplan nicht verfügbar",
    "Could not load the season schedule": "Der Saisonplan konnte nicht geladen werden",
    "Add a Discord webhook URL in Preferences first.": "Trage zuerst in den Einstellungen eine Discord-Webhook-URL ein.",
    "Nothing to send yet.": "Noch nichts zu senden.",
    "Stats sent to Discord.": "Statistik an Discord gesendet.",
    "Nothing to export yet.": "Noch nichts zu exportieren.",
    "CSV exported: {path}": "CSV exportiert: {path}",
    "{count} shown": "{count} angezeigt",
    "rank: {rank}": "Rang: {rank}",
    "{count} at or below rating {rating}": "{count} mit Rating {rating} oder weniger",
    "{count} with no activity": "{count} ohne Aktivität",
    "{count} for {days}+ days": "{count} seit {days}+ T",
    "joined {date}": "beigetreten am {date}",
    "SRE rating {rating}": "SRE-Rating {rating}",
    "⚠ No activity": "⚠ Keine Aktivität",
    "recorded since {date} ({days} days)": "erfasst seit {date} ({days} Tage)",
    "Activity: {value} / {max}": "Aktivität: {value} / {max}",
    "At or below rating threshold": "Rating auf oder unter der Schwelle",
    "Updated {date}": "Aktualisiert am {date}",
    "From forum.warthunder.com · updated {date}": "Von forum.warthunder.com · aktualisiert am {date}",
    "With activity": "Mit Aktivität",
    "Avg activity (active members)": "Ø Aktivität (aktive Mitglieder)",
    "Avg SRE rating": "Ø SRE-Rating",
    "distribution of activity: none, then steps of {step} up to {max}": "Verteilung der Aktivität: keine, dann in Schritten von {step} bis {max}",
    "No data yet": "Noch keine Daten",
    "Arrivals and departures": "Beitritte und Austritte",
    "Average activity (members with activity)": "Durchschnittliche Aktivität (Mitglieder mit Aktivität)",
    "Members with activity": "Mitglieder mit Aktivität",
    "Activity of one member": "Aktivität eines Mitglieds",
    "Average SRE rating (current season)": "Durchschnittliches SRE-Rating (aktuelle Saison)",
    "SRE ranking (clan rating)": "SRE-Rangliste (Clan-Rating)",
    "No member has taken part in the SRE yet.": "Noch hat kein Mitglied an der SRE teilgenommen.",
    "Participants: {count} of {total}": "Teilnehmer: {count} von {total}",
    "Clan rating": "Clan-Rating",
    "Joined: {names}": "Beigetreten: {names}",
    "Left: {names}": "Ausgetreten: {names}",
    "No change recorded": "Keine Änderung aufgezeichnet",
    "Needs at least two recorded days": "Mindestens zwei aufgezeichnete Tage nötig",
    "Could not read history: {error}": "Der Verlauf konnte nicht gelesen werden: {error}",
    "Recorded days: {count}": "Aufgezeichnete Tage: {count}",
    "Season ended": "Saison beendet",
    "Season not started yet": "Die Saison hat noch nicht begonnen",
    "Season start": "Saisonbeginn",
    "Season end": "Saisonende",
    "Status": "Status",
    "Current max BR": "Aktuelles Max-BR",
    "Week {num} (max BR {br})": "Woche {num} (Max-BR {br})",
    "End-of-season bracket (max BR {br})": "Saisonabschluss-Stufe (Max-BR {br})",
    "Day {day} of {total} · {left} days left · {week}": "Tag {day} von {total} · noch {left} Tage · {week}",
    "Week {num} — Max BR {br}": "Woche {num} – Max-BR {br}",
    "End of season — Max BR {br}": "Saisonende – Max-BR {br}",
    "Current week": "Aktuelle Woche",
    "Past": "Vorbei",
    "No activity": "Ohne Aktivität",
    "Avg activity": "Ø Aktivität",
    "Max activity": "Max. Aktivität",
    "Ranks": "Ränge",
    "Invalid Discord webhook URL.": "Ungültige Discord-Webhook-URL.",
    "Could not reach Discord.": "Discord ist nicht erreichbar.",
    "Discord refused the message (HTTP {status}).": "Discord hat die Nachricht abgelehnt (HTTP {status}).",
    "No members parsed (HTTP {status}, {size} bytes). Raw page saved to {path}.": "Keine Mitglieder gelesen (HTTP {status}, {size} Bytes). Rohseite gespeichert unter {path}.",
    "Could not parse season dates from title: {title}": "Saisondaten im Titel nicht lesbar: {title}",
    "RSS feed has no item": "Der RSS-Feed enthält keinen Eintrag",
}

CATALOG["ru"] = {
    "Export": "Экспорт",
    "Members (CSV)": "Участники (CSV)",
    "Inactive members (CSV)": "Неактивные участники (CSV)",
    "Season report (JSON)": "Отчёт о сезоне (JSON)",
    "Season calendar (.ics)": "Календарь сезона (.ics)",
    "History backup (JSON)": "Резервная копия истории (JSON)",
    "Loading…": "Загрузка…",
    "War Thunder forum and GitHub file unavailable.": "Форум War Thunder и файл на GitHub недоступны.",
    "Season dates are out of date. New dates are announced on Discord.": "Даты сезона устарели. Новые даты объявляются в Discord.",
    "War Thunder forum unavailable: season dates come from GitHub.": "Форум War Thunder недоступен: даты сезона взяты с GitHub.",
    "From GitHub · updated {date}": "Из GitHub · обновлено {date}",
    "Welcome to WT-Platoon": "Добро пожаловать в WT-Platoon",
    "Enter your squadron tag below — it's the short identifier shown in brackets in War Thunder (e.g. PIXTO).\nData is fetched from the public page on warthunder.com.":
        "Введите ниже тег вашей эскадрильи — это короткий идентификатор в скобках в War Thunder (например, PIXTO).\nДанные загружаются с публичной страницы warthunder.com.",
    "Squadron tag": "Тег эскадрильи",
    "Save and fetch squadron": "Сохранить и загрузить эскадрилью",
    "General": "Общие",
    "Squadron": "Эскадрилья",
    "Low personal rating threshold": "Порог низкого личного рейтинга",
    "Members at or below this personal clan rating are flagged.": "Участники с личным рейтингом не выше этого порога отмечаются.",
    "Inactivity alert (days)": "Оповещение о неактивности (дни)",
    "Members at zero activity for this many recorded days are counted in the list header.": "Участники с нулевой активностью в течение такого числа записанных дней учитываются в заголовке списка.",
    "Discord (optional)": "Discord (необязательно)",
    "Webhook URL": "URL вебхука",
    "Language": "Язык",
    "Automatic": "Автоматически",
    "Restart the app to apply the language.": "Перезапустите приложение, чтобы применить язык.",
    "Open settings": "Открыть настройки",
    "Refresh": "Обновить",
    "Preferences…": "Настройки…",
    "Send stats to Discord": "Отправить статистику в Discord",
    "Filter members…": "Фильтр участников…",
    "Sort by": "Сортировка",
    "Reverse order": "Обратный порядок",
    "Rating": "Рейтинг",
    "Activity": "Активность",
    "Name": "Имя",
    "Rank": "Звание",
    "Date joined": "Дата вступления",
    "Members": "Участники",
    "Overview": "Обзор",
    "SRE": "SRE",
    "History": "История",
    "Commander": "Командир",
    "Deputy": "Заместитель",
    "Officer": "Офицер",
    "Sergeant": "Сержант",
    "Private": "Рядовой",
    "Filter by {rank}": "Фильтр: {rank}",
    "Clear rank filter": "Сбросить фильтр по званию",
    "Fetching squadron '{tag}'…": "Загрузка эскадрильи «{tag}»…",
    "Incomplete list: not saved to history.": "Список неполный: в историю не сохранён.",
    "Could not save history.": "Не удалось сохранить историю.",
    "Loaded {count} members.": "Загружено участников: {count}.",
    "SRE — season schedule unavailable": "SRE — расписание сезона недоступно",
    "Could not load the season schedule": "Не удалось загрузить расписание сезона",
    "Add a Discord webhook URL in Preferences first.": "Сначала укажите URL вебхука Discord в настройках.",
    "Nothing to send yet.": "Пока нечего отправлять.",
    "Stats sent to Discord.": "Статистика отправлена в Discord.",
    "Nothing to export yet.": "Пока нечего экспортировать.",
    "CSV exported: {path}": "CSV экспортирован: {path}",
    "{count} shown": "Показано: {count}",
    "rank: {rank}": "звание: {rank}",
    "{count} at or below rating {rating}": "{count} с рейтингом {rating} или ниже",
    "{count} with no activity": "{count} без активности",
    "{count} for {days}+ days": "{count} от {days} дн.",
    "joined {date}": "вступил {date}",
    "SRE rating {rating}": "рейтинг SRE {rating}",
    "⚠ No activity": "⚠ Нет активности",
    "recorded since {date} ({days} days)": "записано с {date} (дней: {days})",
    "Activity: {value} / {max}": "Активность: {value} / {max}",
    "At or below rating threshold": "Рейтинг не выше порога",
    "Updated {date}": "Обновлено {date}",
    "From forum.warthunder.com · updated {date}": "С forum.warthunder.com · обновлено {date}",
    "With activity": "С активностью",
    "Avg activity (active members)": "Средняя активность (активные)",
    "Avg SRE rating": "Средний рейтинг SRE",
    "distribution of activity: none, then steps of {step} up to {max}": "распределение активности: нет, затем шаг {step} до {max}",
    "No data yet": "Данных пока нет",
    "Arrivals and departures": "Вступления и выходы",
    "Average activity (members with activity)": "Средняя активность (участники с активностью)",
    "Members with activity": "Участники с активностью",
    "Activity of one member": "Активность одного участника",
    "Average SRE rating (current season)": "Средний рейтинг SRE (текущий сезон)",
    "SRE ranking (clan rating)": "Рейтинг SRE (клановый рейтинг)",
    "No member has taken part in the SRE yet.": "Пока никто из участников не играл в SRE.",
    "Participants: {count} of {total}": "Участвовали: {count} из {total}",
    "Clan rating": "Клановый рейтинг",
    "Joined: {names}": "Вступили: {names}",
    "Left: {names}": "Вышли: {names}",
    "No change recorded": "Изменений не записано",
    "Needs at least two recorded days": "Нужно минимум два записанных дня",
    "Could not read history: {error}": "Не удалось прочитать историю: {error}",
    "Recorded days: {count}": "Записанных дней: {count}",
    "Season ended": "Сезон завершён",
    "Season not started yet": "Сезон ещё не начался",
    "Season start": "Начало сезона",
    "Season end": "Конец сезона",
    "Status": "Статус",
    "Current max BR": "Текущий макс. BR",
    "Week {num} (max BR {br})": "Неделя {num} (макс. BR {br})",
    "End-of-season bracket (max BR {br})": "Финальный период сезона (макс. BR {br})",
    "Day {day} of {total} · {left} days left · {week}": "День {day} из {total} · осталось дней: {left} · {week}",
    "Week {num} — Max BR {br}": "Неделя {num} — макс. BR {br}",
    "End of season — Max BR {br}": "Конец сезона — макс. BR {br}",
    "Current week": "Текущая неделя",
    "Past": "Прошла",
    "No activity": "Без активности",
    "Avg activity": "Средняя активность",
    "Max activity": "Макс. активность",
    "Ranks": "Звания",
    "Invalid Discord webhook URL.": "Неверный URL вебхука Discord.",
    "Could not reach Discord.": "Не удалось связаться с Discord.",
    "Discord refused the message (HTTP {status}).": "Discord отклонил сообщение (HTTP {status}).",
    "No members parsed (HTTP {status}, {size} bytes). Raw page saved to {path}.": "Участники не найдены (HTTP {status}, байт: {size}). Исходная страница сохранена в {path}.",
    "Could not parse season dates from title: {title}": "Не удалось разобрать даты сезона в заголовке: {title}",
    "RSS feed has no item": "В RSS-ленте нет записей",
}

CATALOG["fr"].update({
    'About WT-Platoon': 'À propos de WT-Platoon',
    'War Thunder squadron manager': "Gestionnaire d'escadron War Thunder",
    'Squadron data comes from the public pages of warthunder.com. Everything is stored on your computer.': "Les données de l'escadron proviennent des pages publiques de warthunder.com. Tout est stocké sur votre ordinateur.",
    'Unofficial tool, not affiliated with Gaijin Entertainment. War Thunder is a trademark of Gaijin Entertainment.': 'Outil non officiel, non affilié à Gaijin Entertainment. War Thunder est une marque de Gaijin Entertainment.',
})
CATALOG["es"].update({
    'About WT-Platoon': 'Acerca de WT-Platoon',
    'War Thunder squadron manager': 'Gestor de escuadrón de War Thunder',
    'Squadron data comes from the public pages of warthunder.com. Everything is stored on your computer.': 'Los datos del escuadrón provienen de las páginas públicas de warthunder.com. Todo se guarda en tu ordenador.',
    'Unofficial tool, not affiliated with Gaijin Entertainment. War Thunder is a trademark of Gaijin Entertainment.': 'Herramienta no oficial, sin relación con Gaijin Entertainment. War Thunder es una marca de Gaijin Entertainment.',
})
CATALOG["it"].update({
    'About WT-Platoon': 'Informazioni su WT-Platoon',
    'War Thunder squadron manager': 'Gestore di squadrone per War Thunder',
    'Squadron data comes from the public pages of warthunder.com. Everything is stored on your computer.': 'I dati dello squadrone provengono dalle pagine pubbliche di warthunder.com. Tutto è salvato sul tuo computer.',
    'Unofficial tool, not affiliated with Gaijin Entertainment. War Thunder is a trademark of Gaijin Entertainment.': 'Strumento non ufficiale, non affiliato a Gaijin Entertainment. War Thunder è un marchio di Gaijin Entertainment.',
})
CATALOG["de"].update({
    'About WT-Platoon': 'Über WT-Platoon',
    'War Thunder squadron manager': 'Staffelverwaltung für War Thunder',
    'Squadron data comes from the public pages of warthunder.com. Everything is stored on your computer.': 'Die Staffeldaten stammen von den öffentlichen Seiten von warthunder.com. Alles wird auf deinem Computer gespeichert.',
    'Unofficial tool, not affiliated with Gaijin Entertainment. War Thunder is a trademark of Gaijin Entertainment.': 'Inoffizielles Werkzeug, nicht mit Gaijin Entertainment verbunden. War Thunder ist eine Marke von Gaijin Entertainment.',
})
CATALOG["ru"].update({
    'About WT-Platoon': 'О программе WT-Platoon',
    'War Thunder squadron manager': 'Менеджер полка War Thunder',
    'Squadron data comes from the public pages of warthunder.com. Everything is stored on your computer.': 'Данные полка берутся с публичных страниц warthunder.com. Всё хранится на вашем компьютере.',
    'Unofficial tool, not affiliated with Gaijin Entertainment. War Thunder is a trademark of Gaijin Entertainment.': 'Неофициальный инструмент, не связан с Gaijin Entertainment. War Thunder — торговая марка Gaijin Entertainment.',
})

CATALOG["fr"].update({
    '{points} pts': '{points} pts',
    '+{count} more': '+{count} de plus',
    'Arrivals': 'Arrivées',
    'Departures': 'Départs',
    'Avg change': 'Évol. moyenne',
    '🚨 Critical activity alert': "🚨 Alerte d'activité critique",
    'Members below {limit} points: {count}': 'Membres sous {limit} points : {count}',
    '👀 Monitoring needed': '👀 À surveiller',
    'Members between {low} and {high} points: {count}': 'Membres entre {low} et {high} points : {count}',
    '✅ No alert': '✅ Aucune alerte',
    'Every member has at least {limit} points.': 'Tous les membres ont au moins {limit} points.',
    'Include member names': 'Inclure les pseudos',
    'Lists the members under the activity thresholds, and arrivals and departures. Names are public on warthunder.com but will be posted on your server.': "Liste les membres sous les seuils d'activité, ainsi que les arrivées et départs. Les pseudos sont publics sur warthunder.com mais seront publiés sur votre serveur.",
})
CATALOG["es"].update({
    '{points} pts': '{points} pts',
    '+{count} more': '+{count} más',
    'Arrivals': 'Llegadas',
    'Departures': 'Salidas',
    'Avg change': 'Cambio medio',
    '🚨 Critical activity alert': '🚨 Alerta de actividad crítica',
    'Members below {limit} points: {count}': 'Miembros por debajo de {limit} puntos: {count}',
    '👀 Monitoring needed': '👀 Requiere seguimiento',
    'Members between {low} and {high} points: {count}': 'Miembros entre {low} y {high} puntos: {count}',
    '✅ No alert': '✅ Sin alertas',
    'Every member has at least {limit} points.': 'Todos los miembros tienen al menos {limit} puntos.',
    'Include member names': 'Incluir nombres de miembros',
    'Lists the members under the activity thresholds, and arrivals and departures. Names are public on warthunder.com but will be posted on your server.': 'Enumera los miembros por debajo de los umbrales de actividad, y las llegadas y salidas. Los nombres son públicos en warthunder.com pero se publicarán en tu servidor.',
})
CATALOG["it"].update({
    '{points} pts': '{points} pt',
    '+{count} more': '+{count} altri',
    'Arrivals': 'Arrivi',
    'Departures': 'Partenze',
    'Avg change': 'Variazione media',
    '🚨 Critical activity alert': '🚨 Allarme attività critica',
    'Members below {limit} points: {count}': 'Membri sotto {limit} punti: {count}',
    '👀 Monitoring needed': '👀 Da monitorare',
    'Members between {low} and {high} points: {count}': 'Membri tra {low} e {high} punti: {count}',
    '✅ No alert': '✅ Nessun allarme',
    'Every member has at least {limit} points.': 'Tutti i membri hanno almeno {limit} punti.',
    'Include member names': 'Includi i nomi dei membri',
    'Lists the members under the activity thresholds, and arrivals and departures. Names are public on warthunder.com but will be posted on your server.': 'Elenca i membri sotto le soglie di attività, oltre ad arrivi e partenze. I nomi sono pubblici su warthunder.com ma saranno pubblicati sul tuo server.',
})
CATALOG["de"].update({
    '{points} pts': '{points} Pkt.',
    '+{count} more': '+{count} weitere',
    'Arrivals': 'Neuzugänge',
    'Departures': 'Abgänge',
    'Avg change': 'Ø-Änderung',
    '🚨 Critical activity alert': '🚨 Kritische Aktivitätswarnung',
    'Members below {limit} points: {count}': 'Mitglieder unter {limit} Punkten: {count}',
    '👀 Monitoring needed': '👀 Beobachten',
    'Members between {low} and {high} points: {count}': 'Mitglieder zwischen {low} und {high} Punkten: {count}',
    '✅ No alert': '✅ Keine Warnung',
    'Every member has at least {limit} points.': 'Alle Mitglieder haben mindestens {limit} Punkte.',
    'Include member names': 'Mitgliedsnamen einbeziehen',
    'Lists the members under the activity thresholds, and arrivals and departures. Names are public on warthunder.com but will be posted on your server.': 'Listet die Mitglieder unter den Aktivitätsschwellen sowie Zu- und Abgänge auf. Die Namen sind auf warthunder.com öffentlich, werden aber auf deinem Server veröffentlicht.',
})
CATALOG["ru"].update({
    '{points} pts': '{points} очк.',
    '+{count} more': 'ещё +{count}',
    'Arrivals': 'Новые участники',
    'Departures': 'Выбывшие',
    'Avg change': 'Изм. среднего',
    '🚨 Critical activity alert': '🚨 Критическая активность',
    'Members below {limit} points: {count}': 'Участников ниже {limit} очков: {count}',
    '👀 Monitoring needed': '👀 Под наблюдением',
    'Members between {low} and {high} points: {count}': 'Участников от {low} до {high} очков: {count}',
    '✅ No alert': '✅ Без предупреждений',
    'Every member has at least {limit} points.': 'У всех участников не менее {limit} очков.',
    'Include member names': 'Указывать имена участников',
    'Lists the members under the activity thresholds, and arrivals and departures. Names are public on warthunder.com but will be posted on your server.': 'Перечисляет участников ниже порогов активности, а также приходы и уходы. Имена публичны на warthunder.com, но будут опубликованы на вашем сервере.',
})

CATALOG["fr"]['Already up to date (updated {minutes} min ago).'] = 'Déjà à jour (actualisé il y a {minutes} min).'
CATALOG["es"]['Already up to date (updated {minutes} min ago).'] = 'Ya está actualizado (hace {minutes} min).'
CATALOG["it"]['Already up to date (updated {minutes} min ago).'] = 'Già aggiornato (aggiornato {minutes} min fa).'
CATALOG["de"]['Already up to date (updated {minutes} min ago).'] = 'Bereits aktuell (vor {minutes} Min. aktualisiert).'
CATALOG["ru"]['Already up to date (updated {minutes} min ago).'] = 'Уже актуально (обновлено {minutes} мин. назад).'

CATALOG["fr"].update({'Inactive for {days}+ days': 'Inactifs depuis {days}+ jours', 'Only members at zero activity for several recorded days': 'Uniquement les membres à zéro activité depuis plusieurs jours enregistrés', 'No inactive member to export.': 'Aucun membre inactif à exporter.'})
CATALOG["es"].update({'Inactive for {days}+ days': 'Inactivos desde hace {days}+ días', 'Only members at zero activity for several recorded days': 'Solo miembros con actividad cero durante varios días registrados', 'No inactive member to export.': 'No hay miembros inactivos que exportar.'})
CATALOG["it"].update({'Inactive for {days}+ days': 'Inattivi da {days}+ giorni', 'Only members at zero activity for several recorded days': 'Solo i membri a zero attività da più giorni registrati', 'No inactive member to export.': 'Nessun membro inattivo da esportare.'})
CATALOG["de"].update({'Inactive for {days}+ days': 'Inaktiv seit {days}+ Tagen', 'Only members at zero activity for several recorded days': 'Nur Mitglieder mit null Aktivität an mehreren aufgezeichneten Tagen', 'No inactive member to export.': 'Keine inaktiven Mitglieder zum Exportieren.'})
CATALOG["ru"].update({'Inactive for {days}+ days': 'Неактивны {days}+ дн.', 'Only members at zero activity for several recorded days': 'Только участники с нулевой активностью несколько записанных дней', 'No inactive member to export.': 'Нет неактивных участников для экспорта.'})

CATALOG["fr"].update({'Weekly summary': 'Résumé hebdomadaire', 'Weekly summary since {date}': 'Résumé hebdomadaire depuis le {date}', 'Since {date}: arrivals {arrivals}, departures {departures}': 'Depuis le {date} : arrivées {arrivals}, départs {departures}', 'Since {date}: arrivals {arrivals}, departures {departures}, average activity {change}': 'Depuis le {date} : arrivées {arrivals}, départs {departures}, activité moyenne {change}', 'Sent automatically at most once every 7 days when the squadron is fetched, also in the background with “wt-platoon --snapshot”. Needs a webhook URL.': "Envoyé automatiquement au plus une fois tous les 7 jours lors de la récupération de l'escadron, aussi en arrière-plan avec « wt-platoon --snapshot ». Nécessite une URL de webhook.", 'Weekly summary sent to Discord.': 'Résumé hebdomadaire envoyé sur Discord.'})
CATALOG["es"].update({'Weekly summary': 'Resumen semanal', 'Weekly summary since {date}': 'Resumen semanal desde el {date}', 'Since {date}: arrivals {arrivals}, departures {departures}': 'Desde el {date}: llegadas {arrivals}, salidas {departures}', 'Since {date}: arrivals {arrivals}, departures {departures}, average activity {change}': 'Desde el {date}: llegadas {arrivals}, salidas {departures}, actividad media {change}', 'Sent automatically at most once every 7 days when the squadron is fetched, also in the background with “wt-platoon --snapshot”. Needs a webhook URL.': 'Se envía automáticamente como máximo una vez cada 7 días al obtener el escuadrón, también en segundo plano con «wt-platoon --snapshot». Requiere una URL de webhook.', 'Weekly summary sent to Discord.': 'Resumen semanal enviado a Discord.'})
CATALOG["it"].update({'Weekly summary': 'Riepilogo settimanale', 'Weekly summary since {date}': 'Riepilogo settimanale dal {date}', 'Since {date}: arrivals {arrivals}, departures {departures}': 'Dal {date}: arrivi {arrivals}, partenze {departures}', 'Since {date}: arrivals {arrivals}, departures {departures}, average activity {change}': 'Dal {date}: arrivi {arrivals}, partenze {departures}, attività media {change}', 'Sent automatically at most once every 7 days when the squadron is fetched, also in the background with “wt-platoon --snapshot”. Needs a webhook URL.': 'Inviato automaticamente al massimo una volta ogni 7 giorni quando lo squadrone viene aggiornato, anche in background con «wt-platoon --snapshot». Richiede un URL webhook.', 'Weekly summary sent to Discord.': 'Riepilogo settimanale inviato a Discord.'})
CATALOG["de"].update({'Weekly summary': 'Wochenzusammenfassung', 'Weekly summary since {date}': 'Wochenzusammenfassung seit {date}', 'Since {date}: arrivals {arrivals}, departures {departures}': 'Seit {date}: Neuzugänge {arrivals}, Abgänge {departures}', 'Since {date}: arrivals {arrivals}, departures {departures}, average activity {change}': 'Seit {date}: Neuzugänge {arrivals}, Abgänge {departures}, durchschnittliche Aktivität {change}', 'Sent automatically at most once every 7 days when the squadron is fetched, also in the background with “wt-platoon --snapshot”. Needs a webhook URL.': 'Wird höchstens alle 7 Tage automatisch gesendet, wenn die Staffel abgerufen wird, auch im Hintergrund mit „wt-platoon --snapshot“. Benötigt eine Webhook-URL.', 'Weekly summary sent to Discord.': 'Wochenzusammenfassung an Discord gesendet.'})
CATALOG["ru"].update({'Weekly summary': 'Еженедельная сводка', 'Weekly summary since {date}': 'Еженедельная сводка с {date}', 'Since {date}: arrivals {arrivals}, departures {departures}': 'С {date}: пришли {arrivals}, ушли {departures}', 'Since {date}: arrivals {arrivals}, departures {departures}, average activity {change}': 'С {date}: пришли {arrivals}, ушли {departures}, средняя активность {change}', 'Sent automatically at most once every 7 days when the squadron is fetched, also in the background with “wt-platoon --snapshot”. Needs a webhook URL.': 'Отправляется автоматически не чаще раза в 7 дней при загрузке данных полка, а также в фоне командой «wt-platoon --snapshot». Нужен URL вебхука.', 'Weekly summary sent to Discord.': 'Еженедельная сводка отправлена в Discord.'})
CATALOG["fr"].update({"Background": "Arrière-plan", "Run in background": "Exécuter en arrière-plan", "Closing the window keeps WT-Platoon running with a system tray icon, and the squadron is fetched regularly. On GNOME, the AppIndicator extension is needed to see the icon.": "Fermer la fenêtre garde WT-Platoon actif avec une icône dans la zone de notification, et l'escadron est récupéré régulièrement. Sous GNOME, l'extension AppIndicator est nécessaire pour voir l'icône.", "Start at login": "Lancer au démarrage", "Starts hidden, in the tray, when you log in.": "Démarre masqué, dans la zone de notification, à l'ouverture de session.", "Fetch every (hours)": "Récupérer toutes les (heures)", "How often the squadron page is requested while the app runs in the background.": "Fréquence de requête de la page de l'escadron quand l'application tourne en arrière-plan.", "Show WT-Platoon": "Afficher WT-Platoon", "Refresh now": "Actualiser maintenant", "Quit": "Quitter", "Could not change the start at login setting: {error}": "Impossible de modifier le lancement au démarrage : {error}"})
CATALOG["es"].update({"Background": "Segundo plano", "Run in background": "Ejecutar en segundo plano", "Closing the window keeps WT-Platoon running with a system tray icon, and the squadron is fetched regularly. On GNOME, the AppIndicator extension is needed to see the icon.": "Al cerrar la ventana, WT-Platoon sigue activo con un icono en la bandeja del sistema y el escuadrón se obtiene con regularidad. En GNOME hace falta la extensión AppIndicator para ver el icono.", "Start at login": "Iniciar al arrancar la sesión", "Starts hidden, in the tray, when you log in.": "Se inicia oculto, en la bandeja, al iniciar sesión.", "Fetch every (hours)": "Obtener cada (horas)", "How often the squadron page is requested while the app runs in the background.": "Con qué frecuencia se solicita la página del escuadrón mientras la aplicación se ejecuta en segundo plano.", "Show WT-Platoon": "Mostrar WT-Platoon", "Refresh now": "Actualizar ahora", "Quit": "Salir", "Could not change the start at login setting: {error}": "No se pudo cambiar el inicio con la sesión: {error}"})
CATALOG["it"].update({"Background": "Sfondo", "Run in background": "Esegui in background", "Closing the window keeps WT-Platoon running with a system tray icon, and the squadron is fetched regularly. On GNOME, the AppIndicator extension is needed to see the icon.": "Chiudendo la finestra WT-Platoon resta attivo con un'icona nell'area di notifica e lo squadrone viene aggiornato regolarmente. In GNOME serve l'estensione AppIndicator per vedere l'icona.", "Start at login": "Avvia all'accesso", "Starts hidden, in the tray, when you log in.": "Si avvia nascosto, nell'area di notifica, quando accedi.", "Fetch every (hours)": "Aggiorna ogni (ore)", "How often the squadron page is requested while the app runs in the background.": "Ogni quanto viene richiesta la pagina dello squadrone mentre l'app è in background.", "Show WT-Platoon": "Mostra WT-Platoon", "Refresh now": "Aggiorna ora", "Quit": "Esci", "Could not change the start at login setting: {error}": "Impossibile cambiare l'avvio all'accesso: {error}"})
CATALOG["de"].update({"Background": "Hintergrund", "Run in background": "Im Hintergrund ausführen", "Closing the window keeps WT-Platoon running with a system tray icon, and the squadron is fetched regularly. On GNOME, the AppIndicator extension is needed to see the icon.": "Beim Schließen des Fensters läuft WT-Platoon mit einem Symbol im Infobereich weiter und ruft die Staffel regelmäßig ab. Unter GNOME wird die AppIndicator-Erweiterung benötigt, um das Symbol zu sehen.", "Start at login": "Beim Anmelden starten", "Starts hidden, in the tray, when you log in.": "Startet beim Anmelden versteckt im Infobereich.", "Fetch every (hours)": "Abrufen alle (Stunden)", "How often the squadron page is requested while the app runs in the background.": "Wie oft die Staffelseite abgefragt wird, solange die App im Hintergrund läuft.", "Show WT-Platoon": "WT-Platoon anzeigen", "Refresh now": "Jetzt aktualisieren", "Quit": "Beenden", "Could not change the start at login setting: {error}": "Autostart konnte nicht geändert werden: {error}"})
CATALOG["ru"].update({"Background": "Фон", "Run in background": "Работать в фоне", "Closing the window keeps WT-Platoon running with a system tray icon, and the squadron is fetched regularly. On GNOME, the AppIndicator extension is needed to see the icon.": "При закрытии окна WT-Platoon продолжает работать со значком в области уведомлений и регулярно загружает данные полка. В GNOME для значка нужно расширение AppIndicator.", "Start at login": "Запускать при входе", "Starts hidden, in the tray, when you log in.": "Запускается скрытым, в области уведомлений, при входе в систему.", "Fetch every (hours)": "Загружать каждые (часы)", "How often the squadron page is requested while the app runs in the background.": "Как часто запрашивается страница полка, пока приложение работает в фоне.", "Show WT-Platoon": "Показать WT-Platoon", "Refresh now": "Обновить сейчас", "Quit": "Выйти", "Could not change the start at login setting: {error}": "Не удалось изменить автозапуск: {error}"})

CATALOG["fr"].update({
    "Without the app open (systemd)":
        "Sans ouvrir l'application (systemd)",
    "Install and enable it for your account":
        "Installer et activer pour votre compte",
    "Or install it for all users":
        "Ou installer pour tous les utilisateurs",
    "Then enable it (only after installing for all users)":
        "Puis l'activer (seulement après une installation pour tous)",
    "Check that it is active":
        "Vérifier qu'il est actif",
    "Disable it":
        "Le désactiver",
})

CATALOG["es"].update({
    "Without the app open (systemd)":
        "Sin abrir la aplicación (systemd)",
    "Install and enable it for your account":
        "Instalarlo y activarlo para tu cuenta",
    "Or install it for all users":
        "O instalarlo para todos los usuarios",
    "Then enable it (only after installing for all users)":
        "Después activarlo (solo tras instalarlo para todos)",
    "Check that it is active":
        "Comprobar que está activo",
    "Disable it":
        "Desactivarlo",
})

CATALOG["it"].update({
    "Without the app open (systemd)":
        "Senza aprire l'app (systemd)",
    "Install and enable it for your account":
        "Installa e attiva per il tuo account",
    "Or install it for all users":
        "Oppure installa per tutti gli utenti",
    "Then enable it (only after installing for all users)":
        "Poi attivalo (solo dopo l'installazione per tutti)",
    "Check that it is active":
        "Verifica che sia attivo",
    "Disable it":
        "Disattivalo",
})

CATALOG["de"].update({
    "Without the app open (systemd)":
        "Ohne geöffnete App (systemd)",
    "Install and enable it for your account":
        "Für dein Konto installieren und aktivieren",
    "Or install it for all users":
        "Oder für alle Benutzer installieren",
    "Then enable it (only after installing for all users)":
        "Dann aktivieren (nur nach Installation für alle)",
    "Check that it is active":
        "Prüfen, ob er aktiv ist",
    "Disable it":
        "Deaktivieren",
})

CATALOG["ru"].update({
    "Without the app open (systemd)":
        "Без открытого приложения (systemd)",
    "Install and enable it for your account":
        "Установить и включить для вашей учётной записи",
    "Or install it for all users":
        "Или установить для всех пользователей",
    "Then enable it (only after installing for all users)":
        "Затем включить (только после установки для всех)",
    "Check that it is active":
        "Проверить, что он включён",
    "Disable it":
        "Отключить",
})

CATALOG["fr"].update({
    "Daily summary":
        "Résumé quotidien",
    "Daily summary sent to Discord.":
        "Résumé quotidien envoyé sur Discord.",
    "Sent automatically once a day when the squadron is fetched, also in the background with “wt-platoon --snapshot”. Needs a webhook URL.":
        "Envoyé automatiquement une fois par jour lors de la récupération de l'escadron, aussi en arrière-plan avec « wt-platoon --snapshot ». Nécessite une URL de webhook.",
    "Webhook URL of the channel that receives the squadron stats. Keep it private. Nothing is sent unless you choose “Send stats to Discord” in the menu or turn on a summary below.":
        "URL du webhook du salon qui reçoit les statistiques de l'escadron. Gardez-la privée. Rien n'est envoyé sauf si vous choisissez « Envoyer les stats sur Discord » dans le menu ou activez un résumé ci-dessous.",
    "A systemd user timer can run “wt-platoon --snapshot” once a day without any window: it records the data of the day and sends the Discord summaries that are turned on above (daily or weekly). To enable it, open a terminal in the source folder and follow the steps below.":
        "Un timer systemd utilisateur peut lancer « wt-platoon --snapshot » une fois par jour sans aucune fenêtre : il enregistre les données du jour et envoie les résumés Discord activés ci-dessus (quotidien ou hebdomadaire). Pour l'activer, ouvrez un terminal dans le dossier des sources et suivez les étapes ci-dessous.",
})

CATALOG["es"].update({
    "Daily summary":
        "Resumen diario",
    "Daily summary sent to Discord.":
        "Resumen diario enviado a Discord.",
    "Sent automatically once a day when the squadron is fetched, also in the background with “wt-platoon --snapshot”. Needs a webhook URL.":
        "Se envía automáticamente una vez al día al obtener el escuadrón, también en segundo plano con «wt-platoon --snapshot». Requiere una URL de webhook.",
    "Webhook URL of the channel that receives the squadron stats. Keep it private. Nothing is sent unless you choose “Send stats to Discord” in the menu or turn on a summary below.":
        "URL del webhook del canal que recibe las estadísticas del escuadrón. Mantenla en privado. No se envía nada salvo que elijas «Enviar estadísticas a Discord» en el menú o actives un resumen aquí abajo.",
    "A systemd user timer can run “wt-platoon --snapshot” once a day without any window: it records the data of the day and sends the Discord summaries that are turned on above (daily or weekly). To enable it, open a terminal in the source folder and follow the steps below.":
        "Un temporizador de usuario de systemd puede ejecutar «wt-platoon --snapshot» una vez al día sin ninguna ventana: registra los datos del día y envía los resúmenes de Discord activados arriba (diario o semanal). Para activarlo, abre un terminal en la carpeta del código fuente y sigue los pasos de abajo.",
})

CATALOG["it"].update({
    "Daily summary":
        "Riepilogo giornaliero",
    "Daily summary sent to Discord.":
        "Riepilogo giornaliero inviato a Discord.",
    "Sent automatically once a day when the squadron is fetched, also in the background with “wt-platoon --snapshot”. Needs a webhook URL.":
        "Inviato automaticamente una volta al giorno quando lo squadrone viene aggiornato, anche in background con «wt-platoon --snapshot». Richiede un URL webhook.",
    "Webhook URL of the channel that receives the squadron stats. Keep it private. Nothing is sent unless you choose “Send stats to Discord” in the menu or turn on a summary below.":
        "URL del webhook del canale che riceve le statistiche dello squadrone. Tienilo riservato. Non viene inviato nulla a meno che tu scelga «Invia statistiche a Discord» nel menu o attivi un riepilogo qui sotto.",
    "A systemd user timer can run “wt-platoon --snapshot” once a day without any window: it records the data of the day and sends the Discord summaries that are turned on above (daily or weekly). To enable it, open a terminal in the source folder and follow the steps below.":
        "Un timer utente di systemd può eseguire «wt-platoon --snapshot» una volta al giorno senza alcuna finestra: registra i dati del giorno e invia i riepiloghi Discord attivati sopra (giornaliero o settimanale). Per attivarlo, apri un terminale nella cartella dei sorgenti e segui i passaggi qui sotto.",
})

CATALOG["de"].update({
    "Daily summary":
        "Tageszusammenfassung",
    "Daily summary sent to Discord.":
        "Tageszusammenfassung an Discord gesendet.",
    "Sent automatically once a day when the squadron is fetched, also in the background with “wt-platoon --snapshot”. Needs a webhook URL.":
        "Wird einmal am Tag automatisch gesendet, wenn die Staffel abgerufen wird, auch im Hintergrund mit „wt-platoon --snapshot“. Benötigt eine Webhook-URL.",
    "Webhook URL of the channel that receives the squadron stats. Keep it private. Nothing is sent unless you choose “Send stats to Discord” in the menu or turn on a summary below.":
        "Webhook-URL des Kanals, der die Staffelstatistik erhält. Halte sie geheim. Es wird nichts gesendet, außer du wählst im Menü „Statistik an Discord senden“ oder aktivierst unten eine Zusammenfassung.",
    "A systemd user timer can run “wt-platoon --snapshot” once a day without any window: it records the data of the day and sends the Discord summaries that are turned on above (daily or weekly). To enable it, open a terminal in the source folder and follow the steps below.":
        "Ein systemd-Benutzertimer kann „wt-platoon --snapshot“ einmal am Tag ganz ohne Fenster ausführen: Er zeichnet die Daten des Tages auf und sendet die oben aktivierten Discord-Zusammenfassungen (täglich oder wöchentlich). Um ihn zu aktivieren, öffne ein Terminal im Quellordner und folge den Schritten unten.",
})

CATALOG["ru"].update({
    "Daily summary":
        "Ежедневная сводка",
    "Daily summary sent to Discord.":
        "Ежедневная сводка отправлена в Discord.",
    "Sent automatically once a day when the squadron is fetched, also in the background with “wt-platoon --snapshot”. Needs a webhook URL.":
        "Отправляется автоматически раз в день при загрузке данных полка, а также в фоне командой «wt-platoon --snapshot». Нужен URL вебхука.",
    "Webhook URL of the channel that receives the squadron stats. Keep it private. Nothing is sent unless you choose “Send stats to Discord” in the menu or turn on a summary below.":
        "URL вебхука канала, который получает статистику эскадрильи. Храните его в тайне. Ничего не отправляется, пока вы не выберете «Отправить статистику в Discord» в меню или не включите сводку ниже.",
    "A systemd user timer can run “wt-platoon --snapshot” once a day without any window: it records the data of the day and sends the Discord summaries that are turned on above (daily or weekly). To enable it, open a terminal in the source folder and follow the steps below.":
        "Пользовательский таймер systemd может раз в день запускать «wt-platoon --snapshot» без окна: он записывает данные за день и отправляет включённые выше сводки Discord (ежедневную или еженедельную). Чтобы включить его, откройте терминал в папке с исходным кодом и выполните шаги ниже.",
})

CATALOG["fr"].update({
    "Check for updates at startup":
        "Vérifier les mises à jour au démarrage",
    "Asks GitHub whether a newer release exists. Nothing is installed automatically.":
        "Demande à GitHub s'il existe une version plus récente. Rien n'est installé automatiquement.",
    "Download":
        "Télécharger",
    "Version {version} is available.":
        "La version {version} est disponible.",
})

CATALOG["es"].update({
    "Check for updates at startup":
        "Buscar actualizaciones al iniciar",
    "Asks GitHub whether a newer release exists. Nothing is installed automatically.":
        "Pregunta a GitHub si hay una versión más reciente. No se instala nada automáticamente.",
    "Download":
        "Descargar",
    "Version {version} is available.":
        "La versión {version} está disponible.",
})

CATALOG["it"].update({
    "Check for updates at startup":
        "Controlla gli aggiornamenti all'avvio",
    "Asks GitHub whether a newer release exists. Nothing is installed automatically.":
        "Chiede a GitHub se esiste una versione più recente. Non viene installato nulla automaticamente.",
    "Download":
        "Scarica",
    "Version {version} is available.":
        "È disponibile la versione {version}.",
})

CATALOG["de"].update({
    "Check for updates at startup":
        "Beim Start nach Updates suchen",
    "Asks GitHub whether a newer release exists. Nothing is installed automatically.":
        "Fragt bei GitHub nach, ob es eine neuere Version gibt. Es wird nichts automatisch installiert.",
    "Download":
        "Herunterladen",
    "Version {version} is available.":
        "Version {version} ist verfügbar.",
})

CATALOG["ru"].update({
    "Check for updates at startup":
        "Проверять обновления при запуске",
    "Asks GitHub whether a newer release exists. Nothing is installed automatically.":
        "Спрашивает у GitHub, есть ли более новая версия. Ничего не устанавливается автоматически.",
    "Download":
        "Скачать",
    "Version {version} is available.":
        "Доступна версия {version}.",
})

CATALOG["fr"].update({
    "Squadron tags": "Tags d’escadrons",
    "Active squadron": "Escadron actif",
    "Public tags used to fetch data from warthunder.com.":
        "Tags publics utilisés pour récupérer les données sur warthunder.com.",
})

CATALOG["es"].update({
    "Squadron tags": "Tags de escuadrón",
    "Active squadron": "Escuadrón activo",
    "Public tags used to fetch data from warthunder.com.":
        "Tags públicos utilizados para obtener datos de warthunder.com.",
})

CATALOG["it"].update({
    "Squadron tags": "Tag degli squadroni",
    "Active squadron": "Squadrone attivo",
    "Public tags used to fetch data from warthunder.com.":
        "Tag pubblici usati per recuperare i dati da warthunder.com.",
})

CATALOG["de"].update({
    "Squadron tags": "Staffel-Tags",
    "Active squadron": "Aktive Staffel",
    "Public tags used to fetch data from warthunder.com.":
        "Öffentliche Tags zum Abrufen der Daten von warthunder.com.",
})

CATALOG["ru"].update({
    "Squadron tags": "Теги эскадрильи",
    "Active squadron": "Активная эскадрилья",
    "Public tags used to fetch data from warthunder.com.":
        "Публичные теги для получения данных с warthunder.com.",
})

CATALOG["fr"].update({
    "No history to export.": "Aucun historique à exporter.",
    "Invalid history backup.": "Sauvegarde d’historique invalide.",
    "Export history": "Exporter l’historique",
    "Import history": "Importer l’historique",
    "History exported: {path}": "Historique exporté : {path}",
    "Could not export history: {error}": "Impossible d’exporter l’historique : {error}",
    "History imported: {count}": "Historique importé : {count}",
    "Could not import history: {error}": "Impossible d’importer l’historique : {error}",
})

CATALOG["es"].update({
    "No history to export.": "No hay historial que exportar.",
    "Invalid history backup.": "Copia de seguridad del historial no válida.",
    "Export history": "Exportar historial",
    "Import history": "Importar historial",
    "History exported: {path}": "Historial exportado: {path}",
    "Could not export history: {error}": "No se pudo exportar el historial: {error}",
    "History imported: {count}": "Historial importado: {count}",
    "Could not import history: {error}": "No se pudo importar el historial: {error}",
})

CATALOG["it"].update({
    "No history to export.": "Nessuna cronologia da esportare.",
    "Invalid history backup.": "Backup della cronologia non valido.",
    "Export history": "Esporta cronologia",
    "Import history": "Importa cronologia",
    "History exported: {path}": "Cronologia esportata: {path}",
    "Could not export history: {error}": "Impossibile esportare la cronologia: {error}",
    "History imported: {count}": "Cronologia importata: {count}",
    "Could not import history: {error}": "Impossibile importare la cronologia: {error}",
})

CATALOG["de"].update({
    "No history to export.": "Keine Historie zu exportieren.",
    "Invalid history backup.": "Ungültige Historie-Sicherung.",
    "Export history": "Historie exportieren",
    "Import history": "Historie importieren",
    "History exported: {path}": "Historie exportiert: {path}",
    "Could not export history: {error}": "Historie konnte nicht exportiert werden: {error}",
    "History imported: {count}": "Historie importiert: {count}",
    "Could not import history: {error}": "Historie konnte nicht importiert werden: {error}",
})

CATALOG["ru"].update({
    "No history to export.": "Нет истории для экспорта.",
    "Invalid history backup.": "Недействительная резервная копия истории.",
    "Export history": "Экспорт истории",
    "Import history": "Импорт истории",
    "History exported: {path}": "История экспортирована: {path}",
    "Could not export history: {error}": "Не удалось экспортировать историю: {error}",
    "History imported: {count}": "История импортирована: {count}",
    "Could not import history: {error}": "Не удалось импортировать историю: {error}",
})

CATALOG["fr"].update({"Refusing to overwrite the history database.":
                      "Refus d’écraser la base d’historique."})
CATALOG["es"].update({"Refusing to overwrite the history database.":
                      "No se puede sobrescribir la base de datos del historial."})
CATALOG["it"].update({"Refusing to overwrite the history database.":
                      "Impossibile sovrascrivere il database della cronologia."})
CATALOG["de"].update({"Refusing to overwrite the history database.":
                      "Die Historie-Datenbank wird nicht überschrieben."})
CATALOG["ru"].update({"Refusing to overwrite the history database.":
                      "Отказ перезаписать базу данных истории."})

CATALOG["fr"].update({
    "Export season report": "Exporter le rapport de saison",
    "Season report exported: {path}": "Rapport de saison exporté : {path}",
    "Could not export season report: {error}":
        "Impossible d’exporter le rapport de saison : {error}",
})
CATALOG["es"].update({
    "Export season report": "Exportar informe de temporada",
    "Season report exported: {path}": "Informe de temporada exportado: {path}",
    "Could not export season report: {error}":
        "No se pudo exportar el informe de temporada: {error}",
})
CATALOG["it"].update({
    "Export season report": "Esporta rapporto della stagione",
    "Season report exported: {path}": "Rapporto della stagione esportato: {path}",
    "Could not export season report: {error}":
        "Impossibile esportare il rapporto della stagione: {error}",
})
CATALOG["de"].update({
    "Export season report": "Saisonbericht exportieren",
    "Season report exported: {path}": "Saisonbericht exportiert: {path}",
    "Could not export season report: {error}":
        "Saisonbericht konnte nicht exportiert werden: {error}",
})
CATALOG["ru"].update({
    "Export season report": "Экспорт отчёта о сезоне",
    "Season report exported: {path}": "Отчёт о сезоне экспортирован: {path}",
    "Could not export season report: {error}":
        "Не удалось экспортировать отчёт о сезоне: {error}",
})

CATALOG["fr"].update({
    "Export season calendar": "Exporter le calendrier de saison",
    "Season calendar exported: {path}": "Calendrier de saison exporté : {path}",
    "Could not export season calendar: {error}":
        "Impossible d’exporter le calendrier de saison : {error}",
})
CATALOG["es"].update({
    "Export season calendar": "Exportar calendario de temporada",
    "Season calendar exported: {path}": "Calendario de temporada exportado: {path}",
    "Could not export season calendar: {error}":
        "No se pudo exportar el calendario de temporada: {error}",
})
CATALOG["it"].update({
    "Export season calendar": "Esporta calendario della stagione",
    "Season calendar exported: {path}": "Calendario della stagione esportato: {path}",
    "Could not export season calendar: {error}":
        "Impossibile esportare il calendario della stagione: {error}",
})
CATALOG["de"].update({
    "Export season calendar": "Saisonkalender exportieren",
    "Season calendar exported: {path}": "Saisonkalender exportiert: {path}",
    "Could not export season calendar: {error}":
        "Saisonkalender konnte nicht exportiert werden: {error}",
})
CATALOG["ru"].update({
    "Export season calendar": "Экспорт календаря сезона",
    "Season calendar exported: {path}": "Календарь сезона экспортирован: {path}",
    "Could not export season calendar: {error}":
        "Не удалось экспортировать календарь сезона: {error}",
})

CATALOG["fr"].update({
    "Recruitment notes": "Notes de recrutement",
    "Private note": "Note privée",
    "Save note": "Enregistrer la note",
    "Note saved.": "Note enregistrée.",
})
CATALOG["es"].update({
    "Recruitment notes": "Notas de reclutamiento",
    "Private note": "Nota privada",
    "Save note": "Guardar nota",
    "Note saved.": "Nota guardada.",
})
CATALOG["it"].update({
    "Recruitment notes": "Note di reclutamento",
    "Private note": "Nota privata",
    "Save note": "Salva nota",
    "Note saved.": "Nota salvata.",
})
CATALOG["de"].update({
    "Recruitment notes": "Rekrutierungsnotizen",
    "Private note": "Private Notiz",
    "Save note": "Notiz speichern",
    "Note saved.": "Notiz gespeichert.",
})
CATALOG["ru"].update({
    "Recruitment notes": "Заметки о вербовке",
    "Private note": "Личная заметка",
    "Save note": "Сохранить заметку",
    "Note saved.": "Заметка сохранена.",
})

CATALOG["fr"].update({
    "Uses public WTVector data for the squadron dashboard, records and calendar. No API key is required; web sources remain the fallback.":
        "Utilise les données publiques WTVector pour le tableau de bord de l’escadron, les records et le calendrier. Aucune clé API n’est requise ; les sources web restent disponibles en secours.",
    "WTVector (optional)": "WTVector (facultatif)",
    "Use WTVector public data": "Utiliser les données publiques WTVector",
    "Dashboard, public records and timestamped SQB sessions.":
        "Tableau de bord, records publics et sessions SQB horodatées.",
    "Clan leaderboard": "Classement des clans",
    "Records": "Records",
    "Battles": "Batailles",
    "Wins": "Victoires",
    "Win rate": "Taux de victoire",
    "From WTVector · updated {date}": "Source WTVector · mis à jour le {date}",
    "Sessions": "Sessions",
    "Could not load WTVector data: {error}":
        "Impossible de charger les données WTVector : {error}",
})
CATALOG["es"].update({
    "Uses public WTVector data for the squadron dashboard, records and calendar. No API key is required; web sources remain the fallback.":
        "Usa datos públicos de WTVector para el panel del escuadrón, los récords y el calendario. No se requiere ninguna clave API; las fuentes web siguen siendo la alternativa.",
    "WTVector (optional)": "WTVector (opcional)",
    "Use WTVector public data": "Usar datos públicos de WTVector",
    "Dashboard, public records and timestamped SQB sessions.":
        "Panel, récords públicos y sesiones de SQB con fecha y hora.",
    "Clan leaderboard": "Clasificación de clanes",
    "Records": "Récords",
    "Battles": "Batallas",
    "Wins": "Victorias",
    "Win rate": "Tasa de victorias",
    "From WTVector · updated {date}": "Fuente WTVector · actualizada el {date}",
    "Sessions": "Sesiones",
    "Could not load WTVector data: {error}":
        "No se pudieron cargar los datos de WTVector: {error}",
})
CATALOG["it"].update({
    "Uses public WTVector data for the squadron dashboard, records and calendar. No API key is required; web sources remain the fallback.":
        "Usa i dati pubblici di WTVector per la dashboard dello squadrone, i record e il calendario. Non serve alcuna chiave API; le fonti web restano disponibili come alternativa.",
    "WTVector (optional)": "WTVector (facoltativo)",
    "Use WTVector public data": "Usa i dati pubblici di WTVector",
    "Dashboard, public records and timestamped SQB sessions.":
        "Dashboard, record pubblici e sessioni SQB con data e ora.",
    "Clan leaderboard": "Classifica delle clan",
    "Records": "Record",
    "Battles": "Battaglie",
    "Wins": "Vittorie",
    "Win rate": "Tasso di vittorie",
    "From WTVector · updated {date}": "Fonte WTVector · aggiornato il {date}",
    "Sessions": "Sessioni",
    "Could not load WTVector data: {error}":
        "Impossibile caricare i dati di WTVector: {error}",
})
CATALOG["de"].update({
    "Uses public WTVector data for the squadron dashboard, records and calendar. No API key is required; web sources remain the fallback.":
        "Verwendet öffentliche WTVector-Daten für das Squadron-Dashboard, Records und den Kalender. Kein API-Schlüssel erforderlich; Webressourcen bleiben als Fallback verfügbar.",
    "WTVector (optional)": "WTVector (optional)",
    "Use WTVector public data": "Öffentliche WTVector-Daten verwenden",
    "Dashboard, public records and timestamped SQB sessions.":
        "Dashboard, öffentliche Records und zeitgestempelte SQB-Sessions.",
    "Clan leaderboard": "Clanklassement",
    "Records": "Records",
    "Battles": "Gefechte",
    "Wins": "Siege",
    "Win rate": "Siegesquote",
    "From WTVector · updated {date}": "Quelle WTVector · aktualisiert am {date}",
    "Sessions": "Sessions",
    "Could not load WTVector data: {error}":
        "WTVector-Daten konnten nicht geladen werden: {error}",
})
CATALOG["ru"].update({
    "Uses public WTVector data for the squadron dashboard, records and calendar. No API key is required; web sources remain the fallback.":
        "Использует открытые данные WTVector для панели эскадрона, рекордов и календаря. Ключ API не требуется; веб-источники остаются запасными.",
    "WTVector (optional)": "WTVector (необязательно)",
    "Use WTVector public data": "Использовать открытые данные WTVector",
    "Dashboard, public records and timestamped SQB sessions.":
        "Панель, открытые рекорды и сеансы SQB с датой и временем.",
    "Clan leaderboard": "Рейтинг кланов",
    "Records": "Рекорды",
    "Battles": "Бои",
    "Wins": "Победы",
    "Win rate": "Процент побед",
    "From WTVector · updated {date}": "Источник WTVector · обновлено {date}",
    "Sessions": "Сеансы",
    "Could not load WTVector data: {error}":
        "Не удалось загрузить данные WTVector: {error}",
})

CATALOG["fr"].update({
    "Could not export CSV: {error}": "Impossible d’exporter le CSV : {error}",
})
CATALOG["es"].update({
    "Could not export CSV: {error}": "No se pudo exportar el CSV: {error}",
})
CATALOG["it"].update({
    "Could not export CSV: {error}": "Impossibile esportare il CSV: {error}",
})
CATALOG["de"].update({
    "Could not export CSV: {error}": "CSV konnte nicht exportiert werden: {error}",
})
CATALOG["ru"].update({
    "Could not export CSV: {error}": "Не удалось экспортировать CSV: {error}",
})
