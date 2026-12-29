"""Validate one authorized swing offline. Network writes require --upload."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent


def unique(items):
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("Duplicate JSON field")
    return data


def validate(data):
    from jsonschema import Draft202012Validator
    schema = json.loads((ROOT/"schemas/swing-v1.json").read_text())
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    error = next(validator.iter_errors(data), None)
    if error:
        raise ValueError(f"{error.json_path}: failed {error.validator}")
    now = datetime.now(timezone.utc)
    if datetime.fromisoformat(data["collected_at"].replace("Z", "+00:00")) > now:
        raise ValueError("Future collection timestamp")
    views, feedback = data["views"], data["feedback"]
    sync = data["sync"]
    if bool(sync["method"]) != bool(sync["evidence_ref"]) or (sync["method"] and len(views) < 2):
        raise ValueError("Synchronization needs multiple views and documented evidence")
    for group, field in [(views, "sha256"), (views, "filename"), (feedback, "original_id")]:
        if len({row[field] for row in group}) != len(group):
            raise ValueError("Duplicate "+field)
    for view in views:
        if (view["fps"] is None) != (view["fps_basis"] is None):
            raise ValueError("Supply FPS and basis together")
    for item in views+feedback:
        expiry = item["rights"]["retain_until"]
        if expiry and expiry <= now.date().isoformat():
            raise ValueError("Retention permission expired")
        if data["source"] in ("reddit", "youtube") and not item["source_url"]:
            raise ValueError("Missing platform provenance")
    for entry in feedback:
        if entry["author_type"] == "verified_coach" and not entry["expertise_ref"]:
            raise ValueError("Coach verification evidence required")


def load(folder):
    folder = Path(folder).resolve(strict=True)
    if any((p/".git").exists() for p in [folder, *folder.parents]):
        raise ValueError("Stage outside Git")
    path = folder/"swing.json"
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2**20:
        raise ValueError("Expected regular swing.json up to 1 MiB")
    data = json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique)
    json.dumps(data, allow_nan=False)
    validate(data)
    files = []
    for view in data["views"]:
        media = folder/view["filename"]
        if media.is_symlink() or not media.is_file() or media.stat().st_size != view["bytes"]:
            raise ValueError("Missing media or size mismatch")
        with media.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != view["sha256"]:
                raise ValueError("SHA-256 mismatch")
        files.append(media)
    if set(folder.iterdir()) != {path, *files}:
        raise ValueError("Unlisted files in staging directory")
    return data, files


def publish(client, bucket, owner, data, files):
    from botocore.exceptions import ClientError
    if data["dataset"] == "synthetic-example" or any(
            v["rights"]["evidence_ref"] == "synthetic-only" for v in data["views"]):
        raise ValueError("Fixture cannot be uploaded")
    args = dict(Bucket=bucket, ExpectedBucketOwner=owner)
    if client.get_bucket_location(**args)["LocationConstraint"] != "us-west-2":
        raise ValueError("Unexpected bucket region")
    flags = client.get_public_access_block(**args)["PublicAccessBlockConfiguration"]
    if len(flags) != 4 or not all(flags.values()):
        raise ValueError("Require all four public access blocks")
    source = data["source"]
    manifest = f"manifests/v1/{source}/{data['swing_id']}.json"
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    digest = hashlib.sha256(payload).hexdigest()

    def checksum(sha):
        return base64.b64encode(bytes.fromhex(sha)).decode()

    def put(key, body, sha, length, mime):
        try:
            client.put_object(**args, Key=key, Body=body, ContentType=mime,
                              IfNoneMatch="*", ChecksumSHA256=checksum(sha))
        except ClientError as exc:
            if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                raise
        result = client.head_object(**args, Key=key, ChecksumMode="ENABLED")
        if result.get("ChecksumSHA256") != checksum(sha) or result["ContentLength"] != length:
            raise ValueError("S3 conflict or unverifiable checksum. Do not overwrite.")

    for media, view in zip(files, data["views"], strict=True):
        key = f"raw/v1/{source}/{view['sha256']}"
        with media.open("rb") as stream:
            put(key, stream, view["sha256"], view["bytes"], "application/octet-stream")
    put(manifest, payload, digest, len(payload), "application/json")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--upload", action="store_true")
    args = parser.parse_args()
    try:
        data, files = load(args.folder)
        print("Validated", len(files), "view(s) locally")
        if args.upload:
            import boto3
            from botocore.exceptions import BotoCoreError, ClientError
            bucket = os.environ["SWING_LAB_BUCKET"]
            owner = os.environ["SWING_LAB_ACCOUNT_ID"]
            if not re.fullmatch("[0-9]{12}", owner):
                raise ValueError("Set the expected 12-digit account ID")
            try:
                client = boto3.client("s3", region_name="us-west-2")
                print("Verified", publish(client, bucket, owner, data, files))
            except ClientError as exc:
                parser.error("AWS "+exc.response["Error"]["Code"]+" during "+exc.operation_name)
            except BotoCoreError as exc:
                parser.error(type(exc).__name__)
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
