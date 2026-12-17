"""Export research-consented conversations as JSONL (no emails).

    # AWS: read the S3 archive
    APP_ENV=aws DYNAMODB__TABLE_PREFIX=<prefix> uv run --project backend \
        python scripts/export_research.py --archive-bucket <bucket> -o research.jsonl
    # Local: read DynamoDB Local
    DYNAMODB__ENDPOINT_URL=http://localhost:8000 uv run --project backend \
        python scripts/export_research.py -o research.jsonl

``--with-profile`` adds the demographic profile of users in full-profile mode.
"""

import argparse
import sys

from responsible_rag.data import research_export as rx


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--archive-bucket", help="S3 archive bucket (default: read DynamoDB)")
    parser.add_argument("--with-profile", action="store_true")
    parser.add_argument("-o", "--output", default="-")
    args = parser.parse_args()

    consenting = rx.consenting_users(rx.all_users(), with_profile=args.with_profile)
    if args.archive_bucket:
        import boto3

        records = rx.from_s3_archive(boto3.client("s3"), args.archive_bucket, consenting)
    else:
        records = rx.from_dynamodb(consenting)

    import json

    out = sys.stdout if args.output == "-" else open(args.output, "w", encoding="utf-8")  # noqa: SIM115
    count = 0
    with out:
        for record in records:
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    print(f"{len(consenting)} consenting users, {count} conversations exported", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
