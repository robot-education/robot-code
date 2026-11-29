"""Checks of renaming a tab through its metadata."""

import pytest

from onshape_api.endpoints.metadata import rename_element
from onshape_api.paths.paths import ElementPath, InstancePath

PATH = ElementPath.from_path(InstancePath("d", "w"), "e")


class FakeApi:
    """An element's Name property, editable or not, to an anonymous read and a signed one."""

    def __init__(self, anonymous_editable: bool, signed_editable: bool = True):
        self.editable = {True: anonymous_editable, False: signed_editable}
        self.requests = []

    def get(self, path, anonymous=False, **kwargs):
        self.requests.append(("GET", anonymous))
        return {"properties": [{"name": "Name", "propertyId": "name", "editable": self.editable[anonymous]}]}

    def post(self, path, body="", **kwargs):
        self.requests.append(("POST", body))
        return {}


def test_a_rename_reads_the_name_anonymously_then_writes_it():
    api = FakeApi(anonymous_editable=True)
    rename_element(api, PATH, "Bolt")
    assert api.requests == [("GET", True), ("POST", {"properties": [{"propertyId": "name", "value": "Bolt"}]})]


def test_a_rename_reads_again_signed_where_the_anonymous_read_cant_edit_the_name():
    api = FakeApi(anonymous_editable=False)
    rename_element(api, PATH, "Bolt")
    assert api.requests == [
        ("GET", True),
        ("GET", False),
        ("POST", {"properties": [{"propertyId": "name", "value": "Bolt"}]}),
    ]


def test_a_rename_says_what_it_read_where_no_name_is_editable():
    with pytest.raises(ValueError, match=r"even read signed: \[\('Name', False\)\]"):
        rename_element(FakeApi(anonymous_editable=False, signed_editable=False), PATH, "Bolt")
