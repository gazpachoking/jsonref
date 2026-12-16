import json
from unittest import mock

import pytest

from jsonref import dump, dumps, load, loads, replace_refs


class TestApi(object):
    def test_loads(self):
        json_str = """{"a": 1, "b": {"$ref": "#/a"}}"""
        assert loads(json_str) == {"a": 1, "b": 1}

    def test_loads_kwargs(self):
        json_str = """{"a": 5.5, "b": {"$ref": "#/a"}}"""
        loaded = loads(json_str, parse_float=lambda x: int(float(x)))
        assert loaded["a"] == loaded["b"] == 5

    def test_load(self, tmpdir):
        json_str = """{"a": 1, "b": {"$ref": "#/a"}}"""
        tmpdir.join("in.json").write(json_str)
        assert load(tmpdir.join("in.json")) == {"a": 1, "b": 1}

    def test_dumps(self):
        json_str = """[1, 2, {"$ref": "#/0"}, 3]"""
        loaded = loads(json_str)
        # The string version should load the reference
        assert str(loaded) == "[1, 2, 1, 3]"
        # Our dump function should write the original reference
        assert dumps(loaded) == json_str

    def test_dump(self, tmpdir):
        json_str = """[1, 2, {"$ref": "#/0"}, 3]"""
        loaded = loads(json_str)
        # The string version should load the reference
        assert str(loaded) == "[1, 2, 1, 3]"
        dump(loaded, tmpdir.join("out.json"))
        # Our dump function should write the original reference
        assert tmpdir.join("out.json").read() == json_str

    def test_dumps_circular_refs_with_indent(self, tmpdir):
        raw = {
            "definitions": {
                "District": {
                    "type": "object",
                    "properties": {"province": {"$ref": "#/definitions/Province"}},
                },
                "Province": {
                    "type": "object",
                    "properties": {"district": {"$ref": "#/definitions/District"}},
                },
            }
        }
        loaded = replace_refs(raw)
        assert json.loads(dumps(loaded, indent=2)) == raw
        out = tmpdir.join("out.json")
        dump(loaded, out, indent=2)
        assert json.loads(out.read()) == raw

        loaded_eager = replace_refs(raw, lazy_load=False)
        assert json.loads(dumps(loaded_eager, indent=2)) == raw

        direct = loads('{"a": {"$ref": "#/b"}, "b": {"$ref": "#/a"}}')
        assert json.loads(dumps(direct, indent=2)) == {
            "a": {"$ref": "#/b"},
            "b": {"$ref": "#/a"},
        }

    def test_dumps_indent_preserves_refs_and_is_lazy(self):
        raw = {
            "s": "hello",
            "i": 1,
            "f": 1.5,
            "b": True,
            "n": None,
            "lst": [1, 2],
            "obj": {"x": 1},
            "ref_s": {"$ref": "#/s"},
            "ref_i": {"$ref": "#/i"},
            "ref_f": {"$ref": "#/f"},
            "ref_b": {"$ref": "#/b"},
            "ref_n": {"$ref": "#/n"},
            "ref_lst": {"$ref": "#/lst"},
            "ref_obj": {"$ref": "#/obj"},
            "nested": {"$ref": "#/obj", "extra": {"$ref": "#/s"}},
        }
        loaded = replace_refs(raw)
        assert json.loads(dumps(loaded, indent=2)) == raw

        shared = [loaded["ref_s"]]
        assert json.loads(dumps({"a": shared, "b": shared}, indent=2)) == {
            "a": [{"$ref": "#/s"}],
            "b": [{"$ref": "#/s"}],
        }

        loader = mock.Mock()
        remote = replace_refs({"a": {"$ref": "http://example.com/a"}}, loader=loader)
        assert json.loads(dumps(remote, indent=2)) == {
            "a": {"$ref": "http://example.com/a"}
        }
        assert loader.call_count == 0

    def test_dumps_top_level_str_ref(self):
        loaded = loads('{"$ref": "#/a", "a": "hello"}')
        expected = {"$ref": "#/a", "a": "hello"}
        assert json.loads(dumps(loaded)) == expected
        assert json.loads(dumps(loaded, indent=2)) == expected

    def test_dumps_python_circular_container_raises(self):
        d = {}
        d["self"] = d
        with pytest.raises(ValueError):
            dumps(d)
        with pytest.raises(ValueError):
            dumps(d, indent=2)

        loader = mock.Mock()
        with_refs = replace_refs(
            {
                "s": "hello",
                "r": {"$ref": "#/s"},
                "remote": {"$ref": "http://example.com/a"},
            },
            loader=loader,
        )
        with_refs["self"] = with_refs
        with pytest.raises(ValueError):
            dumps(with_refs, indent=2)
        assert loader.call_count == 0

        lst = []
        tup = (with_refs["remote"], lst)
        lst.append(tup)
        with pytest.raises(ValueError):
            dumps(tup, indent=2)
        assert loader.call_count == 0
