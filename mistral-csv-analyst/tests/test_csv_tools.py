import main
from main import AggregationSpec, FilterSpec, aggregate, describe_columns, filter_rows, list_datasets, load_csv

CSV = """region,produit,quantite,prix
Nord,A,10,2.5
Sud,B,5,4.0
Nord,B,7,4.0
Sud,A,3,2.5
Nord,A,,2.5
"""


def test_load_describe_filter_aggregate():
    loaded = load_csv("ventes.csv", CSV)
    assert loaded["row_count"] == 5
    assert loaded["columns"] == ["region", "produit", "quantite", "prix"]

    assert [d["dataset"] for d in list_datasets()] == ["ventes.csv"]

    description = {c["column"]: c for c in describe_columns()}
    assert description["quantite"]["inferred_type"] == "integer"
    assert description["quantite"]["null_count"] == 1
    assert description["quantite"]["min"] == 3.0
    assert description["quantite"]["max"] == 10.0
    assert description["region"]["inferred_type"] == "text"
    assert description["region"]["distinct_count"] == 2

    result = filter_rows([FilterSpec(column="region", operator="eq", value="Nord")])
    assert result["matched"] == 3

    result = filter_rows(
        [FilterSpec(column="quantite", operator="ge", value=5)],
        dataset="ventes.csv",
        limit=10,
    )
    assert result["matched"] == 3

    agg = aggregate(
        [
            AggregationSpec(function="sum", column="quantite"),
            AggregationSpec(function="avg", column="prix"),
            AggregationSpec(function="count"),
        ],
        group_by=["region"],
        dataset="ventes.csv",
    )
    assert agg["row_count"] == 5
    assert agg["group_count"] == 2
    by_region = {g["region"]: g for g in agg["groups"]}
    assert by_region["Nord"]["sum(quantite)"] == 17.0
    assert by_region["Sud"]["sum(quantite)"] == 8.0
    assert by_region["Nord"]["count"] == 3
    assert abs(by_region["Sud"]["avg(prix)"] - 3.25) < 1e-9

    total = aggregate([AggregationSpec(function="count")], dataset="ventes.csv")
    assert total["groups"][0]["count"] == 5


def test_unknown_dataset_and_column():
    import pytest
    from mistralai import agents

    with pytest.raises(agents.ToolError):
        describe_columns(dataset="inconnu")
    with pytest.raises(agents.ToolError):
        filter_rows([FilterSpec(column="absente", operator="eq", value="x")], dataset="ventes.csv")
