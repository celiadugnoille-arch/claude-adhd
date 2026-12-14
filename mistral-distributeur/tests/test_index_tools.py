from main import find_document, list_documents, load_index

INDEX = """# Index des documents

| Document | Lien Drive |
|---|---|
| README.md | https://drive.google.com/file/d/AAA/view |
| scripts/lib/store.mjs | https://drive.google.com/file/d/BBB/view |
| INDEX-documents.md | https://drive.google.com/file/d/CCC/view |
"""


def test_load_find_list():
    loaded = load_index(INDEX)
    assert loaded["document_count"] == 3

    assert len(list_documents()) == 3

    hits = find_document("store.mjs")
    assert len(hits) == 1
    assert hits[0]["link"] == "https://drive.google.com/file/d/BBB/view"

    assert len(find_document("INDEX")) == 1
    assert find_document("inexistant") == []


def test_empty_index_rejected():
    import pytest
    from mistralai import agents

    with pytest.raises(agents.ToolError):
        load_index("pas un index")
