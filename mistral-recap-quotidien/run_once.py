"""Exécute le workflow recap-quotidien une fois et attend le résultat.

Usage (avec un worker local actif, voir README) :
    uv run python run_once.py

La clé API se lit dans MISTRAL_API_KEY (environnement ou fichier .env).
"""

import asyncio
import os

from mistralai.client import Mistral


async def main() -> None:
    api_key = os.environ.get("MISTRAL_API_KEY")
    if not api_key:
        raise SystemExit("MISTRAL_API_KEY manquant (environnement ou .env)")
    async with Mistral(api_key=api_key) as client:
        execution = await client.workflows.execute_workflow(
            workflow_identifier="recap-quotidien",
            input={},
            wait_for_result=True,
        )
    print(execution.model_dump_json(indent=2))


if __name__ == "__main__":
    asyncio.run(main())
