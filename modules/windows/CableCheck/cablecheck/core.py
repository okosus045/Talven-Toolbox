from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import re
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

MAX_DEVICES = 512
MAX_SNAPSHOT = 2 * 1024 * 1024
SYSFS = Path("/sys/bus/usb/devices")
SPEED_HINTS = {
    1.5: "Low-speed",
    12.0: "Full-speed",
    480.0: "High-speed",
    5000.0: "SuperSpeed",
    10000.0: "10 Gbit/s",
    20000.0: "20 Gbit/s",
    40000.0: "40 Gbit/s",
    80000.0: "80 Gbit/s",
}
PS_SCRIPT = r"""
$ErrorActionPreference='Stop'
$limit = 512
$backend = 'Get-PnpDevice'
$truncated = $false
if (Get-Command Get-PnpDevice -ErrorAction SilentlyContinue) {
  $all = @(Get-PnpDevice -PresentOnly | Where-Object {
    $_.InstanceId -match '^USB\\(VID_|ROOT_HUB)' -and $_.InstanceId -notmatch '&MI_[0-9A-F]{2}'
  } | Select-Object -First ($limit + 1))
  $truncated = $all.Count -gt $limit
  $result = foreach ($device in ($all | Select-Object -First $limit)) {
    $location = ''
    try {
      $property = Get-PnpDeviceProperty -InstanceId $device.InstanceId -KeyName 'DEVPKEY_Device_LocationInfo' -ErrorAction Stop
      $location = [string]$property.Data
    } catch {}
    [pscustomobject]@{
      instance = [string]$device.InstanceId
      name = [string]$device.FriendlyName
      status = [string]$device.Status
      location = $location
      class = [string]$device.Class
    }
  }
} else {
  $backend = 'Win32_PnPEntity'
  $all = @(Get-CimInstance Win32_PnPEntity -Filter "PNPDeviceID LIKE 'USB%'" | Where-Object {
    $_.Present -eq $true -and $_.PNPDeviceID -match '^USB\\(VID_|ROOT_HUB)' -and $_.PNPDeviceID -notmatch '&MI_[0-9A-F]{2}'
  } | Select-Object -First ($limit + 1))
  $truncated = $all.Count -gt $limit
  $result = foreach ($device in ($all | Select-Object -First $limit)) {
    [pscustomobject]@{
      instance = [string]$device.PNPDeviceID
      name = [string]$device.Name
      status = [string]$device.Status
      location = ''
      class = [string]$device.PNPClass
    }
  }
}
[pscustomobject]@{backend=$backend; truncated=$truncated; devices=@($result | Where-Object { $null -ne $_ })} |
    ConvertTo-Json -Depth 4 -Compress
"""

@dataclass(frozen=True)
class USBDevice:
    key: str
    name: str
    vendor_id: str | None
    product_id: str | None
    location: str
    category: str
    negotiated_mbps: float | None = None
    speed_source: str = "not exposed"
    usb_descriptor: str | None = None
    descriptor_max_power_ma: int | None = None
    status: str | None = None

@dataclass
class Snapshot:
    platform: str
    captured_at: str
    backend: str
    devices: list[USBDevice] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    complete: bool = True
    schema: int = 1

    def as_dict(self):
        return asdict(self)

@dataclass
class Difference:
    key: str
    kind: str
    before: USBDevice | None
    after: USBDevice | None
    fields: list[str] = field(default_factory=list)

@dataclass
class Comparison:
    changes: list[Difference]
    notes: list[str]

    def as_dict(self):
        return asdict(self)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def clean(value: object, max_len=240) -> str:
    if value is None:
        return ""
    return "".join(char for char in str(value)[:max_len] if char.isprintable()).strip()


def hex_id(value: object) -> str | None:
    text = clean(value)
    return text.lower() if re.fullmatch(r"[0-9A-Fa-f]{4}", text) else None


