import json
from unittest.mock import MagicMock

import pytest
from pycti import OpenCTIConnectorHelper
from src.connector.connector import GoogleDNSConnector

DOMAIN = {
    "standard_id": "domain-name--5ab2a5b1-2b9a-5b7f-9b1c-2f4f5c3f8a11",
    "observable_value": "example.com",
}
STIX_OBJECTS = [{"type": "domain-name", "value": "example.com"}]


@pytest.fixture
def connector():
    connector = GoogleDNSConnector(config=MagicMock(), helper=MagicMock())
    connector.helper.stix2_create_bundle.return_value = "original bundle"
    # pycti sets the playbook data on the helper for a playbook message
    connector.helper.playbook = {"step_id": "step"}
    connector.dns_client = MagicMock()
    for record_type in ("ns", "a", "cname", "mx", "txt"):
        getattr(connector.dns_client, record_type).return_value = []
    return connector


def _message(**kwargs):
    return {
        "enrichment_entity": DOMAIN,
        "stix_objects": STIX_OBJECTS,
        **kwargs,
    }


def test_successful_run_sends_a_bundle_per_record_type(connector):
    connector.helper.playbook = None
    connector.dns_client.ns.return_value = ["ns1.example.com"]
    connector.dns_client.a.return_value = ["93.184.216.34"]

    assert connector._process_message(_message()) == "Done"

    assert connector.helper.send_stix2_bundle.call_count == 2
    connector.helper.stix2_create_bundle.assert_not_called()


def test_failing_query_is_raised_with_its_message(connector):
    connector.dns_client.ns.side_effect = ConnectionError("dns.google.com unreachable")

    with pytest.raises(ConnectionError, match="dns.google.com unreachable"):
        connector._process_message(_message())


def test_other_record_types_are_still_sent_before_the_error_is_raised(connector):
    connector.helper.playbook = None
    connector.dns_client.ns.side_effect = ConnectionError("dns.google.com unreachable")
    connector.dns_client.a.return_value = ["93.184.216.34"]

    with pytest.raises(ConnectionError):
        connector._process_message(_message())

    connector.helper.send_stix2_bundle.assert_called_once()
    connector.helper.stix2_create_bundle.assert_not_called()


def test_playbook_failure_sends_the_original_objects_once_before_raising(connector):
    connector.dns_client.ns.side_effect = ConnectionError("dns.google.com unreachable")
    connector.dns_client.mx.side_effect = ConnectionError("other failure")

    with pytest.raises(ConnectionError, match="dns.google.com unreachable"):
        connector._process_message(_message())

    connector.helper.stix2_create_bundle.assert_called_once_with(STIX_OBJECTS)
    connector.helper.send_stix2_bundle.assert_called_once_with("original bundle")


def test_enrichment_failure_does_not_send_the_original_objects(connector):
    connector.helper.playbook = None
    connector.dns_client.ns.side_effect = ConnectionError("dns.google.com unreachable")

    with pytest.raises(ConnectionError):
        connector._process_message(_message())

    connector.helper.send_stix2_bundle.assert_not_called()


def test_unexpected_error_is_raised_and_sends_the_original_objects(connector):
    connector.dns_client.ns.return_value = ["ns1.example.com"]
    connector._build_nameservers = MagicMock(side_effect=ValueError("bad objects"))

    with pytest.raises(ValueError, match="bad objects"):
        connector._process_message(_message())

    connector.helper.stix2_create_bundle.assert_called_once_with(STIX_OBJECTS)
    connector.helper.send_stix2_bundle.assert_called_once_with("original bundle")


def test_failed_send_is_raised_without_sending_the_original_objects(connector):
    connector.helper.playbook = None
    connector.dns_client.ns.return_value = ["ns1.example.com"]
    connector.helper.send_stix2_bundle.side_effect = TimeoutError("send timed out")

    with pytest.raises(TimeoutError, match="send timed out"):
        connector._process_message(_message())

    connector.helper.send_stix2_bundle.assert_called_once()
    connector.helper.stix2_create_bundle.assert_not_called()


def test_error_before_any_query_sends_the_original_objects(connector):
    with pytest.raises(KeyError):
        connector._process_message({"stix_objects": STIX_OBJECTS})

    connector.helper.send_stix2_bundle.assert_called_once_with("original bundle")


def test_playbook_run_sends_one_bundle_with_the_original_and_new_objects(connector):
    connector.dns_client.ns.return_value = ["ns1.example.com"]
    connector.dns_client.a.return_value = ["93.184.216.34"]

    assert connector._process_message(_message()) == "Done"

    connector.helper.send_stix2_bundle.assert_called_once_with("original bundle")
    connector.helper.stix2_create_bundle.assert_called_once()
    items = connector.helper.stix2_create_bundle.call_args.args[0]
    assert items[0] == STIX_OBJECTS[0]
    assert len(items) == 1 + 4
    assert [o.type for o in items[1:]] == [
        "domain-name",
        "relationship",
        "ipv4-addr",
        "relationship",
    ]


def test_playbook_run_without_records_sends_the_original_objects_once(connector):
    assert connector._process_message(_message()) == "Done"

    connector.helper.stix2_create_bundle.assert_called_once_with(STIX_OBJECTS)
    connector.helper.send_stix2_bundle.assert_called_once_with("original bundle")


def test_playbook_query_failure_sends_one_bundle_then_raises(connector):
    connector.dns_client.ns.side_effect = ConnectionError("dns.google.com unreachable")
    connector.dns_client.a.return_value = ["93.184.216.34"]

    with pytest.raises(ConnectionError, match="dns.google.com unreachable"):
        connector._process_message(_message())

    connector.helper.send_stix2_bundle.assert_called_once_with("original bundle")
    connector.helper.stix2_create_bundle.assert_called_once()
    items = connector.helper.stix2_create_bundle.call_args.args[0]
    assert items[0] == STIX_OBJECTS[0]
    assert len(items) == 1 + 2


def test_playbook_bundle_serializes_mixed_objects_with_the_real_helper(connector):
    connector.helper.stix2_create_bundle.side_effect = (
        OpenCTIConnectorHelper.stix2_create_bundle
    )
    connector.dns_client.ns.return_value = ["ns1.example.com"]
    connector.dns_client.txt.return_value = ["v=spf1 -all"]

    assert connector._process_message(_message()) == "Done"

    connector.helper.send_stix2_bundle.assert_called_once()
    bundle = json.loads(connector.helper.send_stix2_bundle.call_args.args[0])
    assert bundle["type"] == "bundle"
    assert bundle["objects"][0] == STIX_OBJECTS[0]
    assert len(bundle["objects"]) == 1 + 4
    assert [o["type"] for o in bundle["objects"][1:]][1::2] == [
        "relationship",
        "relationship",
    ]
    # the message's own list is not changed
    assert STIX_OBJECTS == [{"type": "domain-name", "value": "example.com"}]


def test_playbook_send_failure_does_not_send_a_second_bundle(connector):
    connector.dns_client.ns.return_value = ["ns1.example.com"]
    connector.helper.send_stix2_bundle.side_effect = TimeoutError("send timed out")

    with pytest.raises(TimeoutError, match="send timed out"):
        connector._process_message(_message())

    connector.helper.stix2_create_bundle.assert_called_once()
    connector.helper.send_stix2_bundle.assert_called_once()
