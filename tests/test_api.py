import json
from unittest.mock import Mock

import pytest

from jsonref import dump, dumps, load, loads, replace_refs


def dumps_without_fallback(obj, **kwargs):
    return json.dumps(obj, default=lambda ref: ref.__reference__, **kwargs)


class TestApi(object):
    def test_loads(self):
        json = """{"a": 1, "b": {"$ref": "#/a"}}"""
        assert loads(json) == {"a": 1, "b": 1}

    def test_loads_kwargs(self):
        json = """{"a": 5.5, "b": {"$ref": "#/a"}}"""
        loaded = loads(json, parse_float=lambda x: int(float(x)))
        assert loaded["a"] == loaded["b"] == 5

    def test_load(self, tmpdir):
        json = """{"a": 1, "b": {"$ref": "#/a"}}"""
        tmpdir.join("in.json").write(json)
        assert load(tmpdir.join("in.json")) == {"a": 1, "b": 1}

    def test_dumps(self):
        json = """[1, 2, {"$ref": "#/0"}, 3]"""
        loaded = loads(json)
        # The string version should load the reference
        assert str(loaded) == "[1, 2, 1, 3]"
        # Our dump function should write the original reference
        assert dumps(loaded) == json

    def test_dump(self, tmpdir):
        json = """[1, 2, {"$ref": "#/0"}, 3]"""
        loaded = loads(json)
        # The string version should load the reference
        assert str(loaded) == "[1, 2, 1, 3]"
        dump(loaded, tmpdir.join("out.json"))
        # Our dump function should write the original reference
        assert tmpdir.join("out.json").read() == json

    def test_indented_dumps_preserves_encoder_behavior_for_acyclic_refs(self):
        source = {
            "object": {"value": 1},
            "array": [2],
            "object_ref": {"$ref": "#/object"},
            "array_ref": {"$ref": "#/array"},
        }
        resolved = {
            "object": {"value": 1},
            "array": [2],
            "object_ref": {"value": 1},
            "array_ref": [2],
        }
        expected = dumps_without_fallback(replace_refs(source), indent=2)
        assert dumps(replace_refs(source), indent=2) == expected
        assert json.loads(dumps(replace_refs(source, proxies=False))) == resolved

    def test_indented_dump_preserves_refs_when_resolved_values_are_circular(
        self, tmpdir
    ):
        source = {"a": {"next": {"$ref": "#/b"}}, "b": {"next": {"$ref": "#/a"}}}
        loaded = replace_refs(source)
        assert json.loads(dumps(loaded, indent=2)) == source
        out = tmpdir.join("out.json")
        dump(loaded, out, indent=2)
        assert json.loads(out.read()) == source

        options = {"indent": 2, "check_circular": False}
        try:
            expected = dumps_without_fallback(loaded, **options)
        except RecursionError:
            with pytest.raises(RecursionError):
                dumps(loaded, **options)
        else:
            assert dumps(loaded, **options) == expected

    def test_dumps_keeps_original_error_for_a_native_container_cycle(self):
        cyclic = []
        cyclic.append(cyclic)
        with pytest.raises(ValueError, match="Circular reference detected") as error:
            dumps(cyclic, indent=2)
        assert error.value.__context__ is None

    @pytest.mark.parametrize("custom_encoder", [False, True])
    def test_dumps_does_not_retry_custom_serialization_errors(self, custom_encoder):
        original = ValueError("Circular reference detected")
        fail = Mock(side_effect=original)

        class CustomEncoder(json.JSONEncoder):
            def encode(self, value):
                return fail(value)

        options = {"cls": CustomEncoder} if custom_encoder else {"default": fail}
        with pytest.raises(ValueError) as error:
            dumps(object(), **options)
        assert error.value is original
        fail.assert_called_once()
