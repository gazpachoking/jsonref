import json
from unittest.mock import Mock

import pytest

from jsonref import dump, dumps, loads, replace_refs

CIRCULAR = {
    "District": {"properties": {"province": {"$ref": "#/Province"}}},
    "Province": {"properties": {"district": {"$ref": "#/District"}}},
}
ALL_TYPES = {
    "string": "hello",
    "integer": 1,
    "null": None,
    "array": [1, 2],
    "object": {"x": 1},
    "string_ref": {"$ref": "#/string"},
    "integer_ref": {"$ref": "#/integer"},
    "null_ref": {"$ref": "#/null"},
    "array_ref": {"$ref": "#/array"},
    "object_ref": {"$ref": "#/object"},
    "nested": {"$ref": "#/object", "extra": {"$ref": "#/string"}},
}


@pytest.mark.parametrize("indent", [None, 2])
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("document", [CIRCULAR, ALL_TYPES])
def test_dumps_writes_the_original_references(document, lazy_load, indent):
    loaded = replace_refs(document, lazy_load=lazy_load)
    assert dumps(loaded, indent=indent) == json.dumps(document, indent=indent)


def test_dump_writes_the_original_references(tmp_path):
    path = tmp_path / "out.json"
    with path.open("w") as f:
        dump(replace_refs(CIRCULAR), f, indent=2)
    assert json.loads(path.read_text()) == CIRCULAR


@pytest.mark.parametrize("indent", [None, 2])
def test_dumps_writes_a_reference_at_the_top_level(indent):
    document = {"$ref": "#/a", "a": "hello"}
    loaded = loads(json.dumps(document))
    assert json.loads(dumps(loaded, indent=indent)) == document


@pytest.mark.parametrize("indent", [None, 2])
def test_dumps_does_not_load_references(indent):
    loader = Mock()
    document = {"a": {"$ref": "http://example.com/a"}}
    loaded = replace_refs(document, loader=loader)
    assert json.loads(dumps(loaded, indent=indent)) == document
    loader.assert_not_called()


def test_dumps_keeps_changes_and_shared_containers():
    loaded = replace_refs({"a": {"x": 1}, "b": {"$ref": "#/a"}})
    shared = [loaded["b"]]
    loaded["a"]["x"] = 2
    loaded["c"] = (shared, shared)
    assert json.loads(dumps(loaded, indent=2)) == {
        "a": {"x": 2},
        "b": {"$ref": "#/a"},
        "c": [[{"$ref": "#/a"}], [{"$ref": "#/a"}]],
    }


def test_dumps_handles_deeply_nested_documents():
    document = {"$ref": "#"}
    for _ in range(400):
        document = {"a": document}
    assert dumps(replace_refs(document)) == json.dumps(document)


@pytest.mark.parametrize("indent", [None, 2])
def test_dumps_reports_a_container_cycle(indent):
    cyclic = {"ref": replace_refs({"$ref": "http://example.com/a"}, loader=Mock())}
    cyclic["items"] = [(cyclic,)]
    with pytest.raises(ValueError, match="Circular reference detected"):
        dumps(cyclic, indent=indent)
