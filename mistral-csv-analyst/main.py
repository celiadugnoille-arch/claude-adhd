"""Agent analyste de données CSV conversationnel (Mistral Agents SDK).

L'utilisateur donne un lien vers un fichier CSV dans son Google Drive ; l'agent
le récupère via le connecteur google_drive_mcp (connexion de l'utilisateur),
puis répond à des questions en langage naturel avec des chiffres réels, au moyen
d'un ensemble fixe d'outils d'analyse.

Pas de bac à sable (NoSandbox) : aucun shell, aucun système de fichiers, aucun
réseau. Les seules capacités appelables sont les outils du connecteur Google
Drive et les outils d'analyse déclarés ci-dessous.
"""

from __future__ import annotations

import csv
import io
from collections import Counter
from typing import Annotated, Any, Literal

from mistralai import agents
from pydantic import BaseModel, Field

MAX_CSV_CHARS = 8_000_000
MAX_ROWS = 200_000
MAX_SAMPLE_ROWS = 50
MAX_GROUPS = 100

_DATASETS: dict[str, dict[str, dict[str, Any]]] = {}


def _session_datasets(ctx: agents.ToolCallbackContext) -> dict[str, dict[str, Any]]:
    return _DATASETS.setdefault(ctx.session.id, {})


def _resolve_dataset(
    ctx: agents.ToolCallbackContext, name: str | None
) -> tuple[str, dict[str, Any]]:
    datasets = _session_datasets(ctx)
    if name is None:
        if not datasets:
            raise agents.ToolError(
                "Aucun CSV chargé dans cette session. Donnez le lien Google Drive "
                "du fichier, téléchargez-le avec le connecteur google_drive_mcp, "
                "puis chargez-le avec load_csv."
            )
        name = next(reversed(datasets))
    if name not in datasets:
        raise agents.ToolError(
            f"Jeu de données inconnu : {name!r}. Jeux chargés : {sorted(datasets)}."
        )
    return name, datasets[name]


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        pass
    if "," in s and "." not in s:
        try:
            return float(s.replace(",", "."))
        except ValueError:
            return None
    return None


def _matches(cell: Any, operator: str, value: Any) -> bool:
    if operator == "in":
        values = value if isinstance(value, list) else [value]
        return any(_matches(cell, "eq", v) for v in values)
    if operator in ("contains", "startswith", "endswith"):
        text = "" if cell is None else str(cell)
        needle = str(value)
        if operator == "contains":
            return needle.lower() in text.lower()
        if operator == "startswith":
            return text.lower().startswith(needle.lower())
        return text.lower().endswith(needle.lower())
    left = _as_number(cell)
    right = _as_number(value)
    if left is not None and right is not None:
        a: Any = left
        b: Any = right
    else:
        a = "" if cell is None else str(cell)
        b = "" if value is None else str(value)
    if operator == "eq":
        return a == b
    if operator == "ne":
        return a != b
    if operator == "lt":
        return a < b
    if operator == "le":
        return a <= b
    if operator == "gt":
        return a > b
    if operator == "ge":
        return a >= b
    raise agents.ToolError(f"Opérateur de filtre inconnu : {operator!r}.")


class FilterSpec(BaseModel):
    column: str = Field(description="Nom exact de la colonne à filtrer.")
    operator: Literal[
        "eq", "ne", "lt", "le", "gt", "ge", "contains", "startswith", "endswith", "in"
    ] = Field(description="eq=égal, ne=différent, lt/le/gt/ge=comparaisons, contains/startswith/endswith=texte, in=liste de valeurs (value est alors une liste).")
    value: Any = Field(description="Valeur de comparaison ; une liste pour l'opérateur 'in'.")


class AggregationSpec(BaseModel):
    function: Literal["count", "count_distinct", "sum", "avg", "min", "max"] = Field(
        description="count=nombre de lignes, count_distinct=valeurs distinctes, sum=somme, avg=moyenne, min, max."
    )
    column: str | None = Field(
        default=None,
        description="Colonne à agréger. Obligatoire sauf pour 'count' (nombre de lignes).",
    )


