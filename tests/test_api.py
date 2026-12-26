import io
import json

import pytest

from jsonref import dump, dumps, load, loads


class _Value:
    pass


class _Encoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, _Value):
            return "encoded"
        return super().default(o)


class TestApi:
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

    def test_dumps_custom_encoder(self):
        assert dumps(_Value(), cls=_Encoder) == '"encoded"'

        loaded = loads('{"a": 1, "b": {"$ref": "#/a"}}')
        loaded["c"] = _Value()
        assert json.loads(dumps(loaded, cls=_Encoder)) == {
            "a": 1,
            "b": {"$ref": "#/a"},
            "c": "encoded",
        }

    def test_dump_custom_encoder(self):
        buf = io.StringIO()
        dump(_Value(), buf, cls=_Encoder)
        assert buf.getvalue() == '"encoded"'

    def test_dumps_unserializable_raises_normal_type_error(self):
        with pytest.raises(TypeError, match="not JSON serializable"):
            dumps(object())

        with pytest.raises(TypeError, match="not JSON serializable"):
            dumps(object(), cls=_Encoder)
