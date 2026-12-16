"""Workflow « recap-quotidien » (Mistral Workflows SDK).

Point quotidien sur les projets, agents et tâches de Célia, à partir de :
- GitHub (issues, PRs, commits récents du repo claude-adhd),
- Notion (résultats de recherche « projets » et « tâches »),
- Gmail (threads récents) et Google Calendar (événements du jour).

Lecture seule sur GitHub, Gmail et Calendar. Si `notion_page_id` est fourni,
le récap est archivé comme page enfant dans Notion.

Le workflow n'est PAS on_behalf_of : un run planifié n'a pas d'utilisateur.
Les connecteurs s'exécutent donc comme le déploiement et utilisent les
credentials partagés (workspace/organisation) des connecteurs.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, Field

import mistralai.workflows as workflows
from mistralai.workflows import Depends
from mistralai.workflows.client import get_mistral_client
from mistralai.workflows.plugins.mistralai.connectors import (
    ConnectorClient,
    connector,
    uses_connectors,
)

github_slot = connector("github_app")
notion_slot = connector("notion")
gmail_slot = connector("gmail")
calendar_slot = connector("google_calendar")

DIGEST_MODEL = "mistral-large-latest"


class RecapInput(BaseModel):
    github_owner: str = "celiadugnoille-arch"
    github_repo: str = "claude-adhd"
    lookback_days: int = Field(default=1, ge=1, le=30)
    notion_page_id: str | None = None


class RecapOutput(BaseModel):
    digest: str
    generated_at: str
    source_status: dict[str, str]


def extract_tool_text(result: Any) -> str:
    """Extrait le texte d'un résultat d'outil MCP (content texte, JSON, ou brut)."""
    if result is None:
        return ""
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        content = result.get("content")
        if isinstance(content, list):
            parts = [
                block.get("text", "") if isinstance(block, dict) and block.get("type") == "text" else block
                for block in content
            ]
            parts = [p for p in parts if isinstance(p, str) and p]
            if parts:
                return "\n".join(parts)
        for key in ("result", "data", "output"):
            if key in result:
                return extract_tool_text(result[key])
        return json.dumps(result, ensure_ascii=False, default=str)
    if isinstance(result, list):
        return "\n".join(extract_tool_text(item) for item in result)
    return str(result)


def parse_json_payload(text: str) -> Any:
    """Parse un JSON éventuellement entouré de balises markdown ```."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        end = -1 if (lines and lines[-1].strip().startswith("```")) else None
        cleaned = "\n".join(lines[1:end])
    try:
        return json.loads(cleaned)
    except (json.JSONDecodeError, ValueError):
        return None


def summarize_records(payload: Any, limit: int, fields: list[str]) -> list[dict[str, Any]]:
    """Projette `fields` sur les `limit` premiers éléments d'une liste (clés usuelles)."""
    if isinstance(payload, dict):
        for key in ("items", "results", "issues", "pullRequests", "commits", "threads", "events", "pages"):
            if isinstance(payload.get(key), list):
                payload = payload[key]
                break
    if not isinstance(payload, list):
        payload = [payload] if payload else []
    out: list[dict[str, Any]] = []
    for item in payload[:limit]:
        if isinstance(item, dict):
            summary = {k: item.get(k) for k in fields if k in item}
            title = item.get("title") or item.get("name") or item.get("subject")
            if title is not None and "title" not in summary:
                summary["title"] = title
            out.append(summary)
        else:
            out.append({"value": str(item)[:200]})
    return out


def build_digest_prompt(payload: dict[str, Any]) -> str:
    """Construit le prompt de rédaction du récap (déterministe, testable)."""
    data = json.dumps(payload, ensure_ascii=False, default=str, indent=2)
    return f"""Tu es l'assistant de Célia. Rédige son récap quotidien en français, en markdown, à partir UNIQUEMENT des données ci-dessous (JSON).

Règles strictes :
- Aucun fait inventé : si une source est vide ou en erreur, écris « aucune donnée » pour la section concernée.
- Structure exacte attendue :
  # Recap du <date du jour>
  ## Projets (GitHub + Notion)
  ## Agents
  ## Tâches en attente ou bloquées
  ## Aujourd'hui (mails récents et événements du calendrier)
  ## Prochaines actions suggérées
- Reste concis : puces courtes, titres exacts des issues/PRs/tâches avec leur lien quand disponible.
- Ne mentionne aucune donnée sensible (pas de contenu de mail privé au-delà de l'expéditeur et l'objet).

Données :
{data}
"""


def _since_iso(lookback_days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=lookback_days)).isoformat()


def _today_bounds() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    return start.isoformat(), end.isoformat()


