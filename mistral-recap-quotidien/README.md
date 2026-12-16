# recap-quotidien

Workflow Mistral « recap-quotidien » : point quotidien sur les projets, agents et tâches,
à partir de GitHub (issues/PRs/commits du repo `claude-adhd`), Notion, Gmail et Google Calendar.

## Entrée

```json
{
  "github_owner": "celiadugnoille-arch",
  "github_repo": "claude-adhd",
  "lookback_days": 1,
  "notion_page_id": null
}
```

- `notion_page_id` : page Notion parent où archiver le récap (page enfant créée par run).
  Laisser `null` pour ne rien archiver.

## Sortie

```json
{
  "digest": "# Recap du ... (markdown)",
  "generated_at": "2026-01-01T07:00:00+00:00",
  "source_status": {"github": "ok", "notion": "ok", "gmail": "ok", "calendar": "ok", "archive": "..."}
}
```

## Identité et credentials

Le workflow n'est pas `on_behalf_of` : les runs planifiés (schedule) n'ont pas d'utilisateur.
Les connecteurs (`github_app`, `notion`, `gmail`, `google_calendar`) s'exécutent donc comme le
déploiement et nécessitent des **credentials partagés (workspace ou organisation)** dans Studio.

Lecture seule sur GitHub, Gmail et Calendar ; écriture uniquement dans la page Notion cible.

## Développement local

```bash
uv sync
uv run pytest
```

## Déploiement

Déploiement managé `recap-quotidien` depuis ce répertoire (`build_directory`), `Dockerfile` à la
racine du répertoire. Le schedule quotidien (8h00 Europe/Paris) est créé via
`create_workflow_schedule` une fois le run manuel validé.
