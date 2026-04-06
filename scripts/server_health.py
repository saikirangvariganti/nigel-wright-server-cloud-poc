#!/usr/bin/env python3
"""
server_health.py — Server Health Monitor
nigel-wright-server-cloud-poc

Monitors CPU, memory, disk, services, and patch status for:
  - Local Windows or Linux servers
  - Azure VMs (via Azure management API)
  - AWS EC2 instances (via boto3)

Usage:
    python server_health.py --mode local --output json
    python server_health.py --mode azure --subscription-id <ID> --resource-group <RG>
    python server_health.py --mode aws --region eu-west-2 --tag-key Environment --tag-value poc

Author: Sai Kiran Goud Variganti
"""

import argparse
import json
import logging
import os
import platform
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from typing import Any

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

try:
    import boto3
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False

try:
    from azure.mgmt.compute import ComputeManagementClient
    from azure.identity import DefaultAzureCredential
    AZURE_AVAILABLE = True
except ImportError:
    AZURE_AVAILABLE = False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%SZ",
)
logger = logging.getLogger("server_health")

###############################################################################
# Thresholds
###############################################################################

THRESHOLDS = {
    "cpu_warn_pct": 80.0,
    "cpu_crit_pct": 95.0,
    "mem_warn_pct": 85.0,
    "mem_crit_pct": 95.0,
    "disk_warn_pct": 80.0,
    "disk_crit_pct": 90.0,
    "patch_age_warn_days": 30,
    "patch_age_crit_days": 60,
}

WINDOWS_CRITICAL_SERVICES = [
    "wuauserv",    # Windows Update
    "WinDefend",   # Windows Defender
    "W3SVC",       # IIS (if installed)
    "ADWS",        # Active Directory Web Services
    "NTDS",        # AD Domain Services
    "DNS",         # DNS Server
    "EventLog",    # Event Log
    "Schedule",    # Task Scheduler
]

LINUX_CRITICAL_SERVICES = [
    "sshd",
    "chronyd",
    "auditd",
    "firewalld",
    "sssd",
]


###############################################################################
# CPU Check
###############################################################################

def check_cpu() -> dict:
    if not PSUTIL_AVAILABLE:
        return {"status": "UNKNOWN", "reason": "psutil not installed"}

    cpu_pct = psutil.cpu_percent(interval=2)
    cpu_count = psutil.cpu_count(logical=True)
    cpu_freq = psutil.cpu_freq()

    status = "OK"
    if cpu_pct >= THRESHOLDS["cpu_crit_pct"]:
        status = "CRITICAL"
    elif cpu_pct >= THRESHOLDS["cpu_warn_pct"]:
        status = "WARNING"

    result = {
        "status": status,
        "used_pct": cpu_pct,
        "logical_cores": cpu_count,
    }

    if cpu_freq:
        result["freq_mhz"] = round(cpu_freq.current, 0)

    if platform.system() != "Windows":
        try:
            load_1, load_5, load_15 = os.getloadavg()
            result["load_avg"] = {
                "1m": round(load_1, 2),
                "5m": round(load_5, 2),
                "15m": round(load_15, 2),
            }
        except (AttributeError, OSError):
            pass

    logger.info("CPU: %s (%.1f%%)", status, cpu_pct)
    return result


###############################################################################
# Memory Check
###############################################################################

def check_memory() -> dict:
    if not PSUTIL_AVAILABLE:
        return {"status": "UNKNOWN", "reason": "psutil not installed"}

    mem = psutil.virtual_memory()
    swap = psutil.swap_memory()
    pct = mem.percent

    status = "OK"
    if pct >= THRESHOLDS["mem_crit_pct"]:
        status = "CRITICAL"
    elif pct >= THRESHOLDS["mem_warn_pct"]:
        status = "WARNING"

    logger.info("Memory: %s (%.1f%%)", status, pct)
    return {
        "status": status,
        "used_pct": pct,
        "total_gb": round(mem.total / 1e9, 2),
        "used_gb": round(mem.used / 1e9, 2),
        "available_gb": round(mem.available / 1e9, 2),
        "swap_used_pct": swap.percent,
    }


###############################################################################
# Disk Check
###############################################################################

def check_disk() -> dict:
    if not PSUTIL_AVAILABLE:
        return {"status": "UNKNOWN", "reason": "psutil not installed"}

    mounts = []
    overall = "OK"
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
            pct = usage.percent
            status = "OK"
            if pct >= THRESHOLDS["disk_crit_pct"]:
                status = "CRITICAL"
                overall = "CRITICAL"
            elif pct >= THRESHOLDS["disk_warn_pct"]:
                status = "WARNING"
                if overall == "OK":
                    overall = "WARNING"
            mounts.append({
                "mount": part.mountpoint,
                "status": status,
                "used_pct": pct,
                "total_gb": round(usage.total / 1e9, 2),
                "free_gb": round(usage.free / 1e9, 2),
            })
            logger.info("Disk %s: %s (%.1f%%)", part.mountpoint, status, pct)
        except PermissionError:
            pass

    return {"status": overall, "volumes": mounts}


