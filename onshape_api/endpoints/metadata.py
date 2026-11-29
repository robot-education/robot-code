from onshape_api.api.api_base import Api
from onshape_api.assertions import assert_workspace
from onshape_api.paths.api_path import api_path
from onshape_api.paths.paths import ElementPath


def get_element_metadata(api: Api, element_path: ElementPath, anonymous: bool = True) -> dict:
    """Fetches an element's (tab's) metadata: its properties, like its name.

    Anonymous for public documents (see `Api._request`), unless `anonymous` is False.
    """
    return api.get(api_path("metadata", element_path, ElementPath), anonymous=anonymous)


def update_element_metadata(api: Api, element_path: ElementPath, properties: list[dict]) -> dict:
    """Updates an element's (tab's) metadata properties, each a map of `propertyId` and `value`.

    See https://onshape-public.github.io/docs/api-adv/metadata/.
    """
    assert_workspace(element_path)
    return api.post(api_path("metadata", element_path, ElementPath), body={"properties": properties})


def _editable_name(metadata: dict) -> str | None:
    """The id of an element's Name property, where the reader may edit it."""
    return next(
        (
            property["propertyId"]
            for property in metadata.get("properties", [])
            if property.get("name") == "Name" and property.get("editable", True)
        ),
        None,
    )


def rename_element(api: Api, element_path: ElementPath, name: str) -> None:
    """Renames an element (tab), through its Name property. Takes 2 calls, or 3: the property's id isn't fixed, and
    an anonymous read can show it as not editable, so it's read again signed."""
    property_id = _editable_name(get_element_metadata(api, element_path))
    if property_id is None:
        # A release failed on a Part Studio whose anonymous read showed no editable Name (observed November 2026)
        metadata = get_element_metadata(api, element_path, anonymous=False)
        property_id = _editable_name(metadata)
        if property_id is None:
            names = [
                (property.get("name"), property.get("editable", True)) for property in metadata.get("properties", [])
            ]
            raise ValueError(
                f"Element {element_path.element_id} has no editable Name property, even read signed: {names}."
            )
    update_element_metadata(api, element_path, [{"propertyId": property_id, "value": name}])
