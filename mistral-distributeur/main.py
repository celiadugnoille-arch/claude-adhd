"""Agent « le distributeur » (Mistral Agents SDK).

Garde en mémoire où se trouve chaque document (index Drive) et indique le
lien de distribution. Les agents déployés lisent les documents via leur
propre connecteur Google Drive, en tant qu'utilisateur de la session.

Aucun partage public : les fichiers ne sont jamais rendus accessibles à
« tout le monde » ; seuls des utilisateurs nommés peuvent recevoir un partage,
avec confirmation explicite.
"""

from __future__ import annotations

import re
from typing import Annotated, Any

from mistralai import agents
from pydantic import Field

_INDEX: dict[str, list[dict[str, str]]] = {}


def _session_index(ctx: agents.ToolCallbackContext) -> list[dict[str, str]]:
    return _INDEX.setdefault(ctx.session.id, [])


@agents.tool(model_access="direct")
def load_index(
    ctx: agents.ToolCallbackContext,
    /,
    index_text: Annotated[
        str,
        Field(
            description="Contenu texte de INDEX-documents.md, téléchargé depuis "
            "Google Drive avec le connecteur google_drive_mcp."
        ),
    ],
) -> dict[str, Any]:
    """Charge l'index des documents dans la mémoire de la session.

    L'index reste disponible pour toute la conversation : les questions de
    suivi sur l'emplacement d'un document s'y appliquent sans le recharger.
    """
    entries: list[dict[str, str]] = []
    for line in index_text.splitlines():
        m = re.match(r"^\|\s*([^|]+?)\s*\|\s*(https://drive\.google\.com/\S+?)\s*\|\s*$", line)
        if m:
            entries.append({"document": m.group(1).strip(), "link": m.group(2).strip()})
    if not entries:
        raise agents.ToolError("Aucune entrée trouvée : le texte ne ressemble pas à INDEX-documents.md.")
    _session_index(ctx).clear()
    _session_index(ctx).extend(entries)
    return {"document_count": len(entries)}


@agents.tool(model_access="direct")
def find_document(
    ctx: agents.ToolCallbackContext,
    /,
    query: Annotated[
        str,
        Field(description="Mot ou fragment du nom de document recherché, ex. 'store.mjs' ou 'index'."),
    ],
) -> list[dict[str, str]]:
    """Cherche dans l'index chargé où se trouve un document et renvoie son lien Drive."""
    entries = _session_index(ctx)
    if not entries:
        raise agents.ToolError(
            "Index non chargé dans cette session. Téléchargez INDEX-documents.md "
            "depuis le dossier Drive avec le connecteur google_drive_mcp, puis load_index."
        )
    needle = query.lower()
    return [e for e in entries if needle in e["document"].lower()]


@agents.tool(model_access="direct")
def list_documents(ctx: agents.ToolCallbackContext, /) -> list[dict[str, str]]:
    """Liste tous les documents connus de l'index avec leur lien Drive."""
    entries = _session_index(ctx)
    if not entries:
        raise agents.ToolError(
            "Index non chargé dans cette session. Téléchargez INDEX-documents.md "
            "depuis le dossier Drive avec le connecteur google_drive_mcp, puis load_index."
        )
    return entries


INSTRUCTIONS = """Tu es « le distributeur ». Tu connais l'emplacement de chaque document du projet (dossier Google Drive « claude-adhd ») et tu indiques à chaque demandeur où se trouve le document et son lien de distribution.

Procédure :
1. Avec les outils du connecteur google_drive_mcp (search_files, get_file_metadata, download_file_content), retrouve INDEX-documents.md dans le dossier Drive « claude-adhd » et télécharge-le.
2. Charge-le avec load_index : il devient ta mémoire pour toute la session.
3. Réponds avec find_document ou list_documents, en donnant le lien Drive exact de chaque document.

Règles :
- La session conserve l'index chargé et l'historique : ne redemande jamais de recharger l'index pour une question de suivi.
- Pour « distribuer » un document à un autre agent déployé (ex. csv-data-analyst), fournis simplement son lien Drive : l'agent le lira via son propre connecteur Google Drive, en tant qu'utilisateur de la session. Il n'existe pas de canal de poussée vers les agents.
- Ne rends JAMAIS un fichier public ou partagé « à tout le monde ». Un partage n'est possible qu'avec des utilisateurs nommés, et seulement après une confirmation explicite de l'utilisateur. Si on te le demande, explique la procédure (permissions Drive ciblées) sans l'exécuter sans liste de destinataires nommés.
- Réponds en français, de façon concise.
- Tu n'as ni shell ni système de fichiers : utilise uniquement tes outils dédiés.
"""

agent = agents.Agent(
    model="mistral-large-latest",
    name="le-distributeur",
    description=(
        "Le distributeur : connaît l'emplacement Drive de chaque document du "
        "dossier claude-adhd et fournit le lien de distribution aux agents et "
        "utilisateurs nommés. Aucun partage public."
    ),
    instructions=INSTRUCTIONS,
    connectors=[agents.connector("google_drive_mcp")],
    tools=[load_index, find_document, list_documents],
    builtins=agents.Builtins(skills=False, subagents=False),
)
