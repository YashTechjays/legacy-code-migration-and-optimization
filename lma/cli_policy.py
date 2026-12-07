"""CLI: `lma policy draft | keygen | sign | verify` (client sign-off of the per-report
freshness policy, optimization ladder (d) cache / (e) pre-generation). Registered on the
main app in lma/cli.py.

Who runs what:
- `draft` and `verify`: the migration team (read-only on the policy's approval).
- `keygen` and `sign`: the CLIENT, on the client's machine, with the client's private key.
  The private key never goes to the migration team or into a repo. The agent has no
  private key: it cannot sign and never writes an approval.
"""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer
import yaml
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from lma.config import get_settings

console = Console()
REPO_ROOT = Path(__file__).resolve().parents[1]
policy_app = typer.Typer(
    no_args_is_help=True, help="Freshness policy sign-off (draft, keygen, sign, verify)."
)
Target = Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")]


def _policy_path(target: Path, policy: Path | None) -> Path:
    if policy is not None:
        return policy
    return (target if target.is_dir() else target.parent) / "optimization-policy.yaml"


def _passphrase(env: str | None) -> bytes | None:
    if not env:
        return None
    v = os.environ.get(env)
    if not v:
        raise typer.BadParameter(f"environment variable {env} is empty")
    return v.encode()


@policy_app.command("draft")
def draft(
    target: Target,
    report: Annotated[list[str], typer.Option(help="report name (repeatable)")],
    policy: Annotated[
        Path | None, typer.Option(help="current policy (its values are carried over)")
    ] = None,
    results: Annotated[
        Path | None,
        typer.Option(help="ladder results root (default: <workspace>/<project>/optimize)"),
    ] = None,
    out: Annotated[
        Path | None, typer.Option(help="output folder (default: <workspace>/<project>/policy)")
    ] = None,
) -> None:
    """Write a policy draft (YAML) and a one-page plain-language sign-off sheet (Markdown)
    from the graph (tables read = invalidation events, writers) and the ladder results."""
    from lma.graph.build import build_project
    from lma.optimize.draft import draft_policy
    from lma.planning.run import load_target

    m = load_target(target, get_settings().lma_workspace_root)
    g, _ = build_project(m)
    root = results or (m.workspace_root / m.project / "optimize")
    cur = _policy_path(target, policy)
    try:
        y, sheet, _ = draft_policy(m, g, report, root, cur if cur.is_file() else None)
    except ValueError as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    dest = (out or (m.workspace_root / m.project / "policy")).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "freshness-policy-draft.yaml").write_text(y, encoding="utf-8")
    (dest / "freshness-signoff-sheet.md").write_text(sheet, encoding="utf-8")
    console.print(sheet)
    console.print(f"written: {dest}/freshness-policy-draft.yaml, freshness-signoff-sheet.md")


@policy_app.command("keygen")
def keygen(
    name: Annotated[str, typer.Option(help="the signer's name, as it goes in the manifest")],
    out: Annotated[Path, typer.Option(help="folder for the private key (client side)")],
    passphrase_env: Annotated[
        str | None, typer.Option(help="encrypt the private key with the passphrase in this env var")
    ] = None,
) -> None:
    """CLIENT SIDE. Create an Ed25519 key pair. The private key file stays with the client;
    only the public key goes into the workspace manifest (`freshness_signers`)."""
    from lma.optimize.signoff import generate_keypair, key_id

    out = out.resolve()
    if out == REPO_ROOT or REPO_ROOT in out.parents:
        raise typer.BadParameter("refusing to write a private key inside the LMA repository")
    out.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "signer"
    f = out / f"{slug}.ed25519.pem"
    if f.exists():
        raise typer.BadParameter(f"{f} exists; not overwriting a key")
    pem, pub = generate_keypair(_passphrase(passphrase_env))
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(pem)
    console.print(f"private key (keep it, never send it): {f}")
    console.print(f"key id: {key_id(pub)}")
    console.print("add this to the workspace manifest:")
    console.print(
        yaml.safe_dump({"freshness_signers": [{"name": name, "public_key": pub}]}, sort_keys=False),
        markup=False,
    )


