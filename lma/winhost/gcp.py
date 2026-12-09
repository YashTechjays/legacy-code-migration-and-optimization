"""Windows host on Google Compute Engine, through the gcloud CLI (no SDK dependency).

Safety, per run:
  - every gcloud command names the project and zone explicitly (`--project=`, `--zone=`);
    the gcloud default configuration is never read or changed (no `config` commands)
  - an ed25519 key made for this run only, deleted at the end; SSH only, never RDP
  - two firewall rules on this VM's own network tag: allow tcp:22 from the operator's
    IP /32 (priority 100), deny all other ingress (priority 200, above the default
    network's allow-ssh / allow-rdp rules at 65534)
  - labels lma=run, lma-run=<id>, lma-expires=<unix time>; `--max-run-duration` with
    `--instance-termination-action=DELETE` makes Compute Engine delete the VM itself if
    this process dies; `cleanup` deletes lma=run VMs past lma-expires
  - no service account on the VM (client code on it gets no Google credentials)
  - client code goes over scp and lives only on the VM's boot disk, deleted with the VM
"""

from __future__ import annotations

import ipaddress
import json
import secrets
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.winhost.base import CleanupReport, HostError, RemoteResult, Session, sigterm_raises
from lma.winhost.config import WinHostConfig
from lma.winhost.cost import estimate
from lma.winhost.runner import Background, Completed, Runner, show
from lma.winhost.scripts import (
    BAKE_DONE,
    BAKE_FAILED,
    READY,
    SCRIPT_ENDED,
    SSH_USER,
    bake_script,
    startup_script,
)

IP_SERVICE = "https://checkip.amazonaws.com"
SSH_SPECIALIZE = "googet -noconfirm=true install google-compute-engine-ssh"  # GCP Windows SSH doc
TAR_EXCLUDES = (".git", "bin", "obj", ".vs", "packages", "node_modules", "TestResults")
GOLDEN_PREFIX = "lma-winhost"
_LAN = [ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                                           "100.64.0.0/10")]  # fmt: skip


class _SshTunnel:
    def __init__(self, bg: Background, local_port: int) -> None:
        self.bg = bg
        self.local_port = local_port

    def close(self) -> None:
        self.bg.stop()