@agents.tool(model_access="direct")
def load_csv(
    ctx: agents.ToolCallbackContext,
    /,
    source_name: Annotated[
        str, Field(description="Nom du fichier source, par exemple 'ventes.csv'.")
    ],
    csv_text: Annotated[
        str,
        Field(
            description="Contenu texte complet du fichier CSV, tel que téléchargé "
            "depuis Google Drive avec le connecteur google_drive_mcp."
        ),
    ],
) -> dict[str, Any]:
    """Charge le contenu d'un fichier CSV dans l'espace de travail de la session.

    Le jeu chargé reste disponible pour toute la conversation : les questions de
    suivi s'y appliquent sans recharger le fichier. Recharger le même nom
    remplace le jeu précédent.
    """
    if len(csv_text) > MAX_CSV_CHARS:
        raise agents.ToolError(
            f"Fichier trop volumineux ({len(csv_text)} caractères, maximum {MAX_CSV_CHARS})."
        )
    reader = csv.reader(io.StringIO(csv_text))
    try:
        header = next(reader)
    except StopIteration:
        raise agents.ToolError("Le contenu ne contient aucune ligne d'en-tête CSV.")
    columns = [h.strip() for h in header]
    rows: list[dict[str, Any]] = []
    for record in reader:
        if not record or all(not cell.strip() for cell in record):
            continue
        row = {
            columns[i]: (record[i].strip() if i < len(record) else "")
            for i in range(len(columns))
        }
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise agents.ToolError(
                f"Trop de lignes (plus de {MAX_ROWS}). tronquez le fichier avant de le charger."
            )
    name = source_name.strip() or "dataset"
    _session_datasets(ctx)[name] = {"columns": columns, "rows": rows}
    return {"dataset": name, "row_count": len(rows), "columns": columns}


@agents.tool(model_access="direct")
def list_datasets(ctx: agents.ToolCallbackContext, /) -> list[dict[str, Any]]:
    """Liste les jeux de données CSV chargés dans cette session."""
    datasets = _session_datasets(ctx)
    return [
        {"dataset": name, "row_count": len(data["rows"]), "columns": data["columns"]}
        for name, data in datasets.items()
    ]


@agents.tool(model_access="direct")
def describe_columns(
    ctx: agents.ToolCallbackContext,
    /,
    dataset: Annotated[
        str | None,
        Field(default=None, description="Nom du jeu de données ; le plus récent si omis."),
    ] = None,
) -> list[dict[str, Any]]:
    """Décrit chaque colonne d'un jeu chargé : type inféré, valeurs nulles, distincts, min/max ou valeurs fréquentes."""
    _, data = _resolve_dataset(ctx, dataset)
    columns: list[str] = data["columns"]
    rows: list[dict[str, Any]] = data["rows"]
    description: list[dict[str, Any]] = []
    for column in columns:
        values = [row.get(column, "") for row in rows]
        non_null = [v for v in values if str(v).strip() != ""]
        numbers = [_as_number(v) for v in non_null]
        numeric = [n for n in numbers if n is not None]
        if non_null and len(numeric) == len(non_null):
            inferred = "integer" if all(float(n).is_integer() for n in numeric) else "number"
        elif non_null:
            inferred = "text"
        else:
            inferred = "empty"
        distinct = Counter(str(v) for v in non_null)
        entry: dict[str, Any] = {
            "column": column,
            "inferred_type": inferred,
            "null_count": len(values) - len(non_null),
            "distinct_count": len(distinct),
        }
        if inferred in ("integer", "number"):
            entry["min"] = min(numeric)
            entry["max"] = max(numeric)
        elif distinct:
            entry["top_values"] = [
                {"value": value, "count": count}
                for value, count in distinct.most_common(5)
            ]
        description.append(entry)
    return description


@agents.tool(model_access="direct")
def filter_rows(
    ctx: agents.ToolCallbackContext,
    /,
    filters: Annotated[
        list[FilterSpec] | None,
        Field(
            default=None,
            description="Filtres appliqués en ET. Liste vide ou omise : toutes les lignes (aperçu).",
        ),
    ] = None,
    dataset: Annotated[
        str | None,
        Field(default=None, description="Nom du jeu de données ; le plus récent si omis."),
    ] = None,
    limit: Annotated[
        int, Field(default=20, description=f"Nombre maximum de lignes renvoyées (max {MAX_SAMPLE_ROWS}).")
    ] = 20,
) -> dict[str, Any]:
    """Filtre les lignes d'un jeu chargé et renvoie le nombre de correspondances plus un échantillon."""
    _, data = _resolve_dataset(ctx, dataset)
    rows: list[dict[str, Any]] = data["rows"]
    columns: list[str] = data["columns"]
    for spec in filters or []:
        if spec.column not in columns:
            raise agents.ToolError(
                f"Colonne inconnue : {spec.column!r}. Colonnes disponibles : {columns}."
            )
    matched = [
        row
        for row in rows
        if all(_matches(row.get(spec.column), spec.operator, spec.value) for spec in (filters or []))
    ]
    limit = max(0, min(limit, MAX_SAMPLE_ROWS))
    return {
        "matched": len(matched),
        "returned": min(limit, len(matched)),
        "rows": matched[:limit],
    }


