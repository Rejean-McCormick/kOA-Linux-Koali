from __future__ import annotations

import ast
import importlib
import inspect
import json
import sys
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any, Mapping

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "integrations/koa-spaces/adapter/src"
PACKAGE = "koa_spaces_adapter"
CONTRACT = ROOT / "docs/contracts/subsystems/koa-spaces.subsystem.json"
DEPENDENCY = "B-0062"
EXPECTED_MODULES = ('bootstrap', 'client', 'health', 'capabilities', 'receipts', 'space_activation', 'module_manifest', 'host_bridge', 'route_bridge')


class ContractTransportDouble:
    """In-memory transport; no external subsystem implementation is loaded."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Mapping[str, Any], float]] = []
        self.failure: BaseException | None = None

    def request(self, operation: str, payload: Mapping[str, Any], *, timeout_seconds: float):
        self.calls.append((operation, dict(payload), timeout_seconds))
        if self.failure is not None:
            raise self.failure
        return {"contract_version": "1.0.0", "status": "unavailable", "reason_code": "DOUBLE_NO_RESULT"}

    def invoke(self, operation: str, payload: Mapping[str, Any], *, timeout_seconds: float):
        return self.request(operation, payload, timeout_seconds=timeout_seconds)


def _require_source(*, skip_if_missing: bool = False) -> Path:
    if not SRC.exists():
        message = f"{DEPENDENCY} is required before B-0110: missing {SRC}"
        if skip_if_missing:
            pytest.skip(message)
        raise AssertionError(message)
    return SRC


def _import_public_package():
    _require_source(skip_if_missing=True)
    sys.path.insert(0, str(SRC))
    return importlib.import_module(PACKAGE)


def _check_local_stream_only(tree: ast.AST) -> None:
    """Allow one explicit Unix stream constructor, with no other socket use."""
    required = ast.parse("socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)", mode="eval").body
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and ast.dump(node) == ast.dump(required)
    ]
    assert len(calls) == 1
    permitted = set(ast.walk(calls[0]))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "socket":
            assert node in permitted
        if isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] != "socket"
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] == "socket":
                    assert alias.name == "socket" and alias.asname is None


def _imports_and_text() -> tuple[set[str], str]:
    imports: set[str] = set()
    text_parts: list[str] = []
    root = _require_source(skip_if_missing=True)
    legacy = root / PACKAGE / "unix_transport.py"
    assert legacy.is_file()
    for source in sorted(root.rglob("*.py")):
        text = source.read_text(encoding="utf-8")
        text_parts.append(text)
        tree = ast.parse(text, filename=str(source))
        if source == legacy:
            _check_local_stream_only(tree)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    if isinstance(node, ast.ImportFrom):
                        target = (node.module or "") + "." + alias.name
                    else:
                        target = alias.name
                    assert "unix_transport" not in target.split("."), source
                    name = target.lstrip(".").split(".")[0]
                    if name == "socket" and source == legacy:
                        continue  # Validated above, including aliases and all uses.
                    imports.add(name)
    return imports, "\n".join(text_parts)


def test_required_dependency_is_present() -> None:
    _require_source()


def test_canonical_subsystem_boundary() -> None:
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert contract["subsystem_id"] == "koa_spaces"
    boundary = contract["boundary_rules"]
    assert boundary["direct_cross_subsystem_writes"] == "prohibited"
    assert boundary["undeclared_substitution"] == "prohibited"
    assert boundary["internal_behavior_duplication"] == "prohibited"
    assert contract["optional"] is True and contract["replaceable"] is True
    assert contract["authority"] == "non_authoritative_presentation"
    assert boundary["presentation_grants_authority"] is False
    assert boundary["menu_visibility_is_authorization"] is False
    assert boundary["replacement_preserves_business_state"] is True


def test_public_adapter_exposes_an_injectable_contract_transport() -> None:
    api = _import_public_package()
    assert callable(getattr(api, "bootstrap_adapter", None))
    transport_types = [getattr(api, name) for name in dir(api) if name.endswith("Transport")]
    client_types = [getattr(api, name) for name in dir(api) if name.endswith("Client") and inspect.isclass(getattr(api, name))]
    assert transport_types, "public package must export a transport protocol"
    assert client_types, "public package must export a client"
    client_signature = inspect.signature(client_types[0])
    assert "transport" in client_signature.parameters
    double = ContractTransportDouble()
    assert callable(double.request) and callable(double.invoke)


def test_declared_specialized_modules_exist_and_do_not_vendor_the_subsystem() -> None:
    source_root = _require_source(skip_if_missing=True) / PACKAGE
    for module in EXPECTED_MODULES:
        assert (source_root / f"{module}.py").is_file(), module
    imports, text = _imports_and_text()
    forbidden = {"requests", "httpx", "socket", "sqlite3", "subprocess", "psycopg", "sqlalchemy"}
    assert imports.isdisjoint(forbidden)
    assert "subsystems.koa_spaces" not in text


def test_health_and_degradation_are_explicit_surfaces() -> None:
    source_root = _require_source(skip_if_missing=True) / PACKAGE
    health = (source_root / "health.py").read_text(encoding="utf-8").lower()
    capabilities = (source_root / "capabilities.py").read_text(encoding="utf-8").lower()
    assert "health" in health and any(token in health for token in ("degraded", "unavailable", "blocked"))
    assert "capabil" in capabilities and any(token in capabilities for token in ("unavailable", "disabled", "degraded"))
    assert "except exception:\n        pass" not in health


@pytest.mark.parametrize("other", [
    "socket.socket(socket.AF_INET, socket.SOCK_STREAM)",
    "socket.create_connection(('localhost', 9000))",
    "import socket as alias",
    "from socket import create_connection",
])
def test_legacy_ipc_rule_rejects_an_additional_socket_operation(other: str) -> None:
    tree = ast.parse("socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)\n" + other)
    with pytest.raises(AssertionError):
        _check_local_stream_only(tree)


def test_bootstrap_requires_injected_transport() -> None:
    api = _import_public_package()
    with pytest.raises(ValueError, match="transport is required"):
        api.bootstrap_adapter()


@pytest.mark.parametrize("side", ["host", "legacy"])
def test_transport_closes_failed_unix_connection(side: str) -> None:
    from importlib.util import module_from_spec, spec_from_file_location
    from unittest.mock import patch

    if side == "host":
        path = ROOT / "host/adapters/koa_spaces_unix_transport.py"
        spec = spec_from_file_location("_spaces_host_for_test", path)
        assert spec is not None and spec.loader is not None
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
    else:
        _import_public_package()
        module = importlib.import_module(PACKAGE + ".unix_transport")
        assert module.UnixHttpTransport("/run/synthetic.sock").socket_path == "/run/synthetic.sock"
    _check_local_stream_only(ast.parse(Path(module.__file__).read_text(encoding="utf-8")))
    connection = module._UnixHTTPConnection("/run/synthetic.sock", 1.5)
    with patch.object(module, "socket") as api:
        sock = api.socket.return_value
        sock.connect.side_effect = TimeoutError("synthetic")
        with pytest.raises(TimeoutError):
            connection.connect()
        api.socket.assert_called_once_with(api.AF_UNIX, api.SOCK_STREAM)
        sock.connect.assert_called_once_with("/run/synthetic.sock")
        sock.close.assert_called_once_with()
        assert connection.sock is None