@policy_app.command("sign")
def sign_cmd(
    target: Target,
    report: Annotated[str, typer.Option(help="the report to sign")],
    key: Annotated[Path, typer.Option(exists=True, help="the client's private key (PEM)")],
    signer: Annotated[str, typer.Option(help="signer name, as registered in the manifest")],
    policy: Annotated[Path | None, typer.Option(help="policy file (default: target's)")] = None,
    signed_on: Annotated[str | None, typer.Option(help="date (default: today, UTC)")] = None,
    passphrase_env: Annotated[str | None, typer.Option(help="env var with the passphrase")] = None,
    yes: Annotated[bool, typer.Option(help="do not ask for confirmation")] = False,
) -> None:
    """CLIENT SIDE. Sign one report's policy with the client's private key. The signature
    covers project, report, freshness, max_staleness_s, vary_by, target_ms, async_over_ms,
    signer and date: changing any of them later voids it."""
    from lma.optimize.policy import PolicyError, parse_entry
    from lma.optimize.signoff import key_id, load_private_key, public_key_b64, sign
    from lma.planning.run import load_target

    m = load_target(target, get_settings().lma_workspace_root)
    path = _policy_path(target, policy)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entry = (raw.get("reports") or {}).get(report)
    if not isinstance(entry, dict):
        raise typer.BadParameter(f"{report} is not in {path}")
    try:
        p = parse_entry(report, entry, str(path))
    except PolicyError as e:
        raise typer.BadParameter(str(e)) from e
    sk = load_private_key(key.read_bytes(), _passphrase(passphrase_env))
    pub = public_key_b64(sk)
    reg = [s for s in m.freshness_signers if s.name == signer]
    if not any(s.public_key == pub for s in reg):
        console.print(
            f"[yellow]warning: {escape(signer)} with key {key_id(pub)} is not registered in the "
            "manifest; the ladder will not accept this signature until it is.[/]"
        )
    when = signed_on or datetime.now(UTC).date().isoformat()
    console.print(
        f"You approve for project {m.project}, report {report}: freshness {p.freshness}"
        + (f" ({p.max_staleness_s} s)" if p.freshness == "max_staleness" else "")
        + f", shared per {'+'.join(sorted(p.vary_by))}, target {p.target_ms} ms, async above "
        f"{p.async_over_ms} ms; signed by {signer} on {when}.",
        markup=False,
    )
    if not yes and typer.prompt("Type the report name to sign") != report:
        console.print("[red]not signed[/]")
        raise typer.Exit(1)
    entry["signoff"] = sign(sk, m.project, report, p.fields(), signer, when)
    path.write_text(
        f"# Signed by {signer} on {when} with `lma policy sign` (report {report}).\n"
        + yaml.safe_dump(raw, sort_keys=False, allow_unicode=True, width=100),
        encoding="utf-8",
    )
    console.print(f"signed {report} in {path}")


@policy_app.command("verify")
def verify_cmd(
    target: Target,
    policy: Annotated[Path | None, typer.Option(help="policy file (default: target's)")] = None,
) -> None:
    """Show, per report in the policy file, whether its sign-off verifies against the
    registered signers (what the ladder will do with it)."""
    from lma.optimize.policy import PolicyError, load_policy, read_entries
    from lma.planning.run import load_target

    m = load_target(target, get_settings().lma_workspace_root)
    path = _policy_path(target, policy)
    t = Table("report", "approved", "state", "detail")
    for rep in sorted(read_entries(path)):
        try:
            p = load_policy(path, rep, project=m.project, signers=m.freshness_signers)
        except PolicyError as e:
            t.add_row(rep, "no", "refused", escape(str(e)))
            continue
        st = p.status
        state, detail = (st.state, st.detail) if st else ("not verified", "")
        t.add_row(rep, "yes" if p.approved else "no", state, escape(detail))
    console.print(t)


def register(app: typer.Typer) -> None:
    app.add_typer(policy_app, name="policy")
