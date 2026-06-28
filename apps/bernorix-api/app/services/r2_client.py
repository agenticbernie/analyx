"""Cloudflare R2 S3-compatible storage client.

Provides upload, download, list, and delete operations for the
``bernorix-papers`` bucket. All operations log for debugging.
"""

import io
import logging
import os
from typing import List, Optional

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError, BotoCoreError

logger = logging.getLogger(__name__)

_R2_ENDPOINT = os.getenv("R2_ENDPOINT", "")
_R2_ACCESS_KEY = os.getenv("R2_ACCESS_KEY", "")
_R2_SECRET_KEY = os.getenv("R2_SECRET_KEY", "")
_R2_BUCKET = os.getenv("R2_BUCKET", "bernorix-papers")

_R2_ENABLED = bool(_R2_ENDPOINT and _R2_ACCESS_KEY and _R2_SECRET_KEY)

_DEFAULT_PRESIGN_EXPIRY = 3600  # 1 hour


def _get_client():
    """Return a boto3 S3 client configured for Cloudflare R2."""
    return boto3.client(
        "s3",
        endpoint_url=_R2_ENDPOINT,
        aws_access_key_id=_R2_ACCESS_KEY,
        aws_secret_access_key=_R2_SECRET_KEY,
        region_name="auto",
        config=BotoConfig(
            retries={"max_attempts": 3, "mode": "standard"},
            connect_timeout=10,
            read_timeout=30,
        ),
    )


def ensure_bucket() -> bool:
    """Create the R2 bucket if it does not already exist.

    Returns True if the bucket is ready, False on failure.
    """
    if not _R2_ENABLED:
        logger.warning("R2 credentials not configured — R2 storage disabled")
        return False
    try:
        client = _get_client()
        client.head_bucket(Bucket=_R2_BUCKET)
        logger.info("R2 bucket '%s' exists", _R2_BUCKET)
        return True
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "")
        if code == "404" or code == "NoSuchBucket":
            try:
                client.create_bucket(Bucket=_R2_BUCKET)
                logger.info("Created R2 bucket '%s'", _R2_BUCKET)
                return True
            except (ClientError, BotoCoreError) as exc:
                logger.exception("Failed to create R2 bucket: %s", exc)
                return False
        logger.exception("R2 head_bucket failed: %s", e)
        return False
    except BotoCoreError as exc:
        logger.exception("R2 connectivity error: %s", exc)
        return False


def upload_fileobj(data: bytes, key: str) -> bool:
    """Upload bytes to R2 at *key*.

    Args:
        data: File content as bytes.
        key: R2 object key (e.g. ``papers/{paper_id}/file.pdf``).

    Returns:
        True on success, False on failure.
    """
    try:
        client = _get_client()
        client.put_object(
            Bucket=_R2_BUCKET,
            Key=key,
            Body=data,
        )
        logger.info("R2 upload succeeded: key=%s size=%d", key, len(data))
        return True
    except (ClientError, BotoCoreError) as exc:
        logger.exception("R2 upload failed: key=%s", key)
        return False


def download_fileobj(key: str) -> Optional[bytes]:
    """Download an object from R2 as bytes.

    Args:
        key: R2 object key.

    Returns:
        File content as bytes, or None on failure.
    """
    try:
        client = _get_client()
        resp = client.get_object(Bucket=_R2_BUCKET, Key=key)
        data = resp["Body"].read()
        logger.info("R2 download succeeded: key=%s size=%d", key, len(data))
        return data
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "")
        if code == "NoSuchKey":
            logger.warning("R2 key not found: %s", key)
        else:
            logger.exception("R2 download failed: key=%s", key)
        return None
    except BotoCoreError as exc:
        logger.exception("R2 download error: key=%s", key)
        return None


def list_objects(prefix: str = "") -> List[str]:
    """List object keys under *prefix*.

    Args:
        prefix: Optional key prefix to filter by.

    Returns:
        List of matching object keys.
    """
    try:
        client = _get_client()
        keys: List[str] = []
        paginator = client.get_paginator("list_objects_v2")
        pages = paginator.paginate(Bucket=_R2_BUCKET, Prefix=prefix)
        for page in pages:
            for obj in page.get("Contents", []):
                keys.append(obj["Key"])
        return keys
    except (ClientError, BotoCoreError) as exc:
        logger.exception("R2 list_objects failed: prefix=%s", prefix)
        return []


def delete_object(key: str) -> bool:
    """Delete an object from R2.

    Args:
        key: R2 object key to delete.

    Returns:
        True on success, False on failure.
    """
    try:
        client = _get_client()
        client.delete_object(Bucket=_R2_BUCKET, Key=key)
        logger.info("R2 delete succeeded: key=%s", key)
        return True
    except (ClientError, BotoCoreError) as exc:
        logger.exception("R2 delete failed: key=%s", key)
        return False
