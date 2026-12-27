from collections import OrderedDict

from jsonref import dump, dumps, load, loads


class TestApi:
    def test_loads(self):
        json = """{"a": 1, "b": {"$ref": "#/a"}}"""
        assert loads(json) == {"a": 1, "b": 1}

    def test_loads_kwargs(self):
        json = """{"a": 5.5, "b": {"$ref": "#/a"}}"""
        loaded = loads(json, parse_float=lambda x: int(float(x)))
        assert loaded["a"] == loaded["b"] == 5

    def test_loads_preserves_hook_mapping_types(self):
        class CustomDict(dict):
            pass

        json = """{"b": 1, "a": {"$ref": "#/b"}}"""
        hook_loaded = loads(json, object_hook=CustomDict)
        assert type(hook_loaded) is CustomDict
        assert hook_loaded["a"] == 1

        pairs_loaded = loads(json, object_pairs_hook=OrderedDict)
        assert type(pairs_loaded) is OrderedDict
        assert list(pairs_loaded.keys()) == ["b", "a"]
        assert pairs_loaded["a"] == 1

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
