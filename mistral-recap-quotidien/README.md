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

Le workflow n'est pas `on_behalf_of`. Le déploiement managé Studio (`recap-quotidien`) est hardened :
son worker s'exécute sous une identité de service sans consommateur « user », donc les credentials
OAuth personnelles ne sont pas résolubles (`404 No consumer found when listing credentials for type
user`). Les credentials OAuth partagées (workspace/organisation) de ces connecteurs globaux ne pouvant
pas être créées via l'API, le run automatisé passe par un **worker auto-hébergé** exécuté avec la clé
API d'un utilisateur : les credentials `user` de cet utilisateur sont alors utilisées.

Lecture seule sur GitHub, Gmail et Calendar ; écriture uniquement dans la page Notion cible.

## Développement local

```bash
uv sync
uv run pytest
```

## Exécution quotidienne (worker auto-hébergé + cron)

1. Créer une clé API utilisateur dans la console Mistral (workspace `Default Workspace`) et la
   mettre dans `.env` : `MISTRAL_API_KEY=...`
2. Démarrer le worker (il s'enregistre comme déploiement `recap-quotidien-local`) :

   ```bash
   DEPLOYMENT_NAME=recap-quotidien-local uv run python main.py
   ```

   Le laisser tourner en arrière-plan (launchd, `nohup`, tmux...).
3. Planifier le déclenchement à 8h00 Europe/Paris, par exemple avec cron :

   ```cron
   0 8 * * * cd /chemin/vers/mistral-recap-quotidien && uv run python run_once.py >> /tmp/recap.log 2>&1
   ```

   `run_once.py` appelle `POST /v1/workflows/recap-quotidien/execute` et attend le résultat.

## Déploiement managé (Studio)

Le déploiement managé `recap-quotidien` existe dans Studio (bouton « Start workflow » pour un run
manuel), mais ses runs échouent tant que des credentials connecteur partagées workspace/organisation
ne sont pas disponibles pour l'identité du worker hardened.
