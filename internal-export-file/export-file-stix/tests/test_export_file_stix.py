import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

# The connector module name contains dashes, so it is loaded from its path.
_MODULE_PATH = Path(__file__).parent.parent / "src" / "export-file-stix.py"
_SPEC = importlib.util.spec_from_file_location("export_file_stix", _MODULE_PATH)
export_file_stix = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(export_file_stix)


def _connector(listed):
    connector = export_file_stix.ExportFileStix.__new__(export_file_stix.ExportFileStix)
    connector.helper = MagicMock()
    connector.helper.api_impersonate.opencti_stix_object_or_stix_relationship.list.return_value = (
        listed
    )
    connector.helper.api.stix2.get_reader.return_value = lambda id: {"id": id}
    connector.helper.api_impersonate.stix2.export_selected.return_value = {
        "objects": []
    }
    return connector


def _data(entity_type="Stix-Core-Object"):
    return {
        "entity_id": None,
        "entity_type": entity_type,
        "file_name": "x.json",
        "export_scope": "selection",
        "export_type": "simple",
        "main_filter": {"mode": "and", "filters": [], "filterGroups": []},
        "access_filter": None,
        "file_markings": [],
    }


def test_selection_lists_only_id_and_entity_type():
    connector = _connector(
        [
            {"id": "a", "entity_type": "Indicator"},
            {"id": "b", "entity_type": "Malware"},
        ]
    )
    data = _data()

    connector._process_message(data)

    list_mock = (
        connector.helper.api_impersonate.opencti_stix_object_or_stix_relationship.list
    )
    list_mock.assert_called_once()
    kwargs = list_mock.call_args.kwargs
    assert kwargs["getAll"] is True
    assert kwargs["filters"] == data["main_filter"]
    attributes = kwargs["customAttributes"]
    assert isinstance(attributes, str)
    assert "id" in attributes and "entity_type" in attributes
    for heavy in ("externalReferences", "objectMarking", "objectLabel"):
        assert heavy not in attributes


def test_selection_reads_each_entity_by_its_listed_type():
    connector = _connector(
        [
            {"id": "a", "entity_type": "Indicator"},
            {"id": "b", "entity_type": "Malware"},
        ]
    )

    connector._process_message(_data())

    types = [c.args[0] for c in connector.helper.api.stix2.get_reader.call_args_list]
    assert types == ["Indicator", "Malware"]
    export_selected = connector.helper.api_impersonate.stix2.export_selected
    assert export_selected.call_args.args[0] == [{"id": "a"}, {"id": "b"}]
    connector.helper.api.stix_core_object.push_list_export.assert_called_once()


def test_selection_of_relationships_uses_relationship_reader():
    connector = _connector([{"id": "r", "entity_type": "uses"}])

    connector._process_message(_data("stix-core-relationship"))

    connector.helper.api.stix2.get_reader.assert_called_once_with(
        "stix-core-relationship"
    )
