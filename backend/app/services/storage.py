import os
from pathlib import Path
from typing import Optional
import boto3
from botocore.exceptions import ClientError
from app.core.config import get_settings


class StorageService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._s3_client = None
        if self.settings.STORAGE_MODE == "s3":
            self._s3_client = boto3.client(
                "s3",
                endpoint_url=self.settings.S3_ENDPOINT,
                aws_access_key_id=self.settings.S3_ACCESS_KEY,
                aws_secret_access_key=self.settings.S3_SECRET_KEY,
            )
            self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        if not self._s3_client:
            return
        try:
            self._s3_client.head_bucket(Bucket=self.settings.S3_BUCKET)
        except ClientError:
            try:
                self._s3_client.create_bucket(Bucket=self.settings.S3_BUCKET)
            except Exception:
                pass

    def save_bytes(self, key: str, data: bytes) -> str:
        if self.settings.STORAGE_MODE == "s3" and self._s3_client:
            self._s3_client.put_object(
                Bucket=self.settings.S3_BUCKET,
                Key=key,
                Body=data,
                ServerSideEncryption="AES256",
            )
            return key
        target = Path(self.settings.LOCAL_STORAGE_DIR) / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def read_bytes(self, key: str) -> bytes:
        if self.settings.STORAGE_MODE == "s3" and self._s3_client:
            resp = self._s3_client.get_object(Bucket=self.settings.S3_BUCKET, Key=key)
            return resp["Body"].read()
        target = Path(self.settings.LOCAL_STORAGE_DIR) / key
        if not target.exists():
            raise FileNotFoundError(f"Storage object not found: {key}")
        return target.read_bytes()

    def delete_object(self, key: Optional[str]) -> None:
        if not key:
            return
        if self.settings.STORAGE_MODE == "s3" and self._s3_client:
            try:
                self._s3_client.delete_object(Bucket=self.settings.S3_BUCKET, Key=key)
            except Exception:
                pass
            return
        target = Path(self.settings.LOCAL_STORAGE_DIR) / key
        if target.exists():
            try:
                os.remove(target)
            except OSError:
                pass


storage_service = StorageService()
