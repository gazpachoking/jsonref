import array
import configparser
import functools
import itertools
from collections import (
    ChainMap,
    Counter,
    OrderedDict,
    UserDict,
    UserList,
    defaultdict,
)
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import NamedTuple
from unittest import mock

import pytest

from jsonref import (
    JsonRef,
    JsonRefError,
    _walk_refs,
    dumps,
    replace_refs,
)
from jsonref.proxytypes import CallbackProxy, LazyProxy, Proxy


def cmp(a, b):
    return (a > b) - (a < b)


@pytest.fixture(
    params=[{"lazy_load": True}, {"lazy_load": False}, {"proxies": False}],
    ids=["lazy_load", "no lazy_load", "no proxies"],
)
def parametrized_replace_refs(request):
    return functools.partial(replace_refs, **request.param)


class TestJsonRef:
    def test_non_ref_object_throws_error(self):
        with pytest.raises(TypeError, match="Not a valid json reference object"):
            JsonRef({"ref": "aoeu"})

    def test_non_string_is_not_ref(self, parametrized_replace_refs):
        json = {"$ref": [1]}
        assert parametrized_replace_refs(json) == json

    def test_local_object_ref(self, parametrized_replace_refs):
        json = {"a": 5, "b": {"$ref": "#/a"}}
        assert parametrized_replace_refs(json)["b"] == json["a"]

    def test_local_array_ref(self, parametrized_replace_refs):
        json = [10, {"$ref": "#/0"}]
        assert parametrized_replace_refs(json)[1] == json[0]

    def test_local_mixed_ref(self, parametrized_replace_refs):
        json = {"a": [5, 15], "b": {"$ref": "#/a/1"}}
        assert parametrized_replace_refs(json)["b"] == json["a"][1]

    def test_local_escaped_ref(self, parametrized_replace_refs):
        json = {"a/~a": ["resolved"], "b": {"$ref": "#/a~1~0a"}}
        assert parametrized_replace_refs(json)["b"] == json["a/~a"]

    def test_local_nonexistent_ref(self):
        json = {
            "data": [1, 2],
            "a": {"$ref": "#/x"},
            "b": {"$ref": "#/0"},
            "c": {"$ref": "#/data/3"},
            "d": {"$ref": "#/data/b"},
        }
        result = replace_refs(json)
        for key in "abcd":
            with pytest.raises(JsonRefError):
                result[key].__subject__

    def test_actual_references_not_copies(self):
        json = {
            "a": ["foobar"],
            "b": {"$ref": "#/a"},
            "c": {"$ref": "#/a"},
            "d": {"$ref": "#/c"},
        }
        result = replace_refs(json)
        assert result["b"].__subject__ is result["a"]
        assert result["c"].__subject__ is result["a"]
        assert result["d"].__subject__ is result["a"]

    def test_merge_extra_flag(self, parametrized_replace_refs):
        json = {
            "a": {"main": 1},
            "b": {"$ref": "#/a", "extra": 2},
        }
        no_extra = parametrized_replace_refs(json, merge_props=False)
        assert no_extra == {"a": {"main": 1}, "b": {"main": 1}}
        extra = parametrized_replace_refs(json, merge_props=True)
        assert extra == {"a": {"main": 1}, "b": {"main": 1, "extra": 2}}

    def test_extra_ref_attributes(self, parametrized_replace_refs):
        json = {
            "a": {"type": "object", "properties": {"foo": {"type": "string"}}},
            "b": {"extra": "foobar", "$ref": "#/a"},
            "c": {"extra": {"more": "bar", "$ref": "#/a"}},
        }
        result = parametrized_replace_refs(json, load_on_repr=False, merge_props=True)
        assert result["b"] == {
            "extra": "foobar",
            "type": "object",
            "properties": {"foo": {"type": "string"}},
        }
        assert result["c"] == {
            "extra": {
                "more": "bar",
                "type": "object",
                "properties": {"foo": {"type": "string"}},
            }
        }

    def test_refs_inside_extra_props(self, parametrized_replace_refs):
        """This seems really dubious per the spec... but OpenAPI 3.1 spec does it."""  # noqa: D404
        docs = {
            "a.json": {
                "file": "a",
                "b": {"$ref": "b.json#/ba", "extra": {"$ref": "b.json#/bb"}},
            },
            "b.json": {"ba": {"a": 1}, "bb": {"b": 2}},
        }
        result = parametrized_replace_refs(
            docs["a.json"], loader=docs.get, merge_props=True
        )
        assert result == {"file": "a", "b": {"a": 1, "extra": {"b": 2}}}

    def test_recursive_extra(self, parametrized_replace_refs):
        json = {"a": {"$ref": "#", "extra": "foo"}}
        result = parametrized_replace_refs(json, merge_props=True)
        assert result["a"]["a"]["extra"] == "foo"
        assert result["a"]["a"] is result["a"]["a"]["a"]

    def test_extra_sibling_attributes_list_ref(self, parametrized_replace_refs):
        json = {
            "a": ["target"],
            "b": {"extra": "foobar", "$ref": "#/a"},
        }
        result = parametrized_replace_refs(json, merge_props=True)
        assert result["b"] == result["a"]

    def test_separate_extras(self, parametrized_replace_refs):
        json = {
            "a": {"main": 1234},
            "x": {"$ref": "#/a", "extrax": "x"},
            "y": {"$ref": "#/a", "extray": "y"},
            "z": {"$ref": "#/y", "extraz": "z"},
        }
        result = parametrized_replace_refs(json, merge_props=True)
        assert result == {
            "a": {"main": 1234},
            "x": {"main": 1234, "extrax": "x"},
            "y": {"main": 1234, "extray": "y"},
            "z": {"main": 1234, "extraz": "z", "extray": "y"},
        }

    def test_lazy_load(self):
        json = {
            "a": {"$ref": "#/fake"},
        }
        # No errors should be raised when we replace the references
        result = replace_refs(json, lazy_load=True)
        assert result["a"].__reference__ == json["a"]
        # The error should happen when we access the attribute
        with pytest.raises(JsonRefError):
            result["a"].__subject__

    def test_no_lazy_load(self):
        json = {
            "a": {"$ref": "#/fake"},
        }
        # Error should raise straight away without lazy loading
        with pytest.raises(JsonRefError):
            replace_refs(json, lazy_load=False)

    def test_no_lazy_load_recursive(self):
        json = {
            "a": {"1": {"$ref": "#/b"}},
            "b": {"$ref": "#/a"},
        }
        # If resolution happens too early, the recursion won't work
        # Make sure we don't break recursion when we aren't being lazy
        replace_refs(json, lazy_load=False)

    def test_proxies(self):
        json = {
            "a": [1],
            "b": {"$ref": "#/a"},
        }
        result = replace_refs(json, proxies=True)
        assert result["b"].__reference__
        assert result["b"].__subject__ is result["a"]

    def test_no_proxies(self):
        json = {
            "a": [1],
            "b": {"$ref": "#/a"},
        }
        result = replace_refs(json, proxies=False)
        assert result["b"] is result["a"]

    def test_walk_refs(self):
        docs = {
            "a.json": {"file": "a", "b": {"$ref": "b.json"}},
            "b.json": {"file": "b", "c": {"$ref": "c.json"}},
            "c.json": {"file": "c"},
        }
        test_func = mock.Mock()
        res = replace_refs(docs["a.json"], loader=docs.get)
        _walk_refs(res, test_func)
        # Make sure it followed the refs through documents
        assert test_func.call_count == 2

    def test_multi_doc_no_proxies(self):
        docs = {
            "a.json": {"file": "a", "b": {"$ref": "b.json"}},
            "b.json": {"file": "b", "c": {"$ref": "c.json"}},
            "c.json": {"file": "c"},
        }
        test_func = mock.Mock()
        res = replace_refs(docs["a.json"], loader=docs.get, proxies=False)
        _walk_refs(res, test_func)
        # Make sure there aren't any JsonRefs left
        assert test_func.call_count == 0
        assert res == {"file": "a", "b": {"file": "b", "c": {"file": "c"}}}

    def test_recursive_data_structures_local(self):
        json = {"a": "foobar", "b": {"$ref": "#"}}
        result = replace_refs(json)
        assert result["b"].__subject__ is result

    def test_recursive_data_structures_remote(self):
        json1 = {"a": {"$ref": "/json2"}}
        json2 = {"b": {"$ref": "/json1"}}

        def loader(uri):
            return {"/json1": json1, "/json2": json2}[uri]

        result = replace_refs(
            json1, base_uri="/json1", loader=loader, load_on_repr=False
        )
        assert result["a"]["b"].__subject__ is result
        assert result["a"].__subject__ is result["a"]["b"]["a"].__subject__

    def test_recursive_data_structures_remote_fragment(self):
        json1 = {"a": {"$ref": "/json2#/b"}}
        json2 = {"b": {"$ref": "/json1"}}
        loader = mock.Mock(return_value=json2)
        result = replace_refs(json1, base_uri="/json1", loader=loader)
        assert result["a"].__subject__ is result

    def test_self_referent_reference(self, parametrized_replace_refs):
        json = {"$ref": "#/sub", "sub": [1, 2]}
        result = parametrized_replace_refs(json)
        assert result == json["sub"]

    def test_self_referent_reference_w_merge(self, parametrized_replace_refs):
        json = {"$ref": "#/sub", "extra": "aoeu", "sub": {"main": "aoeu"}}
        result = parametrized_replace_refs(json, merge_props=True)
        assert result == {"main": "aoeu", "extra": "aoeu", "sub": {"main": "aoeu"}}

    def test_custom_loader(self):
        data = {"$ref": "foo"}
        loader = mock.Mock(return_value=42)
        result = replace_refs(data, loader=loader)
        # Loading should not occur until we do something with result
        assert loader.call_count == 0
        # Make sure we got the right result
        assert result == 42
        # Do several more things with result
        result + 3
        repr(result)
        result *= 2
        # Make sure we only called the loader once
        loader.assert_called_once_with("foo")

    @pytest.mark.parametrize("refuse_truth", [False, True])
    def test_custom_loader_without_truth_value(
        self, parametrized_replace_refs, monkeypatch, refuse_truth
    ):
        calls = []

        class Loader(dict):
            def __call__(self, uri):
                calls.append(uri)
                return {"value": 42}

        class NoTruthLoader(Loader):
            def __bool__(self):
                raise ValueError("loader has no truth value")

        loader = NoTruthLoader() if refuse_truth else Loader()

        def unexpected_default(uri):
            pytest.fail("explicit loader was replaced with the default")

        monkeypatch.setattr("jsonref.jsonloader", unexpected_default)
        result = parametrized_replace_refs(
            {"$ref": "https://example.invalid/data.json#/value"}, loader=loader
        )
        assert result == 42
        assert calls == ["https://example.invalid/data.json"]

    def test_none_loader_uses_default(self, monkeypatch):
        loader = mock.Mock(return_value=42)
        monkeypatch.setattr("jsonref.jsonloader", loader)
        result = JsonRef({"$ref": "foo"}, loader=None)
        loader.assert_not_called()
        assert result == 42
        loader.assert_called_once_with("foo")

    def test_base_uri_resolution(self, parametrized_replace_refs):
        json = {"$ref": "foo"}
        loader = mock.Mock(return_value=17)
        result = parametrized_replace_refs(
            json, base_uri="http://bar.com", loader=loader
        )
        assert result == 17
        loader.assert_called_once_with("http://bar.com/foo")

    def test_repr_does_not_loop(self):
        json = {"a": ["aoeu", {"$ref": "#/a"}]}
        # By default, python repr recursion detection should handle it
        assert repr(replace_refs(json)) == "{'a': ['aoeu', [...]]}"
        # If we turn of load_on_repr we should get a different representation
        assert (
            repr(replace_refs(json, load_on_repr=False))
            == "{'a': ['aoeu', JsonRef({'$ref': '#/a'})]}"
        )

    def test_repr_expands_deep_refs_by_default(self):
        json = {
            "a": "string",
            "b": {"$ref": "#/a"},
            "c": {"$ref": "#/b"},
            "d": {"$ref": "#/c"},
            "e": {"$ref": "#/d"},
            "f": {"$ref": "#/e"},
        }
        assert (
            repr(sorted(replace_refs(json).items()))
            == "[('a', 'string'), ('b', 'string'), ('c', 'string'), "
            "('d', 'string'), ('e', 'string'), ('f', 'string')]"
        )
        # Should not expand when set to False explicitly
        result = replace_refs(json, load_on_repr=False)
        assert (
            repr(sorted(result.items()))
            == "[('a', 'string'), ('b', JsonRef({'$ref': '#/a'})), "
            "('c', JsonRef({'$ref': '#/b'})), ('d', JsonRef({'$ref': '#/c'})), "
            "('e', JsonRef({'$ref': '#/d'})), ('f', JsonRef({'$ref': '#/e'}))]"
        )

    def test_jsonschema_mode_local(self, parametrized_replace_refs):
        json = {
            "a": {
                "id": "http://foo.com/schema",
                "b": "aoeu",
                # Reference should now be relative to this inner object, rather
                # than the whole document
                "c": {"$ref": "#/b"},
            }
        }
        result = parametrized_replace_refs(json, jsonschema=True)
        assert result["a"]["c"] == json["a"]["b"]

    def test_jsonschema_mode_remote(self):
        base_uri = "http://foo.com/schema"
        json = {
            "a": {"$ref": "otherSchema"},
            "b": {
                "id": "http://bar.com/a/schema",
                "c": {"$ref": "otherSchema"},
                "d": {"$ref": "/otherSchema"},
                "e": {"id": "/b/schema", "$ref": "otherSchema"},
            },
        }
        counter = itertools.count()
        loader = mock.Mock(side_effect=lambda uri: next(counter))
        result = replace_refs(json, loader=loader, base_uri=base_uri, jsonschema=True)
        assert result["a"] == 0
        loader.assert_called_once_with("http://foo.com/otherSchema")
        loader.reset_mock()
        assert result["b"]["c"] == 1
        loader.assert_called_once_with("http://bar.com/a/otherSchema")
        loader.reset_mock()
        assert result["b"]["d"] == 2
        loader.assert_called_once_with("http://bar.com/otherSchema")
        loader.reset_mock()
        assert result["b"]["e"] == 3
        loader.assert_called_once_with("http://bar.com/b/otherSchema")

    def test_jsonref_mode_non_string_is_not_id(self, parametrized_replace_refs):
        base_uri = "http://foo.com/json"
        json = {"id": [1], "$ref": "other"}
        loader = mock.Mock(return_value="aoeu")
        result = parametrized_replace_refs(json, base_uri=base_uri, loader=loader)
        assert result == "aoeu"
        loader.assert_called_once_with("http://foo.com/other")

    def test_cache_loader_results(self, parametrized_replace_refs):
        loader = mock.Mock()
        loader.return_value = 1234
        json = {"a": {"$ref": "mock://aoeu"}, "b": {"$ref": "mock://aoeu"}}

        result = parametrized_replace_refs(json, loader=loader)
        assert result == {"a": 1234, "b": 1234}
        loader.assert_called_once_with("mock://aoeu")

    def test_preserves_mapping_types(self, parametrized_replace_refs):
        class CustomDict(dict):
            pass

        class CustomMapping(Mapping):
            def __init__(self, data):
                self._data = dict(data)

            def __getitem__(self, key):
                return self._data[key]

            def __iter__(self):
                return iter(self._data)

            def __len__(self):
                return len(self._data)

        class KwOnlyMapping(Mapping):
            def __init__(self, **kwargs):
                self._data = kwargs

            def __getitem__(self, key):
                return self._data[key]

            def __iter__(self):
                return iter(self._data)

            def __len__(self):
                return len(self._data)

        for mapping_type in (
            CustomDict,
            OrderedDict,
            UserDict,
            MappingProxyType,
            ChainMap,
            Counter,
            CustomMapping,
        ):
            doc = mapping_type({
                "a": 1,
                "nested": mapping_type({"x": 2}),
                "b": {"$ref": "#/a"},
            })
            result = parametrized_replace_refs(doc)
            assert type(result) is mapping_type
            assert type(result["nested"]) is mapping_type
            assert result["b"] == 1

        kw_doc = KwOnlyMapping(a=1, nested=KwOnlyMapping(x=2), b={"$ref": "#/a"})
        kw_result = parametrized_replace_refs(kw_doc)
        assert type(kw_result) is KwOnlyMapping
        assert type(kw_result["nested"]) is KwOnlyMapping
        assert kw_result["b"] == 1

    def test_preserves_defaultdict_types(self, parametrized_replace_refs):
        dd_doc = defaultdict(list, {"a": 1, "b": {"$ref": "#/a"}})
        dd_result = parametrized_replace_refs(dd_doc)
        assert type(dd_result) is defaultdict
        assert dd_result.default_factory is list
        assert dd_result["b"] == 1
        assert dd_result["missing"] == []

        class FixedDefaultDict(defaultdict):
            def __init__(self, data=()):
                super().__init__(list, data)

        fixed_doc = FixedDefaultDict({"a": 1, "b": {"$ref": "#/a"}})
        fixed_result = parametrized_replace_refs(fixed_doc)
        assert type(fixed_result) is FixedDefaultDict
        assert fixed_result["b"] == 1
        assert fixed_result["missing"] == []

    def test_preserves_deferred_dict_access(self):
        class LazyDict(dict):
            def __init__(self, data=()):
                super().__init__(data)
                self.accessed = []

            def __getitem__(self, key):
                self.accessed.append(key)
                return super().__getitem__(key)

        doc = LazyDict({"a": 1, "nested": LazyDict({"x": 2}), "b": {"$ref": "#/a"}})
        result = replace_refs(doc)
        assert type(result) is LazyDict
        assert type(result["nested"]) is LazyDict
        assert result.accessed == ["nested"]
        assert result["nested"].accessed == []
        assert result["b"] == 1
        assert "b" in result.accessed

    def test_preserves_sequence_types(self, parametrized_replace_refs):
        class CustomList(list):
            pass

        class CustomSequence(Sequence):
            def __init__(self, items):
                self._items = list(items)

            def __getitem__(self, index):
                return self._items[index]

            def __len__(self):
                return len(self._items)

        class Point(NamedTuple):
            x: int
            y: object

        for seq_type in (CustomList, tuple, UserList, CustomSequence):
            doc = seq_type([1, seq_type([2]), {"$ref": "#/0"}])
            result = parametrized_replace_refs(doc)
            assert type(result) is seq_type
            assert type(result[1]) is seq_type
            assert result[2] == 1

        pt_doc = Point(10, {"$ref": "#/0"})
        pt_result = parametrized_replace_refs(pt_doc)
        assert type(pt_result) is Point
        assert pt_result.x == 10
        assert pt_result.y == 10

    def test_non_container_sequences_unchanged(self, parametrized_replace_refs):
        for seq in (b"abc", bytearray(b"abc"), memoryview(b"abc"), range(3)):
            result = parametrized_replace_refs(seq)
            assert type(result) is type(seq)
            assert result == seq

    def test_non_dict_ref_object_serializes_with_dumps(self):
        for ref_type in (UserDict, MappingProxyType):
            doc = {"a": 1, "b": ref_type({"$ref": "#/a"})}
            result = replace_refs(doc)
            assert result["b"] == 1
            assert dumps(result) == '{"a": 1, "b": {"$ref": "#/a"}}'

    def test_replace_refs_on_proxies_and_jsonrefs(self):
        nested_dict = replace_refs({"a": {"x": 1}, "b": {"$ref": "#/a"}})
        assert replace_refs(nested_dict) == {"a": {"x": 1}, "b": {"x": 1}}

        nested_list = replace_refs({"a": [1, 2], "b": {"$ref": "#/a"}})
        assert replace_refs(nested_list) == {"a": [1, 2], "b": [1, 2]}

        lazy_list = replace_refs(LazyProxy(lambda: [1, 2]))
        assert type(lazy_list) is list
        assert lazy_list == [1, 2]

        lazy_dict = replace_refs(LazyProxy(lambda: {"a": 1}))
        assert type(lazy_dict) is dict
        assert lazy_dict == {"a": 1}

        proxied_list = replace_refs(Proxy([1, 2]))
        assert type(proxied_list) is list
        assert proxied_list == [1, 2]

        callback_dict = replace_refs(CallbackProxy(lambda: {"a": 1}))
        assert type(callback_dict) is dict
        assert callback_dict == {"a": 1}

    def test_walk_refs_updates_processed_immutable_containers(self):
        def assert_no_jsonref(node, seen=None):
            if seen is None:
                seen = set()
            assert type(node) is not JsonRef
            if id(node) in seen:
                return
            seen.add(id(node))
            if isinstance(node, Mapping):
                for value in node.values():
                    assert_no_jsonref(value, seen)
            elif isinstance(node, Sequence) and not isinstance(node, (str, bytes)):
                for value in node:
                    assert_no_jsonref(value, seen)

        root = MappingProxyType({
            "box": MappingProxyType({"ref": {"$ref": "#/inner"}}),
            "copy1": {"$ref": "#/box"},
            "inner": MappingProxyType({"x": 1, "y": {"$ref": "#/inner/x"}}),
        })
        result = replace_refs({"$ref": "doc"}, loader=lambda _: root, proxies=False)
        assert_no_jsonref(result)
        assert type(result) is MappingProxyType
        assert type(result["copy1"]) is MappingProxyType
        assert type(result["copy1"]["ref"]) is MappingProxyType
        assert result["copy1"]["ref"]["y"] == 1

        processed = {}
        direct_ref = replace_refs({"a": 1, "b": {"$ref": "#/a"}})["b"]
        _walk_refs(direct_ref, lambda r: r.__subject__, _processed=processed)
        assert id(direct_ref) in processed

    def test_non_container_array_and_fallback_types(self, parametrized_replace_refs):
        buf = array.array("i", [1, 2])
        buf_result = parametrized_replace_refs(buf)
        assert type(buf_result) is array.array
        assert buf_result == buf

        parser = configparser.ConfigParser()
        parser.read_dict({"sec": {"k": "v"}})
        sec_result = parametrized_replace_refs(parser["sec"])
        assert type(sec_result) is dict
        assert sec_result == {"k": "v"}

        class TaggedMapping(Mapping):
            def __init__(self, tag, data):
                self.tag = tag
                self._data = data

            def __getitem__(self, key):
                return self._data[key]

            def __iter__(self):
                return iter(self._data)

            def __len__(self):
                return len(self._data)

        class TaggedSequence(Sequence):
            def __init__(self, tag, items):
                self.tag = tag
                self._items = items

            def __getitem__(self, index):
                return self._items[index]

            def __len__(self):
                return len(self._items)

        tm_result = parametrized_replace_refs(
            TaggedMapping("t", {"a": 1, "b": {"$ref": "#/a"}})
        )
        assert type(tm_result) is dict
        assert tm_result == {"a": 1, "b": 1}

        ts_result = parametrized_replace_refs(TaggedSequence("t", [1, {"$ref": "#/0"}]))
        assert type(ts_result) is list
        assert ts_result == [1, 1]
