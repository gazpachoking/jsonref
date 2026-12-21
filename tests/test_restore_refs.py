import json
from unittest.mock import Mock

import pytest

from jsonref import replace_refs, restore_refs


def test_restore_refs_serializes_a_mutually_recursive_document():
    original = {
        "left": {"name": "left", "peer": {"$ref": "#/right"}},
        "right": {"peer": {"$ref": "#/left"}},
    }
    resolved = replace_refs(original)
    resolved["right"]["peer"]["name"] = "updated"

    restored = restore_refs(resolved)

    assert json.loads(json.dumps(restored, indent=2)) == {
        "left": {"name": "updated", "peer": {"$ref": "#/right"}},
        "right": {"peer": {"$ref": "#/left"}},
    }
    assert resolved["right"]["peer"]["name"] == "updated"
    assert original["left"]["name"] == "left"


def test_restore_refs_copies_nested_reference_objects_without_resolving_them():
    original = {
        "$ref": "root.json",
        "examples": [{"$ref": "other.json"}],
    }
    loader = Mock(side_effect=AssertionError("Unexpected reference load."))
    resolved = replace_refs(original, loader=loader)

    restored = restore_refs(resolved)

    assert restored == original
    assert type(restored["examples"][0]) is dict
    restored["examples"][0]["$ref"] = "changed.json"
    assert restore_refs(resolved) == original
    loader.assert_not_called()


def test_restore_refs_preserves_native_container_cycles():
    data = []
    data.append(data)

    restored = restore_refs(data)

    assert restored is not data
    assert restored[0] is restored
    with pytest.raises(ValueError, match="Circular reference detected"):
        json.dumps(restored)