###############################################################################
# Service Check
###############################################################################

def check_services() -> dict:
    if not PSUTIL_AVAILABLE:
        return {"status": "UNKNOWN", "reason": "psutil not installed"}

    is_windows = platform.system() == "Windows"
    required = WINDOWS_CRITICAL_SERVICES if is_windows else LINUX_CRITICAL_SERVICES
    results = []
    missing_critical = []

    for svc_name in required:
        svc_status = "UNKNOWN"
        try:
            svc = psutil.win_service_get(svc_name) if is_windows else None
            if is_windows and svc:
                svc_status = "RUNNING" if svc.status() == "running" else "STOPPED"
            else:
                # Linux: check via systemctl
                result = subprocess.run(
                    ["systemctl", "is-active", svc_name],
                    capture_output=True, text=True, timeout=5
                )
                svc_status = "RUNNING" if result.returncode == 0 else "STOPPED"
        except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError,
                subprocess.TimeoutExpired, FileNotFoundError):
            svc_status = "NOT_FOUND"

        results.append({"name": svc_name, "status": svc_status})
        if svc_status in ("STOPPED",):
            # Only flag as critical if it's actually an installed-but-stopped service
            missing_critical.append(svc_name)
            logger.warning("Service %s: %s", svc_name, svc_status)
        else:
            logger.info("Service %s: %s", svc_name, svc_status)

    return {
        "status": "CRITICAL" if missing_critical else "OK",
        "services": results,
        "stopped_critical": missing_critical,
    }


###############################################################################
# Patch Status Check (Linux)
###############################################################################

def check_patch_status() -> dict:
    result = {"status": "UNKNOWN", "last_update": None, "days_since_update": None}

    if platform.system() == "Windows":
        try:
            proc = subprocess.run(
                ["powershell", "-Command",
                 "(Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 1).InstalledOn.ToString('yyyy-MM-dd')"],
                capture_output=True, text=True, timeout=15
            )
            last_patch = proc.stdout.strip()
            if last_patch:
                result["last_update"] = last_patch
                from datetime import date
                patch_date = datetime.strptime(last_patch, "%Y-%m-%d").date()
                days = (date.today() - patch_date).days
                result["days_since_update"] = days
                if days >= THRESHOLDS["patch_age_crit_days"]:
                    result["status"] = "CRITICAL"
                elif days >= THRESHOLDS["patch_age_warn_days"]:
                    result["status"] = "WARNING"
                else:
                    result["status"] = "OK"
        except (subprocess.TimeoutExpired, ValueError):
            pass
    else:
        # Linux: check /var/log/dpkg.log or yum.log
        log_files = [
            ("/var/log/dpkg.log", r"(\d{4}-\d{2}-\d{2}).*\binstall\b"),
            ("/var/log/yum.log", r"(\w+ \d+ \d{2}:\d{2}:\d{2})"),
        ]
        import re
        for log_path, pattern in log_files:
            try:
                with open(log_path) as f:
                    lines = f.readlines()
                if lines:
                    last_line = lines[-1]
                    match = re.search(pattern, last_line)
                    if match:
                        result["last_update"] = match.group(1)
                        result["status"] = "OK"
                        break
            except (FileNotFoundError, PermissionError):
                continue

    logger.info("Patch status: %s (last: %s)", result["status"], result.get("last_update"))
    return result


###############################################################################
# Local Server Health Check
###############################################################################

def check_local_server() -> dict:
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "hostname": socket.gethostname(),
        "os": platform.system(),
        "os_version": platform.version()[:60],
        "checks": {
            "cpu": check_cpu(),
            "memory": check_memory(),
            "disk": check_disk(),
            "services": check_services(),
            "patching": check_patch_status(),
        },
    }

    statuses = [v.get("status", "UNKNOWN") for v in report["checks"].values()]
    if "CRITICAL" in statuses:
        report["overall_status"] = "CRITICAL"
    elif "WARNING" in statuses:
        report["overall_status"] = "WARNING"
    elif "UNKNOWN" in statuses:
        report["overall_status"] = "UNKNOWN"
    else:
        report["overall_status"] = "OK"

    return report


###############################################################################
# Azure VM Health
###############################################################################