@workflows.activity(name="fetch-github-activity")
async def fetch_github_activity(
    owner: str,
    repo: str,
    lookback_days: int,
    github: ConnectorClient = Depends(github_slot),
) -> dict[str, Any]:
    data: dict[str, Any] = {"issues": [], "pull_requests": [], "commits": []}
    try:
        since = _since_iso(lookback_days)
        issues_raw = await github.call_tool(
            "list_issues", {"owner": owner, "repo": repo, "state": "OPEN", "since": since, "perPage": 20}
        )
        data["issues"] = summarize_records(
            parse_json_payload(extract_tool_text(issues_raw)), 20, ["number", "title", "html_url", "labels", "updated_at"]
        )
        prs_raw = await github.call_tool(
            "list_pull_requests", {"owner": owner, "repo": repo, "state": "open", "perPage": 20, "sort": "updated"}
        )
        data["pull_requests"] = summarize_records(
            parse_json_payload(extract_tool_text(prs_raw)), 20, ["number", "title", "html_url", "updated_at", "headRefName"]
        )
        commits_raw = await github.call_tool(
            "list_commits", {"owner": owner, "repo": repo, "since": since, "perPage": 15}
        )
        data["commits"] = summarize_records(
            parse_json_payload(extract_tool_text(commits_raw)), 15, ["sha", "message", "author", "date"]
        )
        return {"status": "ok", "data": data}
    except Exception as exc:
        return {"status": f"erreur: {exc}", "data": data}


@workflows.activity(name="fetch-notion-activity")
async def fetch_notion_activity(
    notion: ConnectorClient = Depends(notion_slot),
) -> dict[str, Any]:
    data: dict[str, Any] = {"projets": [], "taches": []}
    try:
        for query, key in (("projets", "projets"), ("tâches", "taches")):
            raw = await notion.call_tool("notion-search", {"query": query, "page_size": 8})
            data[key] = summarize_records(
                parse_json_payload(extract_tool_text(raw)), 8, ["title", "url", "object", "last_edited_time"]
            )
        return {"status": "ok", "data": data}
    except Exception as exc:
        return {"status": f"erreur: {exc}", "data": data}


@workflows.activity(name="fetch-mail-calendar-activity")
async def fetch_mail_calendar_activity(
    lookback_days: int,
    gmail: ConnectorClient = Depends(gmail_slot),
    calendar: ConnectorClient = Depends(calendar_slot),
) -> dict[str, Any]:
    data: dict[str, Any] = {"threads": [], "events": []}
    status: dict[str, str] = {}
    try:
        threads_raw = await gmail.call_tool(
            "search_threads", {"query": f"newer_than:{lookback_days}d", "pageSize": 10}
        )
        data["threads"] = summarize_records(
            parse_json_payload(extract_tool_text(threads_raw)), 10, ["id", "subject", "from", "date", "snippet"]
        )
        status["gmail"] = "ok"
    except Exception as exc:
        status["gmail"] = f"erreur: {exc}"
    try:
        start, end = _today_bounds()
        events_raw = await calendar.call_tool(
            "list_events",
            {"calendarId": "primary", "startTime": start, "endTime": end, "pageSize": 20, "timeZone": "Europe/Paris"},
        )
        data["events"] = summarize_records(
            parse_json_payload(extract_tool_text(events_raw)), 20, ["summary", "start", "end", "htmlLink"]
        )
        status["calendar"] = "ok"
    except Exception as exc:
        status["calendar"] = f"erreur: {exc}"
    return {"status": status, "data": data}


@workflows.activity(name="compose-digest")
async def compose_digest(payload: dict[str, Any]) -> dict[str, str]:
    client = get_mistral_client()
    response = await client.chat.complete_async(
        model=DIGEST_MODEL,
        messages=[
            {"role": "system", "content": "Tu rédiges un récap quotidien factuel, concis et en français."},
            {"role": "user", "content": build_digest_prompt(payload)},
        ],
    )
    digest = response.choices[0].message.content or ""
    return {"digest": digest, "generated_at": datetime.now(timezone.utc).isoformat()}


@workflows.activity(name="archive-digest")
async def archive_digest(
    notion_page_id: str | None,
    digest: str,
    generated_at: str,
    notion: ConnectorClient = Depends(notion_slot),
) -> str:
    if not notion_page_id:
        return "non archivée (notion_page_id absent)"
    await notion.call_tool(
        "notion-create-pages",
        {
            "parent": {"page_id": notion_page_id},
            "pages": [
                {
                    "properties": {"title": f"Recap — {generated_at[:10]}"},
                    "content": digest,
                }
            ],
        },
    )
    return f"archivée dans Notion (page {notion_page_id})"


@workflows.workflow.define(name="recap-quotidien")
@uses_connectors(github_slot, notion_slot, gmail_slot, calendar_slot)
class RecapQuotidienWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, input: RecapInput) -> RecapOutput:
        github = await fetch_github_activity(input.github_owner, input.github_repo, input.lookback_days)
        notion = await fetch_notion_activity()
        mail_calendar = await fetch_mail_calendar_activity(input.lookback_days)
        payload = {
            "lookback_days": input.lookback_days,
            "github": github,
            "notion": notion,
            "mail_calendar": mail_calendar,
        }
        composed = await compose_digest(payload)
        archive_status = await archive_digest(input.notion_page_id, composed["digest"], composed["generated_at"])
        return RecapOutput(
            digest=composed["digest"],
            generated_at=composed["generated_at"],
            source_status={
                "github": github["status"],
                "notion": notion["status"],
                "gmail": mail_calendar["status"].get("gmail", "inconnu"),
                "calendar": mail_calendar["status"].get("calendar", "inconnu"),
                "archive": archive_status,
            },
        )
