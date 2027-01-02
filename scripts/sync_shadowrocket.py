"""Sync and convert MetaCubeX/meta-rules-dat lists to Shadowrocket format."""

from __future__ import annotations

import argparse
import concurrent.futures
import ipaddress
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Literal

RuleKind = Literal["domain", "ip"]

UPSTREAM_BASE = "https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/meta/geo"
DEFAULT_PROXY = "http://127.0.0.1:7890"
REQUEST_TIMEOUT_SECONDS = 30
MAX_FETCH_ATTEMPTS = 3
MAX_WORKERS = 8

DOMAIN_LINE_RE = re.compile(
    r"^\.?[A-Za-z0-9_](?:[A-Za-z0-9_-]*[A-Za-z0-9_])?"
    r"(?:\.[A-Za-z0-9_](?:[A-Za-z0-9_-]*[A-Za-z0-9_])?)*$"
)
IP_LINE_RE = re.compile(r"^(IP-CIDR|IP-CIDR6),([^,]+),no-resolve$")
COUNT_HEADER_RE = re.compile(r"^# Count:\s*(\d+)$")

DOMAIN_SPECS: tuple[tuple[str, str], ...] = (
    ("private", "private.list"),
    ("category-ads-all", "category-ads-all.list"),
    ("cn", "cn.list"),
    ("category-scholar-!cn", "scholar-noncn.list"),
    ("category-ai-!cn", "ai-noncn.list"),
    ("apple-cn", "apple-cn.list"),
    ("apple", "apple.list"),
    ("youtube", "youtube.list"),
    ("google", "google.list"),
    ("meta", "meta.list"),
    ("paypal", "paypal.list"),
    ("cloudflare", "cloudflare.list"),
    ("reddit", "reddit.list"),
    ("category-ecommerce", "category-ecommerce.list"),
    ("stripe", "stripe.list"),
    ("telegram", "telegram.list"),
    ("x", "x.list"),
    ("microsoft", "microsoft.list"),
    ("geolocation-!cn", "geolocation-noncn.list"),
)

IP_SPECS: tuple[tuple[str, str], ...] = (
    ("private", "private.list"),
    ("cn", "cn.list"),
    ("telegram", "telegram.list"),
    ("google", "google.list"),
    ("cloudflare", "cloudflare.list"),
)

SAMPLE_DOMAIN_ASSERTIONS: dict[str, tuple[str, ...]] = {
    "cn.list": (".amemv.com", ".douyinpic.com", ".xiaohongshu.com"),
    "ai-noncn.list": (".openai.com", ".claude.ai"),
    "reddit.list": (".reddit.com", ".redd.it"),
    "category-ecommerce.list": (".walmart.com", ".ebay.com", ".costco.com"),
    "stripe.list": (".stripe.com", ".stripecdn.com"),
    "apple-cn.list": ("appldnld.apple.com", "swcdn.apple.com"),
    "geolocation-noncn.list": (".wikipedia.org", ".discord.com", ".netflix.com"),
}


@dataclass(frozen=True)
class RuleTarget:
    """Definition of a single upstream-to-Shadowrocket rule file conversion."""

    kind: RuleKind
    upstream_name: str
    output_filename: str

    @property
    def upstream_subdir(self) -> str:
        return "geosite" if self.kind == "domain" else "geoip"

    @property
    def directive(self) -> str:
        return "DOMAIN-SET" if self.kind == "domain" else "RULE-SET"

    @property
    def upstream_url(self) -> str:
        return f"{UPSTREAM_BASE}/{self.upstream_subdir}/{self.upstream_name}.list"

    def output_path(self, shadowrocket_dir: Path) -> Path:
        return shadowrocket_dir / self.kind / self.output_filename


@dataclass(frozen=True)
class SyncResult:
    """Result summary for a synced rule target."""

    target: RuleTarget
    upstream_unique_count: int
    output_count: int
    output_path: Path


def build_targets() -> tuple[RuleTarget, ...]:
    """Build the complete ordered list of 19 domain and 5 IP rule targets."""
    domain_targets = tuple(
        RuleTarget(kind="domain", upstream_name=src, output_filename=dst)
        for src, dst in DOMAIN_SPECS
    )
    ip_targets = tuple(
        RuleTarget(kind="ip", upstream_name=src, output_filename=dst)
        for src, dst in IP_SPECS
    )
    return domain_targets + ip_targets


