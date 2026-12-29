"""Find unused AWS resources. Read-only: it never changes or deletes anything."""
from datetime import datetime, timedelta, timezone
import argparse
import csv
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError


def pages(ec2, operation, key, **kwargs):
    """Yield every item, following AWS pagination."""
    for page in ec2.get_paginator(operation).paginate(**kwargs):
        yield from page[key]


def unattached_volumes(ec2):
    """A volume with status 'available' is not attached to any instance."""
    filters = [{"Name": "status", "Values": ["available"]}]
    for v in pages(ec2, "describe_volumes", "Volumes", Filters=filters):
        yield "Unattached EBS volume", v["VolumeId"], f"{v['Size']} GiB {v['VolumeType']}"


def idle_addresses(ec2):
    """An Elastic IP with no association is allocated but unused."""
    for a in ec2.describe_addresses()["Addresses"]:
        if "AssociationId" not in a:
            yield "Idle Elastic IP", a.get("AllocationId", "-"), a["PublicIp"]


def stopped_instances(ec2):
    """Stopped instances don't bill for compute, but their disks still cost money."""
    filters = [{"Name": "instance-state-name", "Values": ["stopped"]}]
    for r in pages(ec2, "describe_instances", "Reservations", Filters=filters):
        for i in r["Instances"]:
            yield "Stopped instance", i["InstanceId"], i["InstanceType"]


def old_snapshots(ec2, max_age_days=90):
    """Snapshots you own that are older than the age limit."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    for s in pages(ec2, "describe_snapshots", "Snapshots", OwnerIds=["self"]):
        if s["StartTime"] < cutoff:
            yield "Old EBS snapshot", s["SnapshotId"], f"{s['VolumeSize']} GiB"


CHECKS = [unattached_volumes, idle_addresses, stopped_instances, old_snapshots]


def scan(region):
    """Return (findings, errors) for one region."""
    findings, errors = [], []
    ec2 = boto3.client("ec2", region_name=region)
    for check in CHECKS:
        try:
            for kind, resource_id, detail in check(ec2):
                findings.append({"region": region, "type": kind,
                                 "id": resource_id, "detail": detail})
        except (BotoCoreError, ClientError) as error:
            errors.append(f"{region} {check.__name__}: {error}")
    return findings, errors


def create_demo_resources(region):
    """Create fake resources. Only call this inside moto's mock."""
    ec2 = boto3.client("ec2", region_name=region)
    zone = region + "a"
    ec2.create_volume(AvailabilityZone=zone, Size=20, VolumeType="gp3")
    ec2.allocate_address(Domain="vpc")
    image = ec2.describe_images()["Images"][0]["ImageId"]
    reply = ec2.run_instances(ImageId=image, MinCount=1, MaxCount=1,
                              InstanceType="t3.micro")
    ec2.stop_instances(InstanceIds=[reply["Instances"][0]["InstanceId"]])


def run(regions, output):
    findings, errors = [], []
    for region in regions:
        found, failed = scan(region)
        findings += found
        errors += failed

    for f in findings:
        print(f"{f['region']:<12} {f['type']:<22} {f['id']:<26} {f['detail']}")
    print(f"\n{len(findings)} finding(s)")

    with open(output, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["region", "type", "id", "detail"])
        writer.writeheader()
        writer.writerows(findings)

    # A failed check must not look like a clean account.
    for message in errors:
        print("ERROR:", message, file=sys.stderr)
    return 1 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--regions", nargs="+", default=["ap-south-1"])
    parser.add_argument("--output", default="report.csv")
    parser.add_argument("--demo", action="store_true", help="use a simulated account")
    args = parser.parse_args()

    if not args.demo:
        return run(args.regions, args.output)

    import os
    from moto import mock_aws
    # Fake credentials so the demo can never touch a real account.
    os.environ.update(AWS_ACCESS_KEY_ID="demo", AWS_SECRET_ACCESS_KEY="demo",
                      AWS_SESSION_TOKEN="demo")
    with mock_aws():
        for region in args.regions:
            create_demo_resources(region)
        return run(args.regions, args.output)


if __name__ == "__main__":
    sys.exit(main())