def number_speed(value: object) -> float | None:
    try:
        if isinstance(value, bool):
            return None
        speed = float(value)
        if math.isfinite(speed) and 0 < speed <= 1000000:
            return speed
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def max_power(value: str) -> int | None:
    match = re.fullmatch(r"\s*(\d{1,5})\s*mA\s*", value, re.I)
    return int(match.group(1)) if match else None


def read_attr(path: Path, name: str) -> str:
    try:
        # Fixed names only; never read serial, strings beyond these attributes or device data.
        with (path / name).open("rb") as stream:
            return clean(stream.read(1024).decode("utf-8", "replace"), max_len=512)
    except OSError:
        return ""


def scan_linux(root: Path = SYSFS) -> Snapshot:
    snapshot = Snapshot("Linux", timestamp(), "Linux sysfs")
    snapshot.notes = [
        "Device speed is read from the kernel sysfs speed attribute in Mbit/s when available.",
        "Root hubs represent a controller, not an external cable; their advertised bus speed is not reported as negotiated device speed.",
        "MaxPower is a configuration descriptor value, not measured current.",
        "Cable charging watts and actual data throughput require separate measurement; not inferred here.",
        "Linux device identity is the current bus/port path, not a serial number. Moving a cable can appear as remove/add.",
    ]
    try:
        with os.scandir(root) as items:
            for entry in items:
                name = entry.name
                if not re.fullmatch(r"(?:usb\d+|\d+-\d+(?:\.\d+)*)", name):
                    continue  # USB interface entries such as 1-2:1.0 are not physical devices
                path = Path(entry.path)
                vid = hex_id(read_attr(path, "idVendor"))
                pid = hex_id(read_attr(path, "idProduct"))
                if not vid or not pid:
                    snapshot.complete = False
                    continue
                if len(snapshot.devices) >= MAX_DEVICES:
                    snapshot.complete = False
                    snapshot.notes.append("Maximum device count reached; inventory truncated.")
                    break
                product = read_attr(path, "product")
                manufacturer = read_attr(path, "manufacturer")
                is_root = name.startswith("usb")
                category = "Root hub" if is_root else "Hub" if read_attr(path, "bDeviceClass").lower() == "09" else "Device"
                speed = None if is_root else number_speed(read_attr(path, "speed"))
                label = " ".join(x for x in (manufacturer, product) if x).strip()
                authorized = read_attr(path, "authorized")
                snapshot.devices.append(USBDevice(
                    key="linux:" + name, name=clean(label or f"USB {vid}:{pid}"),
                    vendor_id=vid, product_id=pid, location=name, category=category,
                    negotiated_mbps=speed, speed_source="sysfs speed" if speed is not None else "not measured",
                    usb_descriptor=read_attr(path, "version") or None,
                    descriptor_max_power_ma=max_power(read_attr(path, "bMaxPower")) if not is_root else None,
                    status={"1": "Authorized", "0": "Not authorized"}.get(authorized),
                ))
    except OSError as error:
        snapshot.complete = False
        snapshot.notes.append("USB sysfs inventory unavailable: " + type(error).__name__)
    snapshot.devices.sort(key=lambda d: d.key)
    return snapshot


