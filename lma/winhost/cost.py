"""Estimated cost of one Windows host run. Only prices read from Google's pricing pages are
filled in; the machine price is the operator's to enter (LMA_WINHOST_USD_PER_HOUR) because
the VM pricing page renders its table with JavaScript and could not be read here.

Read on 2026-12-08 from https://cloud.google.com/compute/disks-image-pricing:
  - Windows Server premium image: $0.046 per visible vCPU per hour on "all other machine
    types" (f1-micro / g1-small $0.023). The page does not name E2 explicitly.
  - Balanced persistent disk: $0.000136986 per GiB-hour.
  - Image storage: $0.000068493 per GiB-hour.
Billing is per second after the first minute. Not included (not verified here): the
ephemeral external IPv4 address, network egress, sustained-use discounts, taxes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

WINDOWS_USD_PER_VCPU_HOUR = 0.046
PD_BALANCED_USD_PER_GIB_HOUR = 0.000136986
IMAGE_STORAGE_USD_PER_GIB_HOUR = 0.000068493
SOURCE = "cloud.google.com/compute/disks-image-pricing (read 2026-12-08)"
NOT_INCLUDED = ["external IPv4 address", "network egress", "discounts", "taxes"]


def vcpus(machine_type: str) -> int | None:
    """vCPUs of a predefined machine type (e2-standard-4 -> 4); None if not predefined."""
    m = re.fullmatch(r"[a-z]\d[a-z]?-(?:standard|highmem|highcpu)-(\d+)", machine_type)
    return int(m.group(1)) if m else None


@dataclass
class Estimate:
    machine_type: str
    minutes: int
    lines: list[dict[str, Any]] = field(default_factory=list)

    @property
    def total_usd(self) -> float | None:
        if any(x["usd"] is None for x in self.lines):
            return None
        return round(sum(float(x["usd"]) for x in self.lines), 4)

    def as_dict(self) -> dict[str, Any]:
        return {"machine_type": self.machine_type, "minutes": self.minutes, "lines": self.lines,
                "total_usd": self.total_usd, "not_included": NOT_INCLUDED}  # fmt: skip

    def text(self) -> str:
        out = [f"Estimated cost, {self.machine_type} for at most {self.minutes} min:"]
        for x in self.lines:
            usd = "unknown" if x["usd"] is None else f"${x['usd']:.4f}"
            out.append(f"  - {x['item']}: {usd} ({x['basis']})")
        total = self.total_usd
        out.append(
            "  = total "
            + (f"${total:.4f}" if total is not None else "unknown: machine price not set")
            + "; not included: " + ", ".join(NOT_INCLUDED)
        )  # fmt: skip
        return "\n".join(out)


def estimate(machine_type: str, disk_gb: int, minutes: int, usd_per_hour: float | None) -> Estimate:
    h = minutes / 60
    e = Estimate(machine_type, minutes)
    n = vcpus(machine_type)
    if usd_per_hour is None:
        e.lines.append({"item": "machine", "usd": None,
                        "basis": "set LMA_WINHOST_USD_PER_HOUR from the GCP pricing page "
                                 "(not verified here)"})  # fmt: skip
    else:
        e.lines.append({"item": "machine", "usd": round(usd_per_hour * h, 4),
                        "basis": f"${usd_per_hour}/h entered by the operator"})  # fmt: skip
    e.lines.append({
        "item": "Windows Server license",
        "usd": round(n * WINDOWS_USD_PER_VCPU_HOUR * h, 4) if n else None,
        "basis": f"{n} vCPU x ${WINDOWS_USD_PER_VCPU_HOUR}/vCPU-h, {SOURCE}" if n
        else "unknown vCPU count for this machine type",
    })  # fmt: skip
    e.lines.append({
        "item": f"boot disk {disk_gb} GiB pd-balanced",
        "usd": round(disk_gb * PD_BALANCED_USD_PER_GIB_HOUR * h, 4),
        "basis": f"${PD_BALANCED_USD_PER_GIB_HOUR}/GiB-h, {SOURCE}",
    })  # fmt: skip
    return e


def image_storage_usd_per_month(gib: int) -> float:
    """Keeping a golden image (730 h month)."""
    return round(gib * IMAGE_STORAGE_USD_PER_GIB_HOUR * 730, 2)