class GcpHost:
    def __init__(
        self,
        cfg: WinHostConfig,
        runner: Runner,
        *,
        work_root: Path,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.time,
        boot_timeout_s: int = 1800,
        bake_timeout_s: int = 3 * 3600,
    ) -> None:
        bad = cfg.problems()
        if bad:
            raise HostError("Windows host configuration: " + "; ".join(bad))
        self.cfg = cfg
        self.runner = runner
        self.work_root = work_root
        self.sleep = sleep
        self.clock = clock
        self.boot_timeout_s = boot_timeout_s
        self.bake_timeout_s = bake_timeout_s
        self.label = f"gcp:{cfg.project}/{cfg.zone} {cfg.machine_type}"

    # ------------------------------------------------------------------ commands
    def gcloud(self, *args: str, zone: bool = True) -> list[str]:
        """A gcloud argv with the project (and zone) always explicit."""
        if args and args[0] == "config":
            raise HostError("lma never runs `gcloud config` (the default project is not used)")
        argv = ["gcloud", *args, f"--project={self.cfg.project}"]
        if zone:
            argv.append(f"--zone={self.cfg.zone}")
        return argv

    def _run(self, s: Session | None, argv: list[str], *, timeout: int = 600,
             check: bool = True) -> Completed:  # fmt: skip
        out = self.runner.run(argv, timeout=timeout)
        if s is not None:
            s.log.append({"cmd": show(argv), "rc": out.returncode, "seconds": out.seconds})
        if check and not out.ok:
            raise HostError(f"{show(argv[:4])} ... failed ({out.returncode}): "
                            f"{(out.stderr or out.stdout).strip()[-400:]}")  # fmt: skip
        return out

    def ssh_base(self, s: Session) -> list[str]:
        if s.key is None or not s.ip:
            raise HostError("no SSH key or address for this session (not up)")
        return ["-i", str(s.key), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
                "-o", "StrictHostKeyChecking=accept-new",
                "-o", f"UserKnownHostsFile={s.work / 'known_hosts'}",
                "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=30"]  # fmt: skip

    def ssh(self, s: Session, remote_cmd: str) -> list[str]:
        return ["ssh", *self.ssh_base(s), f"{SSH_USER}@{s.ip}", remote_cmd]

    # -O: the legacy scp protocol. The image's OpenSSH has no sftp-server.exe, so the
    # default SFTP mode of a current scp client ends with "Connection closed".
    def scp_to(self, s: Session, local: Path, remote: str) -> list[str]:
        return ["scp", "-O", *self.ssh_base(s), str(local), f"{SSH_USER}@{s.ip}:{remote}"]

    def scp_from(self, s: Session, remote: str, local: Path) -> list[str]:
        return ["scp", "-O", *self.ssh_base(s), f"{SSH_USER}@{s.ip}:{remote}", str(local)]

    # ------------------------------------------------------------------ names
    def new_session(self, purpose: str, prefix: str = "lma-run") -> Session:
        stamp = datetime.fromtimestamp(self.clock(), UTC).strftime("%Y%m%d-%H%M%S")
        run_id = f"{stamp}-{secrets.token_hex(2)}"
        expires = int(self.clock()) + self.cfg.max_minutes * 60
        work = (self.work_root / run_id).resolve()
        labels = {"lma": "run" if prefix == "lma-run" else "bake", "lma-run": run_id,
                  "lma-expires": str(expires), "lma-purpose": _label(purpose)}  # fmt: skip
        return Session(run_id, f"{prefix}-{run_id}", purpose, work, labels=labels)

    def image_args(self, *, golden: bool) -> list[str]:
        if golden and self.cfg.golden_family:
            return [f"--image-family={self.cfg.golden_family}",
                    f"--image-project={self.cfg.project}"]  # fmt: skip
        return [f"--image-family={self.cfg.image_family}",
                f"--image-project={self.cfg.image_project}"]  # fmt: skip

    def operator_cidr(self, s: Session | None = None) -> str:
        if self.cfg.operator_cidr:
            net = ipaddress.ip_network(self.cfg.operator_cidr, strict=False)
        else:
            out = self._run(s, ["curl", "-4", "-s", "--max-time", "15", IP_SERVICE])
            try:
                net = ipaddress.ip_network(out.stdout.strip() + "/32")
            except ValueError as e:
                raise HostError(f"could not read this machine's public IP: {e}") from e
        local = (
            net.is_loopback
            or net.is_link_local
            or (isinstance(net, ipaddress.IPv4Network) and any(net.subnet_of(p) for p in _LAN))
        )
        if net.num_addresses > 256 or local:
            raise HostError(f"operator range {net} is too wide or not public: SSH stays closed")
        return str(net)

    def firewall_cmds(self, s: Session, cidr: str) -> list[list[str]]:
        tag = s.vm
        allow, deny = f"{s.vm}-ssh", f"{s.vm}-deny"
        s.firewall = [allow, deny]
        common = [f"--network={self.cfg.network}", "--direction=INGRESS",
                  f"--target-tags={tag}"]  # fmt: skip
        return [
            self.gcloud("compute", "firewall-rules", "create", allow, *common,
                        "--priority=100", "--action=ALLOW", "--rules=tcp:22",
                        f"--source-ranges={cidr}",
                        "--description=lma run: SSH from the operator only", zone=False),
            self.gcloud("compute", "firewall-rules", "create", deny, *common,
                        "--priority=200", "--action=DENY", "--rules=all",
                        "--source-ranges=0.0.0.0/0",
                        "--description=lma run: no other ingress (no RDP, no WinRM)",
                        zone=False),
        ]  # fmt: skip

    def create_cmd(self, s: Session, files: dict[str, Path], *, golden: bool,
                   minutes: int | None = None) -> list[str]:  # fmt: skip
        labels = ",".join(f"{k}={v}" for k, v in s.labels.items())
        meta = ",".join(f"{k}={v}" for k, v in files.items())
        return self.gcloud(
            "compute", "instances", "create", s.vm,
            f"--machine-type={self.cfg.machine_type}",
            *self.image_args(golden=golden),
            f"--boot-disk-size={self.cfg.disk_gb}GB", "--boot-disk-type=pd-balanced",
            "--boot-disk-auto-delete",
            f"--network={self.cfg.network}", f"--tags={s.vm}",
            f"--labels={labels}",
            f"--max-run-duration={minutes or self.cfg.max_minutes}m",
            "--instance-termination-action=DELETE",
            "--no-service-account", "--no-scopes",
            "--shielded-secure-boot", "--shielded-vtpm", "--shielded-integrity-monitoring",
            "--metadata=enable-windows-ssh=TRUE",
            f"--metadata-from-file={meta}",
        )  # fmt: skip

    # ------------------------------------------------------------------ lifecycle
    def plan(self, purpose: str) -> dict[str, Any]:
        """What `up` + `down` would do, without doing it."""
        s = self.new_session(purpose)
        cidr = self.cfg.operator_cidr or "<this machine's public IP>/32"
        files = {k: s.work / v for k, v in _META_FILES.items()}
        cmds = [*self.firewall_cmds(s, cidr), self.create_cmd(s, files, golden=True),
                *self.delete_cmds(s)]  # fmt: skip
        est = estimate(self.cfg.machine_type, self.cfg.disk_gb, self.cfg.max_minutes,
                       self.cfg.usd_per_hour)  # fmt: skip
        return {"host": self.label, "vm": s.vm, "labels": s.labels,
                "image": self.image_args(golden=True), "operator_cidr": cidr,
                "golden_image": bool(self.cfg.golden_family),
                "commands": [show(c) for c in cmds], "cost": est.as_dict(),
                "cost_text": est.text()}  # fmt: skip

    def up(self, purpose: str) -> Session:
        s = self.new_session(purpose)
        s.work.mkdir(parents=True, exist_ok=True)
        try:
            self._keygen(s)
            cidr = self.operator_cidr(s)
            files = self._write_metadata(s, bootstrap=not self.cfg.golden_family)
            for c in self.firewall_cmds(s, cidr):
                self._run(s, c)
            s.created = True  # from here on, down() deletes the VM even if create failed
            self._run(s, self.create_cmd(s, files, golden=True), timeout=900)
            s.image = " ".join(self.image_args(golden=True))
            self._wait_serial(s, READY, fail="LMA-STARTUP-FAILED", timeout=self.boot_timeout_s)
            s.ip = self._run(
                s,
                self.gcloud(
                    "compute",
                    "instances",
                    "describe",
                    s.vm,
                    "--format=value(networkInterfaces[0].accessConfigs[0].natIP)",
                ),
            ).stdout.strip()
            if not s.ip:
                raise HostError("the VM has no external address")
            self._wait_ssh(s)
        except BaseException:
            self.down(s)
            raise
        return s

    def delete_cmds(self, s: Session) -> list[list[str]]:
        out = [self.gcloud("compute", "instances", "delete", s.vm, "--delete-disks=all",
                           "--quiet")]  # fmt: skip
        if s.firewall:
            out.append(self.gcloud("compute", "firewall-rules", "delete", *s.firewall,
                                   "--quiet", zone=False))  # fmt: skip
        return out

    def down(self, s: Session) -> list[str]:
        """Delete VM (+ disk) and firewall rules, wipe the local key. Returns problems."""
        problems: list[str] = []
        cmds = self.delete_cmds(s)
        if not s.created:
            cmds = cmds[1:]  # no VM was requested; firewall rules may exist
        for c in cmds:
            out = self._run(s, c, timeout=900, check=False)
            if not out.ok and "not found" not in (out.stderr + out.stdout).lower():
                problems.append(f"{show(c[:5])}: {(out.stderr or out.stdout).strip()[-200:]}")
        for p in (s.key, s.key.with_suffix(".pub") if s.key else None):
            if p is not None and p.exists():
                p.unlink()
        for f in _META_FILES.values():
            (s.work / f).unlink(missing_ok=True)
        (s.work / "src.tgz").unlink(missing_ok=True)
        return problems

    # ------------------------------------------------------------------ remote work
    def run(self, s: Session, script: str, *, name: str, timeout: int = 3600) -> RemoteResult:
        local = s.work / "scripts" / f"{name}.ps1"
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_text(script, encoding="utf-8")
        self._run(s, self.scp_to(s, local, f"C:/lma/run/{name}.ps1"), timeout=300)
        t0 = time.monotonic()
        out = self._run(s, self.ssh(s, "powershell -NoProfile -NonInteractive -ExecutionPolicy "
                                       f"Bypass -File C:\\lma\\run\\{name}.ps1"),
                        timeout=timeout, check=False)  # fmt: skip
        return RemoteResult(name, out.returncode, out.stdout[-20000:], out.stderr[-5000:],
                            round(time.monotonic() - t0, 1))  # fmt: skip

    def push(self, s: Session, local: Path, remote: str) -> None:
        """Copy a folder (without .git, bin, obj, packages) to the VM and unpack it."""
        tgz = s.work / "src.tgz"
        ex = [f"--exclude={x}" for x in TAR_EXCLUDES]
        self._run(s, ["tar", "-czf", str(tgz), *ex, "-C", str(local.resolve()), "."])
        try:
            self._run(s, self.scp_to(s, tgz, "C:/lma/src.tgz"), timeout=1800)
            self._run(
                s,
                self.ssh(
                    s,
                    f'cmd /c "mkdir {remote} 2>nul & tar -xzf '
                    f'C:\\lma\\src.tgz -C {remote} & del C:\\lma\\src.tgz"',
                ),
            )
        finally:
            tgz.unlink(missing_ok=True)

    def pull(self, s: Session, remote: str, local: Path) -> Path:
        """Copy a folder from the VM into `local` (as a tar, unpacked)."""
        local.mkdir(parents=True, exist_ok=True)
        tgz = local / "pulled.tgz"
        self._run(s, self.ssh(s, f"tar -czf C:\\lma\\pull.tgz -C {remote} ."))
        self._run(s, self.scp_from(s, "C:/lma/pull.tgz", tgz), timeout=1800)
        self._run(s, ["tar", "-xzf", str(tgz), "-C", str(local)])
        tgz.unlink(missing_ok=True)
        return local

    def tunnel(self, s: Session, remote_port: int, local_port: int) -> _SshTunnel:
        argv = ["ssh", *self.ssh_base(s), "-N", "-o", "ExitOnForwardFailure=yes",
                "-L", f"127.0.0.1:{local_port}:127.0.0.1:{remote_port}",
                f"{SSH_USER}@{s.ip}"]  # fmt: skip
        s.log.append({"cmd": show(argv), "background": True})
        bg = self.runner.start(argv)
        self.sleep(2.0)
        if not bg.alive():
            raise HostError("the SSH tunnel did not start")
        return _SshTunnel(bg, local_port)

    # ------------------------------------------------------------------ cleanup
    def cleanup(self, *, all_runs: bool = False) -> CleanupReport:
        """Delete lma=run / lma=bake VMs past lma-expires (all of them with all_runs), and
        lma-run-* firewall rules whose VM is gone."""
        rep = CleanupReport()
        now = int(self.clock())
        out = self._run(None, self.gcloud(
            "compute", "instances", "list", "--filter=labels.lma:(run bake)",
            "--format=json(name,zone,labels,status)", zone=False))  # fmt: skip
        alive: set[str] = set()
        for vm in json.loads(out.stdout or "[]"):
            labels = vm.get("labels") or {}
            expires = int(labels.get("lma-expires", "0") or 0)
            zone = str(vm.get("zone", "")).rsplit("/", 1)[-1] or self.cfg.zone
            if all_runs or expires <= now:
                c = ["gcloud", "compute", "instances", "delete", vm["name"],
                     f"--project={self.cfg.project}", f"--zone={zone}", "--delete-disks=all",
                     "--quiet"]  # fmt: skip
                r = self._run(None, c, timeout=900, check=False)
                (rep.deleted_vms if r.ok else rep.problems).append(
                    vm["name"] if r.ok else f"{vm['name']}: {r.stderr.strip()[-200:]}"
                )
            else:
                rep.kept_vms.append(f"{vm['name']} (expires {expires})")
                alive.add(vm["name"])
        fw = self._run(None, self.gcloud(
            "compute", "firewall-rules", "list", "--filter=name~^lma-(run|bake)-",
            "--format=json(name,targetTags)", zone=False))  # fmt: skip
        stale = [r["name"] for r in json.loads(fw.stdout or "[]")
                 if not set(r.get("targetTags") or []) & alive]  # fmt: skip
        if stale:
            r = self._run(None, self.gcloud("compute", "firewall-rules", "delete", *stale,
                                            "--quiet", zone=False), check=False)  # fmt: skip
            (rep.deleted_firewall.extend(stale) if r.ok
             else rep.problems.append(f"firewall: {r.stderr.strip()[-200:]}"))  # fmt: skip
        return rep

    # ------------------------------------------------------------------ golden image
    def bake_image(self) -> str:
        """Build the golden image: a builder VM from the stock family runs the install
        script, then shuts down; its disk becomes an image in the
        `<golden_family or lma-winhost>` family; the builder is deleted."""
        s = self.new_session("bake", prefix="lma-bake")
        s.work.mkdir(parents=True, exist_ok=True)
        family = self.cfg.golden_family or GOLDEN_PREFIX
        image = f"{family}-{s.run_id}"
        with sigterm_raises():
            return self._bake(s, family, image)

    def _bake(self, s: Session, family: str, image: str) -> str:
        try:
            f_bake = s.work / "bake.ps1"
            f_bake.write_text(bake_script(), encoding="utf-8")
            f_spec = s.work / "specialize.cmd"
            f_spec.write_text(SSH_SPECIALIZE)
            # no SSH needed: only the deny-all rule (no allow rule) on the builder
            deny = self.firewall_cmds(s, "0.0.0.0/32")[1]
            s.firewall = [s.firewall[1]]
            self._run(s, deny)
            s.created = True
            self._run(s, self.create_cmd(
                s, {"windows-startup-script-ps1": f_bake, "sysprep-specialize-script-cmd": f_spec},
                golden=False, minutes=max(self.cfg.max_minutes, 240)), timeout=900)  # fmt: skip
            self._wait_serial(s, BAKE_DONE, fail=BAKE_FAILED, timeout=self.bake_timeout_s,
                              ended=SCRIPT_ENDED)  # fmt: skip
            self._wait_status(s, "TERMINATED", timeout=1800)
            self._run(s, self.gcloud(
                "compute", "images", "create", image, f"--source-disk={s.vm}",
                f"--source-disk-zone={self.cfg.zone}", f"--family={family}",
                f"--storage-location={self.cfg.region}", "--labels=lma=golden",
                zone=False), timeout=3600)  # fmt: skip
        finally:
            problems = self.down(s)
            if problems:
                raise HostError("bake teardown incomplete: " + "; ".join(problems))
        return image

    # ------------------------------------------------------------------ internals
    def _keygen(self, s: Session) -> None:
        key = s.work / "id_ed25519"
        self._run(s, ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", s.vm, "-f", str(key)])
        s.key = key
        if not key.with_suffix(".pub").is_file():
            raise HostError("ssh-keygen wrote no public key")
        key.chmod(0o600)

    def _write_metadata(self, s: Session, *, bootstrap: bool) -> dict[str, Path]:
        if s.key is None:
            raise HostError("no SSH key for this session")
        pub = s.key.with_suffix(".pub").read_text().strip()
        text = {
            "ssh-keys": f"{SSH_USER}:{pub}\n",
            "windows-startup-script-ps1": startup_script(bootstrap=bootstrap),
            "sysprep-specialize-script-cmd": SSH_SPECIALIZE,
        }
        files = {}
        for k, name in _META_FILES.items():
            p = s.work / name
            p.write_text(text[k], encoding="utf-8")
            files[k] = p
        return files

    def _wait_serial(
        self, s: Session, marker: str, *, fail: str, timeout: int, ended: str | None = None
    ) -> None:
        """Until `marker` is on the serial port. `fail` raises at once; so does `ended` (the
        agent's "startup script finished" line) when it shows up without the marker, so a
        script that stops silently does not hold the VM until the timeout."""
        deadline = time.monotonic() + timeout
        while True:
            out = self._run(s, self.gcloud("compute", "instances", "get-serial-port-output",
                                           s.vm, "--port=1"), check=False)  # fmt: skip
            if fail in out.stdout:
                line = next(ln for ln in out.stdout.splitlines() if fail in ln)
                raise HostError(f"the VM reported a failure: {line[-300:]}")
            if marker in out.stdout:
                return
            if ended and ended in out.stdout:
                steps = [ln.split("LMA-STEP:")[-1].strip() for ln in out.stdout.splitlines()
                         if "LMA-STEP:" in ln]  # fmt: skip
                last = steps[-1] if steps else "none"
                raise HostError(f"the startup script ended without {marker} (last step: {last})")
            if time.monotonic() > deadline:
                # say what the port (or gcloud) last said: a silent wait cannot be diagnosed
                # once the VM is deleted
                tail = " | ".join((out.stdout or out.stderr).strip().splitlines()[-3:])[-400:]
                raise HostError(
                    f"no {marker} on the serial port after {timeout}s "
                    f"(gcloud exit {out.returncode}; last: {tail or 'nothing'})"
                )
            self.sleep(20.0)

    def _wait_status(self, s: Session, status: str, *, timeout: int) -> None:
        deadline = time.monotonic() + timeout
        while True:
            out = self._run(s, self.gcloud("compute", "instances", "describe", s.vm,
                                           "--format=value(status)"), check=False)  # fmt: skip
            if out.stdout.strip() == status:
                return
            if time.monotonic() > deadline:
                raise HostError(f"VM not {status} after {timeout}s")
            self.sleep(20.0)

    def _wait_ssh(self, s: Session, tries: int = 30) -> None:
        last = ""
        for _ in range(tries):
            out = self._run(s, self.ssh(s, "echo lma-ok"), timeout=60, check=False)
            if out.ok:
                return
            lines = (out.stderr or out.stdout).strip().splitlines() or [""]
            last = f"exit {out.returncode}: {lines[-1][-300:]}"
            self.sleep(10.0)
        raise HostError(f"SSH did not answer after {tries} tries (last: {last})")


_META_FILES = {
    "ssh-keys": "ssh-keys.txt",
    "windows-startup-script-ps1": "startup.ps1",
    "sysprep-specialize-script-cmd": "specialize.cmd",
}


def _label(text: str) -> str:
    """A GCE label value: lowercase letters, digits, - and _, at most 63 characters."""
    out = "".join(c if c.isalnum() or c in "-_" else "-" for c in text.lower())
    return out[:63] or "run"
