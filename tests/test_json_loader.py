import json
from unittest import mock

import pytest

from jsonref import jsonloader


class TestJsonLoader:
    def test_it_retrieves_refs_via_requests(self):
        ref = "http://bar"
        data = {"baz": 12}

        with mock.patch("jsonref.requests") as requests:
            requests.get.return_value.json.return_value = data
            result = jsonloader(ref)
            assert result == data
        requests.get.assert_called_once_with("http://bar")

    def test_it_retrieves_refs_via_urlopen(self):
        ref = "http://bar"
        data = {"baz": 12}

        with (
            mock.patch("jsonref.requests", None),
            mock.patch("jsonref.urlopen") as urlopen,
        ):
            urlopen.return_value.__enter__.return_value.read.return_value = json.dumps(
                data
            ).encode("utf8")
            result = jsonloader(ref)
            assert result == data
        urlopen.assert_called_once_with("http://bar")

    @pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "utf-32"])
    def test_it_detects_the_encoding_of_local_files(self, tmp_path, encoding):
        data = {"baz": "\u00e9"}
        path = tmp_path / "doc.json"
        path.write_bytes(json.dumps(data, ensure_ascii=False).encode(encoding))

        assert jsonloader(path.as_uri()) == data