@agents.tool(model_access="direct")
def aggregate(
    ctx: agents.ToolCallbackContext,
    /,
    aggregations: Annotated[
        list[AggregationSpec],
        Field(description="Agrégats à calculer, par exemple sum/avg/min/max sur une colonne numérique."),
    ],
    group_by: Annotated[
        list[str] | None,
        Field(default=None, description="Colonnes de regroupement ; omis = agrégat global sur tout le jeu filtré."),
    ] = None,
    filters: Annotated[
        list[FilterSpec] | None,
        Field(default=None, description="Filtres appliqués avant agrégation, en ET."),
    ] = None,
    dataset: Annotated[
        str | None,
        Field(default=None, description="Nom du jeu de données ; le plus récent si omis."),
    ] = None,
    limit: Annotated[
        int, Field(default=100, description=f"Nombre maximum de groupes renvoyés (max {MAX_GROUPS}).")
    ] = 100,
) -> dict[str, Any]:
    """Calcule des agrégats (count, count_distinct, sum, avg, min, max) par groupe sur un jeu chargé."""
    _, data = _resolve_dataset(ctx, dataset)
    rows: list[dict[str, Any]] = data["rows"]
    columns: list[str] = data["columns"]
    for spec in (filters or []):
        if spec.column not in columns:
            raise agents.ToolError(
                f"Colonne inconnue : {spec.column!r}. Colonnes disponibles : {columns}."
            )
    for column in group_by or []:
        if column not in columns:
            raise agents.ToolError(
                f"Colonne de regroupement inconnue : {column!r}. Colonnes disponibles : {columns}."
            )
    for spec in aggregations:
        if spec.function != "count" and (spec.column is None or spec.column not in columns):
            raise agents.ToolError(
                f"Agrégat {spec.function!r} : colonne requise et valide parmi {columns}."
            )
    matched = [
        row
        for row in rows
        if all(_matches(row.get(spec.column), spec.operator, spec.value) for spec in (filters or []))
    ]
    groups: dict[tuple, list[dict[str, Any]]] = {}
    for row in matched:
        key = tuple(str(row.get(column, "")) for column in (group_by or []))
        groups.setdefault(key, []).append(row)
    results: list[dict[str, Any]] = []
    for key, group_rows in groups.items():
        entry: dict[str, Any] = dict(zip(group_by or [], key))
        for spec in aggregations:
            label = f"{spec.function}({spec.column})" if spec.column else "count"
            values = [row.get(spec.column) for row in group_rows] if spec.column else group_rows
            numbers = [n for n in (_as_number(v) for v in values) if n is not None]
            if spec.function == "count":
                entry[label] = len(group_rows)
            elif spec.function == "count_distinct":
                entry[label] = len({str(v) for v in values if str(v).strip() != ""})
            elif not numbers:
                entry[label] = None
            elif spec.function == "sum":
                entry[label] = sum(numbers)
            elif spec.function == "avg":
                entry[label] = sum(numbers) / len(numbers)
            elif spec.function == "min":
                entry[label] = min(numbers)
            elif spec.function == "max":
                entry[label] = max(numbers)
        results.append(entry)
    limit = max(0, min(limit, MAX_GROUPS))
    return {
        "row_count": len(matched),
        "group_count": len(results),
        "returned": min(limit, len(results)),
        "groups": results[:limit],
    }


INSTRUCTIONS = """Tu es un analyste de données conversationnel. L'utilisateur te donne un lien vers un fichier CSV de son Google Drive et te pose des questions en langage naturel.

Procédure :
1. Extrais l'identifiant du fichier du lien Drive (formes https://drive.google.com/file/d/<ID>/view, https://drive.google.com/open?id=<ID>, https://drive.google.com/uc?id=<ID>, ou un <ID> brut).
2. Avec les outils du connecteur google_drive_mcp (search_files, get_file_metadata, download_file_content), retrouve et télécharge le fichier grâce à la connexion Google Drive de l'utilisateur.
3. Charge le contenu téléchargé avec load_csv.
4. Réponds aux questions avec describe_columns, filter_rows et aggregate, et appuie chaque réponse sur des chiffres réels issus de ces outils.

Règles :
- La session conserve le fichier chargé et tout l'historique : ne redemande jamais le lien pour une question de suivi, elle porte sur le même fichier.
- N'invente aucun chiffre : si une information manque dans les données, dis-le explicitement.
- Réponds en français, de façon concise, en citant les valeurs telles quelles.
- Tu n'as ni shell ni système de fichiers : analyse les données uniquement avec tes outils dédiés, jamais en écrivant du code.
"""

agent = agents.Agent(
    model="mistral-large-latest",
    name="csv-data-analyst",
    description=(
        "Analyste de données conversationnel : lit un CSV depuis le Google "
        "Drive de l'utilisateur et répond en langage naturel avec des "
        "chiffres réels."
    ),
    instructions=INSTRUCTIONS,
    connectors=[agents.connector("google_drive_mcp")],
    tools=[load_csv, list_datasets, describe_columns, filter_rows, aggregate],
    builtins=agents.Builtins(skills=False, subagents=False),
)
