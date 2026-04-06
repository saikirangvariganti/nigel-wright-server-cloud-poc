#!/usr/bin/env python3
"""
cloud_cost_optimiser.py — Cloud Cost Optimisation Tool
nigel-wright-server-cloud-poc

Identifies idle VMs, oversized resources, unattached disks, and
other cost optimisation opportunities in Azure and AWS.

Usage:
    python cloud_cost_optimiser.py --mode azure --subscription-id <ID> --resource-group <RG>
    python cloud_cost_optimiser.py --mode aws --region eu-west-2
    python cloud_cost_optimiser.py --mode both --output cost-report.json

Author: Sai Kiran Goud Variganti
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

try:
    import boto3
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False

try:
    from azure.mgmt.compute import ComputeManagementClient
    from azure.mgmt.monitor import MonitorManagementClient
    from azure.identity import DefaultAzureCredential
    AZURE_AVAILABLE = True
except ImportError:
    AZURE_AVAILABLE = False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%SZ",
)
logger = logging.getLogger("cost_optimiser")

###############################################################################
# Thresholds
###############################################################################

IDLE_CPU_PCT = 5.0       # VM is idle if avg CPU < 5% over 7 days
OVERSIZE_CPU_PCT = 20.0  # VM is oversized if avg CPU < 20% over 30 days
SNAPSHOT_AGE_DAYS = 90   # Flag snapshots older than 90 days


###############################################################################
# Azure Cost Checks
###############################################################################

def check_azure_idle_vms(subscription_id: str, resource_group: str,
                          monitor_client: Any, compute_client: Any) -> list[dict]:
    """Find Azure VMs with low CPU utilisation (likely idle)."""
    findings = []
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(days=7)

    for vm in compute_client.virtual_machines.list(resource_group):
        try:
            metrics = monitor_client.metrics.list(
                resource_uri=vm.id,
                timespan=f"{start_time.isoformat()}/{end_time.isoformat()}",
                interval="P1D",
                metricnames="Percentage CPU",
                aggregation="Average",
            )
            avg_cpu = 0.0
            count = 0
            for metric in metrics.value:
                for ts in metric.timeseries:
                    for dp in ts.data:
                        if dp.average is not None:
                            avg_cpu += dp.average
                            count += 1
            if count > 0:
                avg_cpu /= count
                if avg_cpu < IDLE_CPU_PCT:
                    findings.append({
                        "type": "idle_vm",
                        "platform": "azure",
                        "resource_id": vm.id,
                        "resource_name": vm.name,
                        "vm_size": vm.hardware_profile.vm_size,
                        "avg_cpu_pct_7d": round(avg_cpu, 2),
                        "recommendation": f"Consider stopping or deallocating {vm.name} — avg CPU {avg_cpu:.1f}% over 7 days",
                        "estimated_saving": "100% of VM compute cost when deallocated",
                    })
                    logger.info("Idle Azure VM: %s (%.1f%% avg CPU)", vm.name, avg_cpu)
                elif avg_cpu < OVERSIZE_CPU_PCT:
                    findings.append({
                        "type": "oversized_vm",
                        "platform": "azure",
                        "resource_id": vm.id,
                        "resource_name": vm.name,
                        "vm_size": vm.hardware_profile.vm_size,
                        "avg_cpu_pct_7d": round(avg_cpu, 2),
                        "recommendation": f"Consider downsizing {vm.name} — avg CPU {avg_cpu:.1f}% suggests smaller VM size",
                        "estimated_saving": "20-40% of VM compute cost by right-sizing",
                    })
        except Exception as e:
            logger.debug("Could not get metrics for %s: %s", vm.name, e)

    return findings


def check_azure_unattached_disks(subscription_id: str, resource_group: str,
                                   compute_client: Any) -> list[dict]:
    """Find unattached managed disks."""
    findings = []
    for disk in compute_client.disks.list_by_resource_group(resource_group):
        if disk.disk_state in ("Unattached", None) and not disk.managed_by:
            disk_size_gb = disk.disk_size_gb or 0
            # Approximate cost: Premium SSD ~£0.05/GB/month
            estimated_monthly_cost = disk_size_gb * 0.05
            findings.append({
                "type": "unattached_disk",
                "platform": "azure",
                "resource_id": disk.id,
                "resource_name": disk.name,
                "disk_size_gb": disk_size_gb,
                "disk_sku": disk.sku.name if disk.sku else "unknown",
                "recommendation": f"Delete unattached disk {disk.name} ({disk_size_gb}GB) — not attached to any VM",
                "estimated_monthly_saving_gbp": round(estimated_monthly_cost, 2),
            })
            logger.info("Unattached disk: %s (%dGB)", disk.name, disk_size_gb)

    return findings


def check_azure_old_snapshots(subscription_id: str, resource_group: str,
                               compute_client: Any) -> list[dict]:
    """Find snapshots older than threshold."""
    findings = []
    cutoff = datetime.now(timezone.utc) - timedelta(days=SNAPSHOT_AGE_DAYS)

    for snap in compute_client.snapshots.list_by_resource_group(resource_group):
        if snap.time_created and snap.time_created < cutoff:
            age_days = (datetime.now(timezone.utc) - snap.time_created).days
            findings.append({
                "type": "old_snapshot",
                "platform": "azure",
                "resource_id": snap.id,
                "resource_name": snap.name,
                "age_days": age_days,
                "disk_size_gb": snap.disk_size_gb or 0,
                "recommendation": f"Review snapshot {snap.name} ({age_days} days old) — consider deleting if no longer needed",
                "estimated_monthly_saving_gbp": round((snap.disk_size_gb or 0) * 0.02, 2),
            })
            logger.info("Old snapshot: %s (%d days)", snap.name, age_days)

    return findings


###############################################################################
# AWS Cost Checks
###############################################################################

def check_aws_idle_instances(region: str) -> list[dict]:
    """Find EC2 instances with low CPU utilisation."""
    if not BOTO3_AVAILABLE:
        return []

    ec2 = boto3.client("ec2", region_name=region)
    cw = boto3.client("cloudwatch", region_name=region)
    findings = []

    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(days=7)

    for reservation in ec2.describe_instances(
        Filters=[{"Name": "instance-state-name", "Values": ["running"]}]
    )["Reservations"]:
        for inst in reservation["Instances"]:
            inst_id = inst["InstanceId"]
            name = next((t["Value"] for t in inst.get("Tags", []) if t["Key"] == "Name"), inst_id)

            try:
                metrics = cw.get_metric_statistics(
                    Namespace="AWS/EC2",
                    MetricName="CPUUtilization",
                    Dimensions=[{"Name": "InstanceId", "Value": inst_id}],
                    StartTime=start_time,
                    EndTime=end_time,
                    Period=86400,
                    Statistics=["Average"],
                )
                datapoints = metrics.get("Datapoints", [])
                if datapoints:
                    avg_cpu = sum(d["Average"] for d in datapoints) / len(datapoints)
                    if avg_cpu < IDLE_CPU_PCT:
                        findings.append({
                            "type": "idle_instance",
                            "platform": "aws",
                            "resource_id": inst_id,
                            "resource_name": name,
                            "instance_type": inst["InstanceType"],
                            "avg_cpu_pct_7d": round(avg_cpu, 2),
                            "recommendation": f"Consider stopping {name} — avg CPU {avg_cpu:.1f}% over 7 days",
                            "estimated_saving": "100% of EC2 instance cost when stopped",
                        })
                        logger.info("Idle EC2: %s (%.1f%%)", name, avg_cpu)
            except Exception as e:
                logger.debug("Could not get metrics for %s: %s", inst_id, e)

    return findings


def check_aws_unattached_volumes(region: str) -> list[dict]:
    """Find EBS volumes not attached to any instance."""
    if not BOTO3_AVAILABLE:
        return []

    ec2 = boto3.client("ec2", region_name=region)
    findings = []

    for vol in ec2.describe_volumes(
        Filters=[{"Name": "status", "Values": ["available"]}]
    )["Volumes"]:
        vol_id = vol["VolumeId"]
        size_gb = vol["Size"]
        vol_type = vol["VolumeType"]
        name = next((t["Value"] for t in vol.get("Tags", []) if t["Key"] == "Name"), vol_id)

        # Approximate cost: gp3 ~£0.07/GB/month
        estimated_monthly_cost = size_gb * 0.07
        findings.append({
            "type": "unattached_volume",
            "platform": "aws",
            "resource_id": vol_id,
            "resource_name": name,
            "size_gb": size_gb,
            "volume_type": vol_type,
            "availability_zone": vol["AvailabilityZone"],
            "recommendation": f"Delete unattached EBS volume {vol_id} ({size_gb}GB {vol_type})",
            "estimated_monthly_saving_gbp": round(estimated_monthly_cost, 2),
        })
        logger.info("Unattached EBS: %s (%dGB)", vol_id, size_gb)

    return findings


def check_aws_old_snapshots(region: str) -> list[dict]:
    """Find EBS snapshots older than threshold."""
    if not BOTO3_AVAILABLE:
        return []

    ec2 = boto3.client("ec2", region_name=region)
    cutoff = datetime.now(timezone.utc) - timedelta(days=SNAPSHOT_AGE_DAYS)
    findings = []

    response = ec2.describe_snapshots(OwnerIds=["self"])
    for snap in response["Snapshots"]:
        start_time = snap["StartTime"]
        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)
        if start_time < cutoff:
            age_days = (datetime.now(timezone.utc) - start_time).days
            size_gb = snap.get("VolumeSize", 0)
            findings.append({
                "type": "old_snapshot",
                "platform": "aws",
                "resource_id": snap["SnapshotId"],
                "resource_name": snap.get("Description", snap["SnapshotId"])[:50],
                "age_days": age_days,
                "size_gb": size_gb,
                "recommendation": f"Review snapshot {snap['SnapshotId']} ({age_days} days old)",
                "estimated_monthly_saving_gbp": round(size_gb * 0.04, 2),
            })
            logger.info("Old snapshot: %s (%d days)", snap["SnapshotId"], age_days)

    return findings


###############################################################################
# Report Generation
###############################################################################

def generate_report(findings: list[dict], mode: str) -> dict:
    total_saving = sum(f.get("estimated_monthly_saving_gbp", 0) for f in findings)

    by_type: dict[str, int] = {}
    for f in findings:
        ftype = f.get("type", "unknown")
        by_type[ftype] = by_type.get(ftype, 0) + 1

    return {
        "tool": "cloud_cost_optimiser.py",
        "version": "1.0.0",
        "mode": mode,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "total_findings": len(findings),
            "by_type": by_type,
            "estimated_monthly_saving_gbp": round(total_saving, 2),
        },
        "findings": findings,
    }


###############################################################################
# CLI
###############################################################################

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Cloud Cost Optimiser — Azure and AWS")
    parser.add_argument("--mode", choices=["azure", "aws", "both"], default="aws")
    parser.add_argument("--region", default="eu-west-2")
    parser.add_argument("--subscription-id", default=os.environ.get("AZURE_SUBSCRIPTION_ID", ""))
    parser.add_argument("--resource-group", default="")
    parser.add_argument("--output", help="Output file (JSON)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    all_findings: list[dict] = []

    if args.mode in ("azure", "both"):
        if not args.subscription_id:
            logger.error("--subscription-id required for Azure mode")
            sys.exit(1)
        if not AZURE_AVAILABLE:
            logger.error("azure-mgmt-compute not installed. pip install azure-mgmt-compute azure-mgmt-monitor azure-identity")
            sys.exit(1)
        credential = DefaultAzureCredential()
        compute_client = ComputeManagementClient(credential, args.subscription_id)
        monitor_client = MonitorManagementClient(credential, args.subscription_id)
        all_findings += check_azure_idle_vms(args.subscription_id, args.resource_group,
                                              monitor_client, compute_client)
        all_findings += check_azure_unattached_disks(args.subscription_id, args.resource_group,
                                                      compute_client)
        all_findings += check_azure_old_snapshots(args.subscription_id, args.resource_group,
                                                   compute_client)

    if args.mode in ("aws", "both"):
        all_findings += check_aws_idle_instances(args.region)
        all_findings += check_aws_unattached_volumes(args.region)
        all_findings += check_aws_old_snapshots(args.region)

    report = generate_report(all_findings, args.mode)
    output_json = json.dumps(report, indent=2, default=str)

    if args.output:
        with open(args.output, "w") as f:
            f.write(output_json)
        logger.info("Report written to %s", args.output)
    else:
        print(output_json)

    s = report["summary"]
    logger.info("Cost optimisation scan complete: %d findings | Potential saving: £%.2f/month",
                s["total_findings"], s["estimated_monthly_saving_gbp"])


if __name__ == "__main__":
    main()
