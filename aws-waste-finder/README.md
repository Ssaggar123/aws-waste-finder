# AWS Waste Finder

Read-only scan for unattached EBS volumes, idle Elastic IPs and stopped instances.

## Run on Windows (PowerShell)

    py -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python waste_finder.py --demo
    .venv\Scripts\python -m pytest

A real account (needs configured AWS credentials with EC2 describe permissions):

    .venv\Scripts\python waste_finder.py --regions ap-south-1 us-east-1

Results are printed and saved to report.csv. Exit code 1 means a check failed.
