"""Client sign-off of a report's freshness policy: Ed25519 signatures.

What is signed is a canonical form of the report's policy fields (freshness,
max_staleness_s, vary_by, target_ms, async_over_ms), bound to the project, the report, the
signer's name and the date. Change any of these after signing and the signature no longer
verifies, so the approval is void.

Who may sign: the people in the workspace manifest's `freshness_signers` (name + public
key). The private key stays with the client: `lma policy keygen` and `lma policy sign` run
on the client's machine. The agent has no private key, never signs and never writes an
approval; the ladder only verifies.

The old free-text fields `approved_by` / `approved_on` are informational only: anyone can
type them, so they approve nothing.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

FORMAT = "lma-freshness-policy/1"
SIGNED_FIELDS = ("freshness", "max_staleness_s", "vary_by", "target_ms", "async_over_ms")
SIGNOFF_KEYS = ("signer", "signed_on", "signature")

# Status values (SignoffStatus.state)
VERIFIED = "verified"
NO_ENTRY = "no_entry"  # the report is not in the policy file
UNSIGNED = "unsigned"
MALFORMED = "malformed"  # signoff block present but unusable
UNKNOWN_SIGNER = "unknown_signer"  # name not registered in the manifest
BAD_SIGNATURE = "bad_signature"  # changed after signing, wrong key, or signed elsewhere


class SignoffError(ValueError):
    pass


class SignerLike(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def public_key(self) -> str: ...


@dataclass(frozen=True)
class SignoffStatus:
    state: str
    detail: str
    signer: str | None = None
    signed_on: str | None = None
    key_id: str | None = None
    policy_sha256: str | None = None  # hash of the policy fields in use (no signer data)

    @property
    def approved(self) -> bool:
        return self.state == VERIFIED

    def as_dict(self) -> dict[str, Any]:
        return asdict(self) | {"approved": self.approved}


def _num(x: Any) -> float | None:
    if x is None:
        return None
    f = float(x)
    if not math.isfinite(f):
        raise SignoffError(f"not a finite number: {x!r}")
    return f


def policy_fields(fields: Mapping[str, Any]) -> dict[str, Any]:
    """The signed policy fields in one normal form (numbers as float, vary_by as a sorted
    set), so `target_ms: 1000` and `target_ms: 1000.0` sign the same."""
    return {
        "freshness": str(fields["freshness"]),
        "max_staleness_s": int(fields["max_staleness_s"]),
        "vary_by": sorted({str(d) for d in fields["vary_by"]}),
        "target_ms": _num(fields.get("target_ms")),
        "async_over_ms": _num(fields["async_over_ms"]),
    }


def _dump(doc: dict[str, Any]) -> bytes:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def canonical(
    project: str, report: str, fields: Mapping[str, Any], signer: str, signed_on: str
) -> bytes:
    """The exact bytes a signer signs. Documented so a client can sign with any Ed25519
    tool: compact JSON, keys sorted, ASCII only."""
    return _dump(
        {
            "format": FORMAT,
            "project": project,
            "report": report,
            "policy": policy_fields(fields),
            "signer": signer,
            "signed_on": signed_on,
        }
    )


def policy_sha256(project: str, report: str, fields: Mapping[str, Any]) -> str:
    doc = {"format": FORMAT, "project": project, "report": report}
    return hashlib.sha256(_dump(doc | {"policy": policy_fields(fields)})).hexdigest()


def key_id(public_key_b64: str) -> str:
    return hashlib.sha256(base64.b64decode(public_key_b64)).hexdigest()[:16]


# ------------------------------------------------------------------ client side
def generate_keypair(passphrase: bytes | None = None) -> tuple[bytes, str]:
    """(private key PEM, public key base64). Run by the client; the PEM never leaves them."""
    sk = Ed25519PrivateKey.generate()
    enc: serialization.KeySerializationEncryption = (
        serialization.BestAvailableEncryption(passphrase)
        if passphrase
        else serialization.NoEncryption()
    )
    pem = sk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, enc)
    return pem, public_key_b64(sk)


def public_key_b64(sk: Ed25519PrivateKey) -> str:
    raw = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def load_private_key(pem: bytes, passphrase: bytes | None = None) -> Ed25519PrivateKey:
    sk = serialization.load_pem_private_key(pem, password=passphrase)
    if not isinstance(sk, Ed25519PrivateKey):
        raise SignoffError("the private key is not an Ed25519 key")
    return sk


def sign(
    sk: Ed25519PrivateKey,
    project: str,
    report: str,
    fields: Mapping[str, Any],
    signer: str,
    signed_on: str,
) -> dict[str, str]:
    """The `signoff` block for one report entry (client side only)."""
    if not signer.strip() or not signed_on.strip():
        raise SignoffError("signer and signed_on must not be empty")
    sig = sk.sign(canonical(project, report, fields, signer, signed_on))
    return {"signer": signer, "signed_on": signed_on, "signature": base64.b64encode(sig).decode()}


# ------------------------------------------------------------------ verification
def verify(
    project: str,
    report: str,
    fields: Mapping[str, Any],
    signoff: Any,
    signers: Iterable[SignerLike],
) -> SignoffStatus:
    """Approved only if the signoff block's signature verifies, under a key registered for
    the named signer, over THIS project, report and policy fields."""
    digest = policy_sha256(project, report, fields)
    if signoff is None:
        return SignoffStatus(UNSIGNED, "no signature", policy_sha256=digest)
    if not isinstance(signoff, Mapping) or set(signoff) != set(SIGNOFF_KEYS):
        return SignoffStatus(
            MALFORMED,
            f"signoff must have exactly {', '.join(SIGNOFF_KEYS)}",
            policy_sha256=digest,
        )
    who, when = str(signoff["signer"] or ""), str(signoff["signed_on"] or "")
    try:
        sig = base64.b64decode(str(signoff["signature"]), validate=True)
    except (binascii.Error, ValueError):
        return SignoffStatus(MALFORMED, "signature is not base64", who, when, None, digest)
    keys = [s.public_key for s in signers if s.name == who]
    if not keys:
        return SignoffStatus(
            UNKNOWN_SIGNER,
            f"{who!r} is not a registered freshness signer in the workspace manifest",
            who,
            when,
            None,
            digest,
        )
    msg = canonical(project, report, fields, who, when)
    for k in keys:
        pk = Ed25519PublicKey.from_public_bytes(base64.b64decode(k))
        try:
            pk.verify(sig, msg)
        except InvalidSignature:
            continue
        return SignoffStatus(VERIFIED, f"signed by {who} on {when}", who, when, key_id(k), digest)
    return SignoffStatus(
        BAD_SIGNATURE,
        f"the signature does not match this policy under {who}'s registered key: the policy "
        "was changed after signing, signed for another report or project, or signed with "
        "another key",
        who,
        when,
        None,
        digest,
    )
