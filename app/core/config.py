from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    app_name: str = "Demo API"
    debug: bool = False
    database_url: str
    log_dir: str = "storage/logs"
    log_level: str = "INFO"

    # Frontend origins allowed to call the API from a browser, e.g. ["http://localhost:3000"]. Empty: none.
    cors_origins: list[str] = []

    token_expire_minutes: int | None = None  # as sanctum.expiration: None = tokens live until logout

    # python -m app.seeders. No password: a random one is generated and printed once.
    seed_admin_email: str = "admin@example.com"
    seed_admin_password: str | None = None

    storage_driver: Literal["local", "s3"] = "local"
    storage_local_dir: str = "storage/app"
    storage_local_url: str = "/files"
    s3_bucket: str = ""
    s3_region: str | None = None
    s3_endpoint_url: str | None = None  # MinIO, R2, Spaces...; empty for AWS
    s3_access_key: str | None = None  # empty: boto3 reads AWS_* env vars or the IAM role
    s3_secret_key: str | None = None
    s3_public_url: str | None = None  # public bucket or CDN; empty: presigned URLs


settings = Settings()
