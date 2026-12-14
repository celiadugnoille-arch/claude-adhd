# le-distributeur

Agent « le distributeur » (SDK Agent de Mistral) : il garde en mémoire où se
trouve chaque document du dossier Google Drive `claude-adhd` (via
`INDEX-documents.md`) et fournit le lien Drive de distribution.

Outils fixes (`model_access="direct"`, `NoSandbox`) : `load_index`,
`find_document`, `list_documents`, plus le connecteur `google_drive_mcp`.

Distribution : les agents déployés lisent les documents via leur propre
connecteur Drive (lien fourni par le distributeur). **Aucun partage public** :
jamais de fichier rendu accessible à tout le monde ; partage uniquement à des
utilisateurs nommés, avec confirmation explicite.

## Tester

```bash
uv sync
uv run pytest
uv run agents info
```

## Déployer (déploiement géré Mistral Cloud, hardened)

Le déploiement se construit from a pushed commit of this repo
(`build_directory=mistral-distributeur`).

## Interagir

- Vibe : `https://chat.mistral.ai/managed-agents/le-distributeur?source=agents_api&shareContext=<share-context>`
- CLI : `mistral agents chat le-distributeur`
- Python : `agents.Agent.load_from(agent_name="le-distributeur")` + `start_session()`