def parse_windows(payload: dict) -> Snapshot:
    snapshot = Snapshot("Windows", timestamp(), clean(payload.get("backend")) or "PnP", complete=not bool(payload.get("truncated")))
    snapshot.notes = [
        "Windows PnP provides present devices, IDs and location metadata when exposed.",
        "PnP does not establish negotiated USB speed; unknown is reported instead of guessing from USB branding.",
        "No charging wattage, current, cable certification or actual throughput is measured.",
        "Instance identifiers are hashed locally (not included raw). Identical device identity may vary across ports or Windows installations.",
    ]
    rows = payload.get("devices")
    if not isinstance(rows, list):
        snapshot.complete = False
        snapshot.notes.append("Unexpected Windows inventory format.")
        return snapshot
    for value in rows[:MAX_DEVICES]:
        if not isinstance(value, dict):
            snapshot.complete = False
            continue
        instance = clean(value.get("instance"), 1024)
        if not re.match(r"^USB\\(?:VID_|ROOT_HUB)", instance, re.I) or re.search(r"&MI_[0-9a-f]{2}", instance, re.I):
            continue
        ids = re.search(r"VID_([0-9a-f]{4})&PID_([0-9a-f]{4})", instance, re.I)
        # Keep a stable local comparison key and avoid reporting the serial-bearing raw identifier.
        key = "windows:" + hashlib.sha256(instance.casefold().encode("utf-8")).hexdigest()[:20]
        descriptor = clean(value.get("name")) or "USB device"
        category = "Root hub" if instance.upper().startswith("USB\\ROOT_HUB") else "Device"
        if category != "Root hub" and re.search(r"\bhub\b", descriptor, re.I):
            category = "Hub"
        snapshot.devices.append(USBDevice(
            key=key, name=descriptor, vendor_id=ids.group(1).lower() if ids else None,
            product_id=ids.group(2).lower() if ids else None,
            location=clean(value.get("location")) or "Unknown",
            category=category, status=clean(value.get("status")) or None,
        ))
    if len(rows) > MAX_DEVICES or not snapshot.complete:
        snapshot.complete = False
        snapshot.notes.append("Inventory incomplete or limited.")
    snapshot.devices = sorted({device.key: device for device in snapshot.devices}.values(), key=lambda d: (d.location, d.key))
    return snapshot


def scan_windows() -> Snapshot:
    system_root = Path(os.environ.get("SystemRoot", "C:\\Windows"))
    exe = system_root / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    try:
        result = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command",
                                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + PS_SCRIPT],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
                                encoding="utf-8", errors="replace", check=False,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode or len(result.stdout) > MAX_SNAPSHOT:
            raise OSError("PnP inventory failed or exceeded limit")
        payload = json.loads(result.stdout.lstrip("\ufeff"))
        if not isinstance(payload, dict):
            raise ValueError("Invalid PnP payload")
        return parse_windows(payload)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return Snapshot("Windows", timestamp(), "Windows PnP unavailable", notes=[
            "Windows inventory failed: " + type(error).__name__,
            "No connection speed or power measurement was inferred."
        ], complete=False)


def capture() -> Snapshot:
    system = platform.system()
    if system == "Linux":
        return scan_linux()
    if system == "Windows":
        return scan_windows()
    return Snapshot(system or "Unknown", timestamp(), "unsupported", notes=[
        "This platform is not currently supported. No USB speed or power data was inferred."
    ], complete=False)


def compare(before: Snapshot, after: Snapshot) -> Comparison:
    if before.platform != after.platform:
        raise ValueError("Compare snapshots from the same operating system and ideally the same computer.")
    old = {device.key: device for device in before.devices}
    new = {device.key: device for device in after.devices}
    changes = []
    relevant = ["name", "vendor_id", "product_id", "location", "category", "negotiated_mbps",
                "speed_source", "usb_descriptor", "descriptor_max_power_ma", "status"]
    for key in sorted(old.keys() | new.keys()):
        if key not in old:
            changes.append(Difference(key, "added", None, new[key]))
        elif key not in new:
            changes.append(Difference(key, "removed", old[key], None))
        else:
            fields = [name for name in relevant if getattr(old[key], name) != getattr(new[key], name)]
            if fields:
                changes.append(Difference(key, "changed", old[key], new[key], fields))
    notes = ["Changes are observations, not proof that a cable caused a difference.",
             "Moving a device to another port can change its identity; devices without speed metadata remain unknown.",
             "No charging wattage or real transfer throughput is measured."]
    if before.backend != after.backend:
        notes.append("Capture backends differ; comparison can reflect backend differences.")
    if not (before.complete and after.complete):
        notes.append("At least one snapshot is incomplete: added/removed entries may merely be missing telemetry.")
    return Comparison(changes, notes)


