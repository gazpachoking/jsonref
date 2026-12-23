import pytest

from jsonref import JsonRefError, replace_refs


class TestJsonRefErrors:
    def test_basic_error_properties(self):
        json = [{"$ref": "#/x"}]
        result = replace_refs(json)
        with pytest.raises(JsonRefError) as excinfo:
            result[0].__subject__
        e = excinfo.value
        assert e.reference == json[0]
        assert e.uri == "#/x"
        assert e.base_uri == ""
        assert e.path == (0,)
        assert type(e.cause) is TypeError

    @pytest.mark.parametrize(
        "json",
        [
            {"a": {"$ref": "#/a"}},
            {"a": {"$ref": "#/b"}, "b": {"$ref": "#/a"}},
            {"a": {"$ref": "#/b"}, "b": {"$ref": "#/c"}, "c": {"$ref": "#/a"}},
            {"a": {"$ref": "#/b/x"}, "b": {"$ref": "#/a/x"}},
        ],
    )
    def test_reference_cycle(self, json):
        result = replace_refs(json)
        for _ in range(2):
            with pytest.raises(JsonRefError, match=r"refers .*to itself"):
                result["a"].__subject__

    def test_nested_refs(self):
        json = {
            "a": {"$ref": "#/b"},
            "b": {"$ref": "#/c"},
            "c": {"$ref": "#/foo"},
        }
        result = replace_refs(json)
        with pytest.raises(JsonRefError) as excinfo:
            print(result["a"])
        e = excinfo.value
        assert e.path == ("c",)
