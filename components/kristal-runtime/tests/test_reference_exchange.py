"""Reference exchange tests. The full cross-owner run uses an explicit Framework checkout."""

from copy import deepcopy
from hashlib import sha256

import pytest

from koa_kristal_runtime.application import ApplicationError, canonical_json
from koa_kristal_runtime.application import reference_exchange as exchange


def _payload():
    state = {
        "schema_version": "6.0",
        "artifact_type": "kristal_state",
        "artifact_status": "working",
        "created_at": "2026-10-01T12:00:00Z",
        "applicability": {"domain": "technology"},
        "assertions": [
            {
                "statement": {
                    "subject": {"kind": "item", "id": "urn:test:subject"},
                    "predicate": "has_property",
                    "object": {"kind": "string", "value": "synthetic"},
                }
            }
        ],
        "provenance": [{"source": "synthetic"}],
    }
    digest = sha256(canonical_json(state)).hexdigest()
    state.update(state_id="sha256:" + digest, content_hash={"alg": "sha256", "value": digest})
    return {
        "profile": exchange.PROFILE,
        "source_schema_sha256": exchange.SOURCE_SCHEMA,
        "state": state,
        "subjects": [{"iri": "urn:test:subject"}],
    }


def test_pinned_schemas_and_duplicate_keys_fail_closed():
    for body in (b'{"x":1,"x":2}', b'{"x": 1}', b"\xff", b""):
        with pytest.raises(ApplicationError):
            exchange.read_reference(body, source_schema=b"", exchange_schema=b"")
    with pytest.raises(ApplicationError, match="local pin"):
        exchange.read_reference(
            canonical_json(_payload()), source_schema=b"", exchange_schema=b"{}"
        )


def test_exact_subject_and_state_binding(monkeypatch):
    # Isolate the identity checks from the external schema files.
    monkeypatch.setattr(exchange, "_check_schema", lambda *args: None)
    original = _payload()

    def parse(data):
        return exchange.read_reference(canonical_json(data), source_schema=b"", exchange_schema=b"")

    assert parse(original) == original["state"]
    for key, value in (
        ("applicability", {"domain": "other"}),
        ("provenance", []),
        ("assertions", []),
    ):
        changed = deepcopy(original)
        changed["state"][key] = value
        with pytest.raises(ApplicationError, match="identity"):
            parse(changed)
    changed = deepcopy(original)
    changed["subjects"][0]["iri"] = "urn:test:different"
    with pytest.raises(ApplicationError, match="index"):
        parse(changed)
    changed = deepcopy(original)
    changed["state"]["hash_target_policy"] = {"exclude_fields": []}
    with pytest.raises(ApplicationError, match="Framework"):
        parse(changed)