def load_snapshot(path: Path) -> Snapshot:
    with path.open("rb") as stream:
        raw = stream.read(MAX_SNAPSHOT + 1)
    if len(raw) > MAX_SNAPSHOT:
        raise ValueError("Snapshot exceeds size limit.")
    obj = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(obj, dict) or obj.get("schema") != 1 or not isinstance(obj.get("devices"), list):
        raise ValueError("Unsupported snapshot schema.")
    if len(obj["devices"]) > MAX_DEVICES:
        raise ValueError("Too many devices in snapshot.")
    if not all(isinstance(obj.get(k), str) for k in ("platform", "captured_at", "backend")):
        raise ValueError("Missing snapshot metadata.")
    notes = obj.get("notes", [])
    if not isinstance(notes, list) or len(notes) > 100 or not all(isinstance(note, str) for note in notes):
        raise ValueError("Invalid snapshot notes.")
    result = Snapshot(clean(obj["platform"]), clean(obj["captured_at"]), clean(obj["backend"]),
                      notes=[clean(note, 500) for note in notes], complete=obj.get("complete") is True)
    keys = set()
    for row in obj["devices"]:
        if not isinstance(row, dict):
            raise ValueError("Invalid device record.")
        if not all(isinstance(row.get(field), str) for field in ("key", "name", "location", "category")):
            raise ValueError("Missing device fields.")
        key = clean(row["key"])
        if not key or key in keys:
            raise ValueError("Missing or duplicate device key.")
        keys.add(key)
        speed = number_speed(row.get("negotiated_mbps"))
        if row.get("negotiated_mbps") is not None and speed is None:
            raise ValueError("Invalid speed.")
        power = row.get("descriptor_max_power_ma")
        if power is not None and (not isinstance(power, int) or isinstance(power, bool) or not 0 <= power <= 100000):
            raise ValueError("Invalid descriptor max power.")
        result.devices.append(USBDevice(key, clean(row["name"]), hex_id(row.get("vendor_id")),
                                        hex_id(row.get("product_id")), clean(row["location"]), clean(row["category"]),
                                        speed, clean(row.get("speed_source")) or "not exposed",
                                        clean(row.get("usb_descriptor")) or None, power,
                                        clean(row.get("status")) or None))
    return result


def speed_text(speed):
    if speed is None:
        return "Unknown"
    text = f"{speed / 1000:g} Gbit/s" if speed >= 1000 else f"{speed:g} Mbit/s"
    return text


def format_snapshot(snapshot: Snapshot):
    lines = [f"{snapshot.platform} · {snapshot.backend} · {snapshot.captured_at}",
             f"Devices: {len(snapshot.devices)}" + ("" if snapshot.complete else " (incomplete)")]
    for d in snapshot.devices:
        lines.append(f"[{d.category}] {d.name} · {d.vendor_id or '????'}:{d.product_id or '????'} · {d.location}")
        lines.append(f"  Negotiated speed: {speed_text(d.negotiated_mbps)} ({d.speed_source})")
        lines.append(f"  Descriptor max power: {str(d.descriptor_max_power_ma) + ' mA' if d.descriptor_max_power_ma is not None else 'Unknown'} (not actual current)")
    lines += ["Note: " + note for note in snapshot.notes]
    return "\n".join(lines)


def format_comparison(result: Comparison):
    lines = [f"Observed changes: {len(result.changes)}"]
    for change in result.changes:
        name = (change.after or change.before).name
        lines.append(f"[{change.kind}] {name} ({change.key})")
        if change.before and change.after:
            for field in change.fields:
                lines.append(f"  {field}: {getattr(change.before, field)} -> {getattr(change.after, field)}")
    lines += ["Note: " + note for note in result.notes]
    return "\n".join(lines)
