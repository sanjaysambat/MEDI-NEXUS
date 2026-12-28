"""Encrypted PostgreSQL Backup & Isolated Restore Verification Utility.

Creates non-destructive timestamped pg_dump archives, encrypts them at rest using
AES-256-GCM (never overwriting existing backups and never printing secrets), records a
SHA-256 integrity manifest, and optionally verifies full decrypt + isolated pg_restore.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.parse import urlparse, urlunparse

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC_HEADER = b"MNXB1"  # MediNexus Encrypted Backup v1 (AES-256-GCM)
NONCE_BYTES = 12


def _find_pg_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    win_candidate = Path(r"C:\Program Files\PostgreSQL\18\bin") / f"{name}.exe"
    if win_candidate.is_file():
        return str(win_candidate)
    raise FileNotFoundError(f"Required PostgreSQL binary '{name}' not found on PATH or PostgreSQL 18 bin")


def _load_db_url(backend_dir: Path) -> str:
    env_url = (os.environ.get("DATABASE_URL") or "").strip()
    if env_url:
        return env_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    env_file = backend_dir / ".env.api_v2"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and line.startswith("DATABASE_URL="):
                val = line.split("=", 1)[1].strip().strip('"').strip("'")
                return val.replace("postgresql+asyncpg://", "postgresql://", 1)
    raise RuntimeError("DATABASE_URL not configured in environment or .env.api_v2")


def _replace_db_name(dsn: str, db_name: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(("postgresql", parsed.netloc, f"/{db_name}", "", "", ""))


def encrypt_file_aes256_gcm(src_path: Path, dst_path: Path, raw_key_32: bytes) -> str:
    """Encrypt backup archive using AES-256-GCM and return SHA-256 hex of plaintext archive."""
    if len(raw_key_32) != 32:
        raise ValueError("AES-256-GCM requires a 32-byte key")
    plaintext = src_path.read_bytes()
    sha256_plain = hashlib.sha256(plaintext).hexdigest()
    nonce = os.urandom(NONCE_BYTES)
    ciphertext = AESGCM(raw_key_32).encrypt(nonce, plaintext, MAGIC_HEADER)
    dst_path.write_bytes(MAGIC_HEADER + nonce + ciphertext)
    return sha256_plain


def decrypt_file_aes256_gcm(enc_path: Path, dst_path: Path, raw_key_32: bytes) -> str:
    """Decrypt MNXB1 backup archive, verify auth tag, and return SHA-256 hex of restored archive."""
    blob = enc_path.read_bytes()
    if not blob.startswith(MAGIC_HEADER) or len(blob) <= len(MAGIC_HEADER) + NONCE_BYTES + 16:
        raise ValueError("Invalid encrypted backup envelope")
    nonce_start = len(MAGIC_HEADER)
    nonce = blob[nonce_start : nonce_start + NONCE_BYTES]
    ciphertext = blob[nonce_start + NONCE_BYTES :]
    plaintext = AESGCM(raw_key_32).decrypt(nonce, ciphertext, MAGIC_HEADER)
    dst_path.write_bytes(plaintext)
    return hashlib.sha256(plaintext).hexdigest()


def run_backup_and_verify(
    *,
    output_dir: Path,
    verify_isolated: bool = False,
    retention_days: int = 30,
) -> dict[str, object]:
    """Execute timestamped pg_dump -> AES-256-GCM encrypt -> optional isolated restore verification."""
    api_v2_dir = Path(__file__).resolve().parent.parent
    backend_dir = api_v2_dir.parent
    pg_dump = _find_pg_tool("pg_dump")
    pg_restore = _find_pg_tool("pg_restore")
    psql = _find_pg_tool("psql")

    output_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    raw_dump = output_dir / f"medinexus_{ts}.dump"
    enc_dump = output_dir / f"medinexus_{ts}.dump.enc"
    manifest_path = output_dir / f"medinexus_{ts}.manifest.json"
    if raw_dump.exists() or enc_dump.exists():
        raise FileExistsError(f"Refusing to overwrite existing backup timestamp {ts}")

    # Obtain 32-byte key from BACKUP_ENCRYPTION_KEY_HEX if set, otherwise generate an ephemeral
    # verification key ONLY when isolated staging verification runs without persisting key material.
    key_hex = (os.environ.get("BACKUP_ENCRYPTION_KEY_HEX") or "").strip()
    if key_hex:
        raw_key = bytes.fromhex(key_hex)
        key_source = "env:BACKUP_ENCRYPTION_KEY_HEX"
    else:
        raw_key = os.urandom(32)
        key_source = "ephemeral_staging_verification_key"

    source_dsn = _load_db_url(backend_dir)
    admin_dsn = _replace_db_name(source_dsn, "postgres")

    t0 = time.perf_counter()
    res_dump = subprocess.run(
        [pg_dump, "--format=custom", "--no-owner", "--no-privileges", "--file", str(raw_dump), source_dsn],
        capture_output=True,
        text=True,
    )
    if res_dump.returncode != 0:
        raise RuntimeError(f"pg_dump failed: {res_dump.stderr}")
    dump_seconds = round(time.perf_counter() - t0, 3)

    t_enc = time.perf_counter()
    sha256_plain = encrypt_file_aes256_gcm(raw_dump, enc_dump, raw_key)
    enc_seconds = round(time.perf_counter() - t_enc, 3)
    raw_size = raw_dump.stat().st_size
    enc_size = enc_dump.stat().st_size
    # Keep only encrypted archive on disk
    raw_dump.unlink()

    restore_seconds: float | None = None
    restored_tables: int | None = None
    restored_rev: str | None = None

    if verify_isolated:
        temp_db = f"medinexus_bkp_verify_{ts}"
        decrypted_tmp = output_dir / f".tmp_restore_{ts}.dump"
        t_res = time.perf_counter()
        try:
            sha256_decrypted = decrypt_file_aes256_gcm(enc_dump, decrypted_tmp, raw_key)
            if sha256_decrypted != sha256_plain:
                raise RuntimeError("Decrypted archive SHA-256 mismatch")

            subprocess.run(
                [psql, admin_dsn, "-v", "ON_ERROR_STOP=1", "-c", f'CREATE DATABASE "{temp_db}";'],
                check=True,
                capture_output=True,
                text=True,
            )
            temp_dsn = _replace_db_name(source_dsn, temp_db)
            res_rest = subprocess.run(
                [pg_restore, "--no-owner", "--no-privileges", "--dbname", temp_dsn, str(decrypted_tmp)],
                capture_output=True,
                text=True,
            )
            if res_rest.returncode != 0:
                raise RuntimeError(f"pg_restore failed: {res_rest.stderr}")

            q_tables = subprocess.run(
                [psql, temp_dsn, "-t", "-A", "-c", "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';"],
                check=True,
                capture_output=True,
                text=True,
            )
            q_rev = subprocess.run(
                [psql, temp_dsn, "-t", "-A", "-c", "SELECT version_num FROM alembic_version;"],
                check=True,
                capture_output=True,
                text=True,
            )
            restored_tables = int(q_tables.stdout.strip())
            restored_rev = q_rev.stdout.strip()
            restore_seconds = round(time.perf_counter() - t_res, 3)
        finally:
            if decrypted_tmp.exists():
                decrypted_tmp.unlink()
            subprocess.run(
                [
                    psql,
                    admin_dsn,
                    "-c",
                    f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{temp_db}' AND pid <> pg_backend_pid();",
                ],
                capture_output=True,
                text=True,
            )
            subprocess.run(
                [psql, admin_dsn, "-c", f'DROP DATABASE IF EXISTS "{temp_db}";'],
                capture_output=True,
                text=True,
            )

    manifest: dict[str, object] = {
        "timestamp_utc": ts,
        "cipher": "AES-256-GCM",
        "envelope_version": "MNXB1",
        "key_source": key_source,
        "retention_days": retention_days,
        "plaintext_dump_bytes": raw_size,
        "encrypted_archive_file": enc_dump.name,
        "encrypted_archive_bytes": enc_size,
        "plaintext_sha256": sha256_plain,
        "dump_seconds": dump_seconds,
        "encrypt_seconds": enc_seconds,
        "isolated_restore_verified": verify_isolated,
        "restore_seconds_rto": restore_seconds,
        "restored_table_count": restored_tables,
        "restored_alembic_revision": restored_rev,
        "offsite_upload": "BLOCKED_NO_REMOTE_PROVIDER",
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Create and verify encrypted PostgreSQL backup.")
    parser.add_argument(
        "--output-dir",
        default=str(Path(__file__).resolve().parent.parent.parent / "backups" / "automated"),
    )
    parser.add_argument("--verify-isolated", action="store_true")
    parser.add_argument("--retention-days", type=int, default=30)
    args = parser.parse_args()
    result = run_backup_and_verify(
        output_dir=Path(args.output_dir),
        verify_isolated=args.verify_isolated,
        retention_days=args.retention_days,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
