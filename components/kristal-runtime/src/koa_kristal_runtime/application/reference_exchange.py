"""Explicit, read-only Framework v6 reference intake for a candidate Runtime Pack."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from hashlib import sha256
from typing import Any

from ..api.models import RuntimePackValidationRequest
from ..ports import SignatureVerifier
from . import ApplicationError, canonical_json, validate_artifact_structure
from .admit_artifact import AdmissionResult, AdmitArtifact

PROFILE = "kristal.framework.state-exchange/1.0.0"
SOURCE_SCHEMA = "8f3df9a93d6a7c0ca8d7143946ed6f2009ae6d6b5105b8e7d7e873b5288e807c"
EXCHANGE_SCHEMA = "8f6c4f0e137bc6277ac61ff8a78620b0e67001c3550229d836fbab2fcf74959a"
PACK_SCHEMA = "b185d6791f6e76a405045b10f335d7e89a527e794800c4143f929e499d84d20c"
PAYLOAD_PATH = "reference/state-exchange.json"
MAX_BYTES = 1_048_576


def _digest(data: bytes) -> str:
    return "sha256:" + sha256(data).hexdigest()


def reference_signature_message(pack: Mapping[str, Any]) -> bytes:
    """Bind the full candidate to this profile, including its provenance and policy fields."""
    unsigned = {key: value for key, value in pack.items() if key != "signatures"}
    return PROFILE.encode("ascii") + b"\x00" + canonical_json(unsigned)


def _check_schema(raw: bytes, expected: str, value: Any) -> None:
    if sha256(raw).hexdigest() != expected:
        raise ApplicationError("reference_schema_drift", "Schema differs from the local pin")
    try:
        from jsonschema import Draft202012Validator, FormatChecker, ValidationError
    except ImportError as exc:
        raise ApplicationError(
            "reference_validator_missing", "Schema validation unavailable"
        ) from exc
    try:
        Draft202012Validator(json.loads(raw), format_checker=FormatChecker()).validate(value)
    except ValidationError as exc:
        raise ApplicationError("reference_schema_invalid", "Value fails the pinned schema") from exc


def read_reference(payload: bytes, *, source_schema: bytes, exchange_schema: bytes) -> dict:
    """Return the intact source state after checking the index and both schema pins."""
    if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_BYTES:
        raise ApplicationError("reference_size_invalid", "Expected a bounded byte string")
    try:
        document = json.loads(payload.decode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise ApplicationError("reference_invalid", "Invalid UTF-8 JSON") from exc
    try:
        canonical = canonical_json(document)
    except RecursionError as exc:
        raise ApplicationError("reference_invalid", "Reference nesting exceeds the limit") from exc
    if canonical != payload:
        raise ApplicationError("reference_invalid", "Expected canonical JSON with unique keys")
    _check_schema(exchange_schema, EXCHANGE_SCHEMA, document)
    state = document["state"]
    _check_schema(source_schema, SOURCE_SCHEMA, state)
    if (
        document["profile"] != PROFILE
        or document["source_schema_sha256"] != SOURCE_SCHEMA
        or "hash_target_policy" in state
    ):
        raise ApplicationError("reference_profile_invalid", "Expected the Framework v6 profile")
    if not state["applicability"]["domain"].strip():
        raise ApplicationError("reference_scope_invalid", "Missing source domain")
    target = {k: v for k, v in state.items() if k not in {"state_id", "content_hash", "signatures"}}
    identity = _digest(canonical_json(target))
    if state["state_id"] != identity or state["content_hash"] != {
        "alg": "sha256",
        "value": identity[7:],
    }:
        raise ApplicationError("reference_identity_invalid", "Source identity mismatch")
    expected = []
    for assertion in state["assertions"]:
        subject = assertion["statement"]["subject"]
        if (
            set(subject) != {"kind", "id"}
            or subject["kind"] != "item"
            or not re.fullmatch(r"urn:[a-z0-9][a-z0-9-]*:[A-Za-z0-9._~:-]+", subject["id"])
        ):
            raise ApplicationError("reference_subject_invalid", "Ambiguous item identity")
        expected.append({"iri": subject["id"]})
    if expected != document["subjects"]:
        raise ApplicationError("reference_subject_invalid", "Subject index differs from the source")
    return state


def admit_reference_pack(
    pack: Mapping[str, Any],
    payload: bytes,
    *,
    source_schema: bytes,
    exchange_schema: bytes,
    pack_schema: bytes,
    verifier: SignatureVerifier,
    admission: AdmitArtifact,
    actor_context: Mapping[str, Any],
    request_id: str,
) -> AdmissionResult:
    """Require a trusted signature and policy admission before storing a reference candidate."""
    state = read_reference(payload, source_schema=source_schema, exchange_schema=exchange_schema)
    # Work from a detached snapshot so the caller cannot swap the verified document.
    pack = json.loads(canonical_json(pack))
    _check_schema(pack_schema, PACK_SCHEMA, pack)
    RuntimePackValidationRequest(request_id, request_id, pack)
    ref = validate_artifact_structure(pack)
    manifest = pack["manifest"]
    entries = manifest["entries"]
    materials = pack["provenance"]["source_materials"]
    if (
        pack["lifecycle"] != {"status": "candidate"}
        or len(entries) != 1
        or entries[0]
        != {
            "path": PAYLOAD_PATH,
            "role": "reference_data",
            "media_type": "application/json",
            "required": True,
            "digest": _digest(payload),
            "size_bytes": len(payload),
        }
        or manifest["manifest_digest"] != _digest(canonical_json(entries))
        or ref.content_digest != _digest(canonical_json(manifest) + payload)
        or len(materials) != 1
        or materials[0].get("source_ref") != state["state_id"]
        or materials[0]["digest"] != _digest(payload)
    ):
        raise ApplicationError("reference_pack_invalid", "Candidate and reference bytes differ")
    signatures = pack.get("signatures", [])
    if not signatures or any(item["signed_digest"] != ref.content_digest for item in signatures):
        raise ApplicationError("artifact_untrusted", "Missing or unbound signature")
    # The configured trust provider must verify reference_signature_message, not just the payload.
    checked = canonical_json(pack)
    result = verifier.verify(pack, signatures)
    if checked != canonical_json(pack):
        raise ApplicationError("reference_pack_invalid", "Pack changed during verification")
    if not (
        result.identity_valid
        and result.digest_valid
        and result.provenance_valid
        and result.signatures_valid
        and result.trusted
    ):
        raise ApplicationError("artifact_untrusted", "Trusted signature required")
    return admission(pack, actor_context=actor_context, request_id=request_id)
