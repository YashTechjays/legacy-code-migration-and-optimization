"""Throwaway TLS material for the HTTPS stubs (Mode B).

Per run, inside the run's sandbox folder only: a new CA and one certificate per stubbed
host, signed by that CA. The CA's private key is never written anywhere: it lives in
memory while the host certificates are signed and is then dropped, so nothing can sign
with it again. Nothing is added to the host's trust store; only the sandbox containers
are told to trust `ca.pem` (PHP: curl.cainfo / openssl.cafile; Python: SSL_CERT_FILE,
REQUESTS_CA_BUNDLE, CURL_CA_BUNDLE).
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CA_FILE = "ca.pem"
VALID_DAYS = 2  # a run takes minutes; the certs are useless after it
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
_CA_USAGE = x509.KeyUsage(
    digital_signature=True, key_cert_sign=True, crl_sign=True,
    content_commitment=False, key_encipherment=False, data_encipherment=False,
    key_agreement=False, encipher_only=False, decipher_only=False,
)  # fmt: skip


@dataclass(frozen=True)
class TlsFiles:
    folder: Path
    ca: Path
    certs: dict[str, tuple[Path, Path]]  # host -> (cert.pem, key.pem)


def _key() -> rsa.RSAPrivateKey:
    # RSA 2048: the legacy runtimes (PHP 5.6 with OpenSSL 1.0.2) must accept it
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def make_tls(folder: Path, hosts: list[str]) -> TlsFiles:
    """A fresh CA and a leaf certificate per host in `folder` (replacing what was there)."""
    bad = [h for h in hosts if not _HOST.match(h)]
    if bad:
        raise ValueError(f"not a host name: {bad}")
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.pem"):
        old.unlink()  # never reuse an earlier run's material
    now = dt.datetime.now(dt.UTC)
    start, end = now - dt.timedelta(minutes=5), now + dt.timedelta(days=VALID_DAYS)
    ca_key = _key()
    ca_name = _name("lma sandbox CA (throwaway, one run)")
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(end)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(_CA_USAGE, critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), False)
        .sign(ca_key, hashes.SHA256())
    )
    ca_path = folder / CA_FILE
    ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    certs: dict[str, tuple[Path, Path]] = {}
    for host in sorted(set(hosts)):
        key = _key()
        cert = (
            x509.CertificateBuilder()
            .subject_name(_name(host))
            .issuer_name(ca_name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(start)
            .not_valid_after(end)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), False
            )
            .sign(ca_key, hashes.SHA256())
        )
        c, k = folder / f"{host}.pem", folder / f"{host}.key.pem"
        c.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        k.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        k.chmod(0o600)
        certs[host] = (c, k)
    del ca_key  # the CA key never leaves this function
    return TlsFiles(folder, ca_path, certs)


# PHP ini flags that make curl and stream wrappers trust the sandbox CA only.
def php_trust_flags(ca_in_container: str) -> list[str]:
    return ["-d", f"curl.cainfo={ca_in_container}", "-d", f"openssl.cafile={ca_in_container}"]


def python_trust_env(ca_in_container: str) -> dict[str, str]:
    """httpx and urllib read SSL_CERT_FILE, requests reads REQUESTS_CA_BUNDLE."""
    return {k: ca_in_container for k in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE")}
