import boto3
import pytest
from moto import mock_aws

import waste_finder

REGION = "ap-south-1"


@pytest.fixture(autouse=True)
def fake_aws(monkeypatch):
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(name, "test")
    with mock_aws():
        yield


def test_empty_account_has_no_findings():
    assert waste_finder.scan(REGION) == ([], [])


def test_finds_each_kind_of_waste():
    waste_finder.create_demo_resources(REGION)
    findings, errors = waste_finder.scan(REGION)
    assert errors == []
    assert sorted(f["type"] for f in findings) == [
        "Idle Elastic IP", "Stopped instance", "Unattached EBS volume"]


def test_attached_volume_is_not_reported():
    ec2 = boto3.client("ec2", region_name=REGION)
    image = ec2.describe_images()["Images"][0]["ImageId"]
    ec2.run_instances(ImageId=image, MinCount=1, MaxCount=1)
    assert waste_finder.scan(REGION) == ([], [])

def test_snapshot_age_limit():
    ec2 = boto3.client("ec2", region_name=REGION)
    volume = ec2.create_volume(AvailabilityZone=REGION + "a", Size=8)
    snapshot = ec2.create_snapshot(VolumeId=volume["VolumeId"])
    snapshot_id = snapshot["SnapshotId"]

    new = [item[1] for item in waste_finder.old_snapshots(ec2)]
    assert snapshot_id not in new

    old = [item[1] for item in waste_finder.old_snapshots(ec2, max_age_days=0)]
    assert snapshot_id in old
