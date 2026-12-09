"""Signing calls and delegations with an agent's own key (docs/ARCHITECTURE.md, "The envelope").

HMAC-SHA256 over the canonical JSON (sorted keys, no spaces) of the signed fields. The gate's clock (`at`) is
not signed: it is added by the gate, not by the agent.
"""
import hashlib
import hmac
import json

CALL_FIELDS = ("call_id", "agent_id", "key_id", "grant_id", "principal", "tool", "args", "nonce", "delegations")
DELEGATION_FIELDS = ("from_agent", "from_key", "from_grant", "to_agent", "principal", "scope", "nonce")


def canonical(obj, fields):
    return json.dumps({k: obj.get(k) for k in fields}, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _mac(secret_hex, payload):
    return hmac.new(bytes.fromhex(secret_hex), payload, hashlib.sha256).hexdigest()


def sign_call(secret_hex, envelope):
    return _mac(secret_hex, canonical(envelope, CALL_FIELDS))


def sign_delegation(secret_hex, delegation):
    return _mac(secret_hex, canonical(delegation, DELEGATION_FIELDS))


def verify_call(secret_hex, envelope):
    sig = envelope.get("signature")
    return isinstance(sig, str) and hmac.compare_digest(sig, sign_call(secret_hex, envelope))


def verify_delegation(secret_hex, delegation):
    sig = delegation.get("signature")
    return isinstance(sig, str) and hmac.compare_digest(sig, sign_delegation(secret_hex, delegation))