def build_opener(proxy: str) -> urllib.request.OpenerDirector:
    """Create a urllib opener configured with an optional HTTP/HTTPS proxy."""
    if proxy:
        handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def fetch_text(url: str, opener: urllib.request.OpenerDirector) -> str:
    """Fetch UTF-8 text from an upstream URL with bounded retries."""
    last_error: Exception | None = None
    for attempt in range(1, MAX_FETCH_ATTEMPTS + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "proxy-rules-sync/1.0"},
            )
            with opener.open(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
                return resp.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < MAX_FETCH_ATTEMPTS:
                time.sleep(attempt)
    raise RuntimeError(f"Failed to fetch {url} after {MAX_FETCH_ATTEMPTS} attempts: {last_error}")


def deduplicate_preserving_order(items: list[str]) -> list[str]:
    """Return unique items while preserving original first-seen order."""
    return list(dict.fromkeys(items))


def extract_upstream_lines(raw_text: str) -> list[str]:
    """Extract stripped, non-empty, non-comment unique lines in original order."""
    lines: list[str] = []
    for raw_line in raw_text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append(stripped)
    return deduplicate_preserving_order(lines)


def convert_domain_line(line: str) -> str:
    """Convert an upstream geosite line into Shadowrocket DOMAIN-SET format."""
    if "*" in line or any(ch.isspace() for ch in line) or "," in line:
        raise ValueError(f"Unsupported domain syntax in upstream line: {line!r}")
    converted = f".{line[2:]}" if line.startswith("+.") else line
    validate_domain_rule(converted)
    return converted


def convert_ip_line(line: str) -> str:
    """Convert an upstream geoip CIDR line into Shadowrocket RULE-SET format."""
    net = ipaddress.ip_network(line, strict=False)
    prefix = "IP-CIDR6" if net.version == 6 else "IP-CIDR"
    converted = f"{prefix},{net.with_prefixlen},no-resolve"
    validate_ip_rule(converted)
    return converted


def validate_domain_rule(line: str) -> None:
    """Validate a single Shadowrocket DOMAIN-SET line."""
    if line.startswith("+.") or "*" in line or not DOMAIN_LINE_RE.match(line):
        raise ValueError(f"Invalid DOMAIN-SET rule: {line!r}")


def validate_ip_rule(line: str) -> None:
    """Validate a single Shadowrocket IP RULE-SET line."""
    match = IP_LINE_RE.match(line)
    if not match:
        raise ValueError(f"Invalid IP RULE-SET rule: {line!r}")
    prefix, cidr, _ = line.split(",")
    net = ipaddress.ip_network(cidr, strict=True)
    expected_prefix = "IP-CIDR6" if net.version == 6 else "IP-CIDR"
    if prefix != expected_prefix:
        raise ValueError(f"IP version mismatch in rule {line!r}: expected {expected_prefix}")


CONVERTERS: dict[RuleKind, Callable[[str], str]] = {
    "domain": convert_domain_line,
    "ip": convert_ip_line,
}

VALIDATORS: dict[RuleKind, Callable[[str], None]] = {
    "domain": validate_domain_rule,
    "ip": validate_ip_rule,
}


def render_rule_file(target: RuleTarget, rules: list[str], timestamp: str) -> str:
    """Render header comments and rule lines with LF line endings."""
    header = [
        f"# Shadowrocket {target.directive}",
        f"# Source: {target.upstream_url}",
        f"# Updated: {timestamp}",
        f"# Count: {len(rules)}",
    ]
    return "\n".join([*header, *rules]) + "\n"


def sync_single_target(
    target: RuleTarget,
    shadowrocket_dir: Path,
    opener: urllib.request.OpenerDirector,
    timestamp: str,
) -> SyncResult:
    """Fetch, convert, validate, and write one rule file."""
    raw_text = fetch_text(target.upstream_url, opener)
    upstream_lines = extract_upstream_lines(raw_text)
    if not upstream_lines:
        raise ValueError(f"Upstream list is empty: {target.upstream_url}")

    converter = CONVERTERS[target.kind]
    converted_rules = deduplicate_preserving_order(
        [converter(line) for line in upstream_lines]
    )
    if len(converted_rules) != len(upstream_lines):
        raise ValueError(
            f"Count mismatch for {target.kind}/{target.output_filename}: "
            f"upstream unique={len(upstream_lines)}, converted={len(converted_rules)}"
        )

    out_path = target.output_path(shadowrocket_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(f"{out_path.suffix}.tmp")
    content = render_rule_file(target, converted_rules, timestamp)
    with tmp_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    os.replace(tmp_path, out_path)

    return SyncResult(
        target=target,
        upstream_unique_count=len(upstream_lines),
        output_count=len(converted_rules),
        output_path=out_path,
    )


def verify_generated_files(
    targets: tuple[RuleTarget, ...],
    shadowrocket_dir: Path,
    expected_counts: dict[Path, int] | None = None,
) -> dict[Path, int]:
    """Verify existence, encoding, LF endings, syntax, counts, and sample rules."""
    actual_counts: dict[Path, int] = {}
    errors: list[str] = []

    for target in targets:
        path = target.output_path(shadowrocket_dir)
        if not path.is_file():
            errors.append(f"Missing output file: {path}")
            continue

        raw_bytes = path.read_bytes()
        if not raw_bytes:
            errors.append(f"Empty output file: {path}")
            continue
        if b"\r" in raw_bytes:
            errors.append(f"CRLF/CR detected in {path}; expected LF only")
            continue

        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"Invalid UTF-8 in {path}: {exc}")
            continue

        declared_count: int | None = None
        rules: list[str] = []
        validator = VALIDATORS[target.kind]

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            if not raw_line:
                continue
            if raw_line.startswith("#"):
                count_match = COUNT_HEADER_RE.match(raw_line)
                if count_match:
                    declared_count = int(count_match.group(1))
                continue
            try:
                validator(raw_line)
            except ValueError as exc:
                errors.append(f"{path}:{line_no}: {exc}")
                break
            rules.append(raw_line)

        if not rules:
            errors.append(f"No rule entries found in {path}")
            continue

        if declared_count is None:
            errors.append(f"Missing # Count header in {path}")
        elif declared_count != len(rules):
            errors.append(
                f"Header count mismatch in {path}: header={declared_count}, actual={len(rules)}"
            )

        if expected_counts is not None and path in expected_counts:
            if len(rules) != expected_counts[path]:
                errors.append(
                    f"Upstream count mismatch in {path}: "
                    f"expected={expected_counts[path]}, actual={len(rules)}"
                )

        if target.kind == "domain" and target.output_filename in SAMPLE_DOMAIN_ASSERTIONS:
            rule_set = set(rules)
            for sample in SAMPLE_DOMAIN_ASSERTIONS[target.output_filename]:
                if sample not in rule_set:
                    errors.append(f"Sample domain missing in {path}: {sample}")

        if target.kind == "ip" and target.output_filename == "cn.list":
            has_v4 = any(line.startswith("IP-CIDR,") for line in rules)
            has_v6 = any(line.startswith("IP-CIDR6,") for line in rules)
            if not (has_v4 and has_v6):
                errors.append(f"Sample IP family check failed in {path}: v4={has_v4}, v6={has_v6}")

        actual_counts[path] = len(rules)

    expected_domain = {t.output_filename for t in targets if t.kind == "domain"}
    expected_ip = {t.output_filename for t in targets if t.kind == "ip"}
    actual_domain = {p.name for p in (shadowrocket_dir / "domain").glob("*.list")}
    actual_ip = {p.name for p in (shadowrocket_dir / "ip").glob("*.list")}

    if actual_domain != expected_domain:
        errors.append(
            f"Domain file set mismatch: extra={sorted(actual_domain - expected_domain)}, "
            f"missing={sorted(expected_domain - actual_domain)}"
        )
    if actual_ip != expected_ip:
        errors.append(
            f"IP file set mismatch: extra={sorted(actual_ip - expected_ip)}, "
            f"missing={sorted(expected_ip - actual_ip)}"
        )

    if errors:
        raise RuntimeError("Verification failed:\n- " + "\n- ".join(errors))

    return actual_counts


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Sync MetaCubeX/meta-rules-dat rules to Shadowrocket format."
    )
    parser.add_argument(
        "--proxy",
        default=DEFAULT_PROXY,
        help=f"HTTP/HTTPS proxy URL (default: {DEFAULT_PROXY}; pass '' to disable).",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Validate existing generated files without fetching upstream lists.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run sync and/or verification for all Shadowrocket rule sets."""
    args = parse_args(argv)
    project_root = Path(__file__).resolve().parent.parent
    shadowrocket_dir = project_root / "shadowrocket"
    targets = build_targets()

    expected_counts: dict[Path, int] | None = None
    if not args.verify_only:
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        opener = build_opener(args.proxy.strip())
        results: list[SyncResult] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            future_map = {
                pool.submit(sync_single_target, target, shadowrocket_dir, opener, timestamp): target
                for target in targets
            }
            for future in concurrent.futures.as_completed(future_map):
                results.append(future.result())

        expected_counts = {res.output_path: res.upstream_unique_count for res in results}

    counts = verify_generated_files(targets, shadowrocket_dir, expected_counts=expected_counts)

    domain_targets = [t for t in targets if t.kind == "domain"]
    ip_targets = [t for t in targets if t.kind == "ip"]
    print(f"Verified {len(domain_targets)} domain files and {len(ip_targets)} IP files:")
    for target in targets:
        out_path = target.output_path(shadowrocket_dir)
        print(f"  [{target.kind:6s}] {target.upstream_name:22s} -> {target.output_filename:24s} ({counts[out_path]:,} rules)")
    print("All checks and sample assertions passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
