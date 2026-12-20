#!/usr/bin/env python3
"""Update sources/*.json from official clice-io GitHub Releases."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SOURCES_DIR = ROOT / "sources"
API_BASE = "https://api.github.com"

PACKAGES: dict[str, dict[str, Any]] = {
    "clice": {
        "repo": "clice-io/clice",
        "prerelease": False,
        "asset": "clice-{version}.{target}.tar.gz",
        "targets": {
            "x86_64-linux": "x86_64-unknown-linux-musl",
            "aarch64-linux": "aarch64-unknown-linux-musl",
            "aarch64-darwin": "aarch64-apple-darwin",
            "x86_64-darwin": "x86_64-apple-darwin",
        },
    },
    "clice-nightly": {
        "repo": "clice-io/clice",
        "prerelease": True,
        "asset": "clice-{version}.{target}.tar.gz",
        "targets": {
            "x86_64-linux": "x86_64-unknown-linux-musl",
            "aarch64-linux": "aarch64-unknown-linux-musl",
            "aarch64-darwin": "aarch64-apple-darwin",
            "x86_64-darwin": "x86_64-apple-darwin",
        },
    },
    "xclang": {
        "repo": "clice-io/xclang",
        "prerelease": False,
        "asset": "xclang-{version}-{target}.tar.xz",
        "targets": {
            "x86_64-linux": "x86_64-unknown-linux-musl",
            "aarch64-linux": "aarch64-unknown-linux-musl",
            "aarch64-darwin": "aarch64-apple-darwin",
            "x86_64-darwin": "x86_64-apple-darwin",
        },
    },
}

SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def github_headers(*, accept: str = "application/vnd.github+json") -> dict[str, str]:
    headers = {
        "Accept": accept,
        "User-Agent": "clice-io-nix-updater",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_json(url: str) -> Any:
    req = urllib.request.Request(url, headers=github_headers())
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers=github_headers(accept="*/*"))
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def hex_to_sri(hex_digest: str) -> str:
    if not SHA256_HEX_RE.match(hex_digest):
        raise ValueError(f"invalid sha256 hex digest: {hex_digest!r}")
    raw = bytes.fromhex(hex_digest)
    return "sha256-" + base64.b64encode(raw).decode("ascii")


def parse_sha256sums(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, name = parts[0], parts[1].lstrip("*")
        if SHA256_HEX_RE.match(digest):
            result[name] = digest.lower()
    return result


def extract_release_source(release: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any] | None:
    if release.get("draft"):
        return None
    if bool(release.get("prerelease")) != bool(spec["prerelease"]):
        return None

    tag = release["tag_name"]
    version = tag.removeprefix("v")
    assets_by_name = {a["name"]: a for a in release.get("assets", [])}

    sums_fallback: dict[str, str] | None = None
    platforms: dict[str, dict[str, str]] = {}

    for system, target in spec["targets"].items():
        asset_name = spec["asset"].format(version=version, target=target)
        asset = assets_by_name.get(asset_name)
        if asset is None:
            return None

        hex_digest: str | None = None
        digest_field = asset.get("digest") or ""
        if isinstance(digest_field, str) and digest_field.startswith("sha256:"):
            candidate = digest_field.removeprefix("sha256:")
            if SHA256_HEX_RE.match(candidate):
                hex_digest = candidate.lower()

        if hex_digest is None:
            if sums_fallback is None:
                sums_asset = assets_by_name.get("SHA256SUMS")
                if sums_asset is not None:
                    sums_fallback = parse_sha256sums(fetch_text(sums_asset["browser_download_url"]))
                else:
                    sums_fallback = {}
            hex_digest = sums_fallback.get(asset_name)

        if hex_digest is None:
            return None

        platforms[system] = {
            "url": asset["browser_download_url"],
            "hash": hex_to_sri(hex_digest),
        }

    return {
        "version": version,
        "tag": tag,
        "platforms": platforms,
    }


def resolve_latest(spec: dict[str, Any]) -> dict[str, Any]:
    repo = spec["repo"]
    # For stable releases, /releases/latest avoids pagination issues when many
    # prereleases sit ahead of the newest stable tag.
    if not spec["prerelease"]:
        try:
            latest = fetch_json(f"{API_BASE}/repos/{repo}/releases/latest")
            resolved = extract_release_source(latest, spec)
            if resolved is not None:
                return resolved
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise

    for page in range(1, 6):
        releases = fetch_json(f"{API_BASE}/repos/{repo}/releases?per_page=100&page={page}")
        if not releases:
            break
        for release in releases:
            resolved = extract_release_source(release, spec)
            if resolved is not None:
                return resolved

    kind = "prerelease" if spec["prerelease"] else "stable release"
    raise RuntimeError(f"no complete {kind} with all required platform assets found in {repo}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check for updates without modifying sources/*.json (exits 1 if changes are pending).",
    )
    parser.add_argument(
        "--package",
        action="append",
        choices=sorted(PACKAGES.keys()),
        help="Restrict update to specific package(s).",
    )
    parser.add_argument(
        "--summary-file",
        type=Path,
        help="Write a one-line commit summary of updates to this file.",
    )
    args = parser.parse_args()

    selected = args.package or list(PACKAGES.keys())
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)

    updates: list[str] = []
    for name in selected:
        spec = PACKAGES[name]
        source_path = SOURCES_DIR / f"{name}.json"
        current = json.loads(source_path.read_text(encoding="utf-8")) if source_path.exists() else None
        latest = resolve_latest(spec)

        if current == latest:
            print(f"{name}: up to date ({latest['version']})")
            continue

        old_version = current["version"] if current else "<none>"
        new_version = latest["version"]
        if old_version == new_version:
            print(f"{name}: metadata updated ({new_version})")
            updates.append(f"{name} ({new_version})")
        else:
            print(f"{name}: {old_version} -> {new_version}")
            updates.append(f"{name} to {new_version}")

        if not args.check:
            source_path.write_text(json.dumps(latest, indent=2) + "\n", encoding="utf-8")

    if args.summary_file is not None:
        summary = "chore(sources): update " + ", ".join(updates) if updates else ""
        args.summary_file.write_text(summary, encoding="utf-8")

    if args.check and updates:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
