# csv-data-analyst

Agent analyste de données conversationnel construit avec le SDK Agent de Mistral
(`mistralai-agents`). Il lit un fichier CSV depuis le **Google Drive de
l'utilisateur** (via le connecteur `google_drive_mcp`, en tant qu'utilisateur
de la session) et répond à des questions en langage naturel avec des chiffres
réels tirés des données.

## Outils fixes (aucune exécution de code arbitraire)

L'agent n'a **pas de bac à sable** (`NoSandbox` : pas de shell, pas de fichiers,
pas de réseau). Ses seules capacités sont :

- les outils du connecteur `google_drive_mcp` pour retrouver et télécharger le CSV ;
- cinq outils d'analyse appelés directement par le modèle (`model_access="direct"`) :
  - `load_csv` : charge le contenu CSV téléchargé dans la session ;
  - `list_datasets` : liste les jeux chargés ;
  - `describe_columns` : type, nulls, distincts, min/max par colonne ;
  - `filter_rows` : filtres (eq, ne, lt, le, gt, ge, contains, startswith, endswith, in) ;
  - `aggregate` : agrégats par groupe (count, count_distinct, sum, avg, min, max).

La session conserve le fichier chargé et l'historique de la conversation : les
questions de suivi se posent sans redire le lien.

## Tester localement

```bash
uv sync
uv run pytest
uv run agents info
```

## Déployer (déploiement géré Mistral Cloud)

Le déploiement géré se construit à partir d'un commit poussé de ce dépôt :

```bash
git add mistral-csv-analyst && git commit -m "Add csv-data-analyst agent" && git push
# puis, via les outils MCP Mistral ou la CLI :
# déploiement « csv-data-analyst », hardened (le connecteur tourne en tant
# qu'utilisateur de la session), build_directory=mistral-csv-analyst
```

## Interagir avec l'agent déployé

- **Via Vibe (Vibe Code Web)** : après le déploiement, l'URL
  `https://chat.mistral.ai/managed-agents/csv-data-analyst?source=agents_api&shareContext=<share-context>`
  ouvre une conversation avec l'agent directement dans Vibe.
- **En CLI** : `mistral agents chat csv-data-analyst`.
- **Par programme** :

  ```python
  from mistralai import agents

  agent = agents.Agent.load_from(agent_name="csv-data-analyst")
  session = await agent.start_session()
  state = await session.run("Voici le lien Drive de mon CSV : ... Quelles sont les colonnes ?")
  state = await session.run("Et le total des ventes par région ?")  # même session = mémoire conservée
  ```

- **Mistral Studio** : console « Managed Agents » pour voir l'agent, ses sessions
  et ses traces.
