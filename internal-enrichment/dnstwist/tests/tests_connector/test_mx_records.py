from unittest.mock import MagicMock, patch

from lib import DnsTwistConnector

ENTITY_ID = "domain-name--6d1b7c9e-3f2a-5b7e-8c1d-2a4f6e8b0c11"


def _run_enrichment(item: dict):
    """Run `dns_twist_enrichment` with a single mocked permutation."""
    connector = object.__new__(DnsTwistConnector)
    connector.helper = MagicMock()
    connector.helper.stix2_create_bundle.side_effect = lambda objects: objects
    connector.helper.send_stix2_bundle.return_value = [object()]
    connector.config = MagicMock()
    connector.dictonaries_path = "/tmp"
    connector.total_threads = 1
    connector.entity_id = ENTITY_ID

    with (
        patch("lib.connector.dnstwist.run", return_value=[item]),
        patch("lib.connector.time.sleep"),
    ):
        result = connector.dns_twist_enrichment({"value": "example.com"})
    objects = connector.helper.stix2_create_bundle.call_args.args[0]
    return result, objects


def _of_type(objects, type_):
    return [o for o in objects if o["type"] == type_]


def test_mx_equal_to_permutation_does_not_crash():
    # Given: A permutation whose only MX record is the permutation itself
    item = {"domain": "examp1e.com", "dns_mx": ["examp1e.com"]}

    # When: The enrichment runs
    result, objects = _run_enrichment(item)

    # Then: It succeeds, creates no MX relationship and records the MX in the description
    assert result == "Success"
    assert len(_of_type(objects, "relationship")) == 1
    assert {o["value"] for o in _of_type(objects, "domain-name")} == {"examp1e.com"}
    last_domain = _of_type(objects, "domain-name")[-1]
    assert "- **MX_RECORDS**: examp1e.com" in last_domain["x_opencti_description"]


def test_mx_equal_to_permutation_after_other_mx_does_not_duplicate():
    # Given: A permutation with another MX record followed by itself
    item = {"domain": "examp1e.com", "dns_mx": ["mail.examp1e.com", "examp1e.com"]}

    # When: The enrichment runs
    result, objects = _run_enrichment(item)

    # Then: The first MX object and its relationship are added only once
    assert result == "Success"
    mx_objects = [
        o for o in _of_type(objects, "domain-name") if o["value"] == "mail.examp1e.com"
    ]
    assert len(mx_objects) == 1
    resolves_to = [
        o
        for o in _of_type(objects, "relationship")
        if o["relationship_type"] == "resolves-to"
    ]
    assert len(resolves_to) == 1


def test_mx_records_other_than_permutation_still_added():
    # Given: A permutation with an unrelated MX record
    item = {"domain": "examp1e.com", "dns_mx": ["mail.examp1e.com"]}

    # When: The enrichment runs
    result, objects = _run_enrichment(item)

    # Then: The MX domain, its relationship and description entry are present
    assert result == "Success"
    mx_objects = [
        o for o in _of_type(objects, "domain-name") if o["value"] == "mail.examp1e.com"
    ]
    assert len(mx_objects) == 1
    resolves_to = [
        o
        for o in _of_type(objects, "relationship")
        if o["relationship_type"] == "resolves-to"
    ]
    assert len(resolves_to) == 1
    last_domain = _of_type(objects, "domain-name")[-1]
    assert "- **MX**: mail.examp1e.com" in last_domain["x_opencti_description"]