def check_azure_vms(subscription_id: str, resource_group: str) -> list[dict]:
    if not AZURE_AVAILABLE:
        logger.error("azure-mgmt-compute not installed. pip install azure-mgmt-compute azure-identity")
        return []

    credential = DefaultAzureCredential()
    client = ComputeManagementClient(credential, subscription_id)
    results = []

    for vm in client.virtual_machines.list(resource_group):
        iv = client.virtual_machines.instance_view(resource_group, vm.name)
        power_state = "unknown"
        for s in iv.statuses:
            if s.code.startswith("PowerState/"):
                power_state = s.code.split("/")[1]

        results.append({
            "name": vm.name,
            "location": vm.location,
            "size": vm.hardware_profile.vm_size,
            "os": vm.storage_profile.os_disk.os_type,
            "power_state": power_state,
            "status": "OK" if power_state == "running" else "WARNING",
        })
        logger.info("Azure VM %s: %s", vm.name, power_state)

    return results


###############################################################################
# AWS EC2 Health
###############################################################################

def check_aws_ec2(region: str, tag_key: str, tag_value: str) -> list[dict]:
    if not BOTO3_AVAILABLE:
        logger.error("boto3 not installed. pip install boto3")
        return []

    ec2 = boto3.client("ec2", region_name=region)
    filters = [{"Name": "instance-state-name", "Values": ["running"]}]
    if tag_key and tag_value:
        filters.append({"Name": f"tag:{tag_key}", "Values": [tag_value]})

    results = []
    for reservation in ec2.describe_instances(Filters=filters)["Reservations"]:
        for inst in reservation["Instances"]:
            inst_id = inst["InstanceId"]
            name = next((t["Value"] for t in inst.get("Tags", []) if t["Key"] == "Name"), inst_id)

            status_resp = ec2.describe_instance_status(InstanceIds=[inst_id])
            checks_ok = True
            if status_resp["InstanceStatuses"]:
                sys_ok = status_resp["InstanceStatuses"][0]["SystemStatus"]["Status"] == "ok"
                inst_ok = status_resp["InstanceStatuses"][0]["InstanceStatus"]["Status"] == "ok"
                checks_ok = sys_ok and inst_ok

            results.append({
                "instance_id": inst_id,
                "name": name,
                "type": inst["InstanceType"],
                "private_ip": inst.get("PrivateIpAddress", "N/A"),
                "az": inst["Placement"]["AvailabilityZone"],
                "status": "OK" if checks_ok else "CRITICAL",
            })
            logger.info("EC2 %s (%s): %s", name, inst_id, "OK" if checks_ok else "CRITICAL")

    return results


###############################################################################
# CLI
###############################################################################

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Server Health Monitor — Windows, Linux, Azure, AWS")
    parser.add_argument("--mode", choices=["local", "azure", "aws"], default="local")
    parser.add_argument("--region", default="eu-west-2")
    parser.add_argument("--tag-key", default="Environment")
    parser.add_argument("--tag-value", default="poc")
    parser.add_argument("--subscription-id", default=os.environ.get("AZURE_SUBSCRIPTION_ID", ""))
    parser.add_argument("--resource-group", default="")
    parser.add_argument("--output", choices=["json", "text"], default="text")
    parser.add_argument("--exit-on-critical", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report: dict[str, Any] = {
        "tool": "server_health.py",
        "version": "1.0.0",
        "mode": args.mode,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    has_critical = False

    if args.mode == "local":
        report["result"] = check_local_server()
        has_critical = report["result"].get("overall_status") == "CRITICAL"

    elif args.mode == "azure":
        vms = check_azure_vms(args.subscription_id, args.resource_group)
        report["vms"] = vms
        report["count"] = len(vms)
        has_critical = any(v["status"] == "CRITICAL" for v in vms)

    elif args.mode == "aws":
        instances = check_aws_ec2(args.region, args.tag_key, args.tag_value)
        report["instances"] = instances
        report["count"] = len(instances)
        has_critical = any(i["status"] == "CRITICAL" for i in instances)

    if args.output == "json":
        print(json.dumps(report, indent=2, default=str))
    else:
        print(f"\n{'='*60}")
        print(f"SERVER HEALTH REPORT — {report['generated_at']}")
        print(f"Mode: {args.mode}")
        print(f"{'='*60}")
        if args.mode == "local":
            res = report["result"]
            print(f"Host: {res['hostname']} | OS: {res['os']}")
            print(f"Overall: {res['overall_status']}\n")
            for k, v in res["checks"].items():
                print(f"  {k.upper():12s} {v.get('status', 'UNKNOWN')}")
        else:
            items = report.get("vms", report.get("instances", []))
            for item in items:
                name = item.get("name", item.get("instance_id", "N/A"))
                print(f"  {name:30s} {item.get('status', 'N/A')}")
        print(f"{'='*60}\n")

    if args.exit_on_critical and has_critical:
        sys.exit(2)


if __name__ == "__main__":
    main()
