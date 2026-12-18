"""Point d'entrée du worker : découvre les workflows du package `recap` et les sert."""

import asyncio

import mistralai.workflows as workflows


async def main() -> None:
    workflow_classes = workflows.discover_all_workflows_in_package("recap")
    await workflows.run_worker(workflow_classes)


if __name__ == "__main__":
    asyncio.run(main())
