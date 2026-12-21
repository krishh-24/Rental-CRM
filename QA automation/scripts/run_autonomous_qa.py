import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

# Load environment variables from .env in project root
load_dotenv()

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000").rstrip("/")
QA_ROOT = Path("QA automation")
REPORTS_DIR = QA_ROOT / "qa-reports"
TESTS_DIR = QA_ROOT / "TypeScript" / "test"

# Default headless CLI: "copilot" (GitHub Copilot CLI) or "claude" (Claude Code)
DEFAULT_AGENT_CLI = os.getenv("QA_AGENT_CLI", "copilot")


def discover_django_endpoints() -> list[str]:
    """Extract clean, testable routes via Django's manage.py shell."""
    django_script = (
        "from django.urls import get_resolver\n"
        "def walk(patterns, prefix=''):\n"
        "    for p in patterns:\n"
        "        route = prefix + str(p.pattern)\n"
        "        if hasattr(p, 'url_patterns'):\n"
        "            walk(p.url_patterns, route)\n"
        "        else:\n"
        "            print('/' + route.lstrip('^').rstrip('$'))\n"
        "walk(get_resolver().url_patterns)\n"
    )
    res = subprocess.run(
        [sys.executable, "manage.py", "shell", "-c", django_script],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        print(f"[ERROR] Django URL discovery failed:\n{res.stderr}")
        sys.exit(1)

    raw_routes = [
        line.strip() for line in res.stdout.splitlines() if line.strip().startswith("/")
    ]

    # Filter out admin, static, logout, debug, and unresolved dynamic <int:pk> routes
    excluded_prefixes = ("/admin", "/static", "/media", "/logout", "/__debug__")
    clean_routes = []
    for route in sorted(set(raw_routes)):
        if any(route.startswith(prefix) for prefix in excluded_prefixes):
            continue
        if "logout" in route.lower():
            continue
        if "<" in route or ">" in route or "(" in route:
            continue
        clean_routes.append(route)

    # Prioritize /login/ first so authentication is validated before protected pages
    clean_routes.sort(key=lambda r: (0 if "login" in r.lower() else 1, r))
    return clean_routes

# Convert a route to a slug for file naming
def slugify_route(route: str) -> str:
    if route == "/":
        return "home"
    return re.sub(r"[^a-zA-Z0-9]+", "-", route.strip("/")).strip("-").lower()

# Resolve the full path of the CLI executable, ensuring it exists in the system PATH
def resolve_cli_executable(cli_name: str) -> str:
    """Resolve full executable path on Windows (.cmd / .exe) or Unix."""
    resolved = shutil.which(cli_name)
    if not resolved:
        print(
            f"[ERROR] '{cli_name}' CLI not found in PATH. "
            f"Install it or set QA_AGENT_CLI to your installed agent CLI."
        )
        sys.exit(1)
    return resolved

# Run the autonomous QA agent for a specific endpoint, generating a Playwright spec and audit report
def run_agent_for_endpoint(route: str, slug: str, cli_path: str, cli_type: str) -> bool:
    target_url = f"{BASE_URL}{route}"
    spec_rel_path = f"QA automation/TypeScript/test/{slug}.spec.ts"
    report_rel_path = f"QA automation/qa-reports/{slug}-audit.md"

    prompt = (
        f"Use the playwright-qa-auditor skill to autonomously test {target_url} using live Playwright MCP browser tools. "
        f"You have Playwright MCP tools enabled (browser_navigate, browser_snapshot, browser_click, etc.). "
        f"Perform live discovery with a visible, headed browser session. "
        f"If this route requires authentication, log in first using TEST_USER_EMAIL and TEST_USER_PASSWORD from .env. "
        f"Execute positive, negative, and boundary test cases on the page via Playwright MCP. "
        f"1. Save a standalone, deterministic TypeScript Playwright test file to `{spec_rel_path}` "
        f"and run `npm --prefix \"QA automation/TypeScript\" exec playwright test test/{slug}.spec.ts --headed` to verify it passes visibly. "
        f"2. Write a comprehensive, detailed audit report to `{report_rel_path}` containing: "
        f"every executed test case (steps, inputs, expected vs actual outcome), HTTP status codes, "
        f"console/network errors, and severity-ranked bugs with reproduction steps."
    )

    print(f"\n{'='*70}")
    print(f"[QA PIPELINE] Testing Endpoint : {target_url}")
    print(f"[QA PIPELINE] Output Spec      : {spec_rel_path}")
    print(f"[QA PIPELINE] Output Report    : {report_rel_path}")
    print(f"{'='*70}\n")

    if cli_type == "copilot":
        cmd = [cli_path, "-p", prompt, "--allow-all-tools", "--trust-folder"]
    else:
        cmd = [cli_path, "-p", prompt, "--dangerously-skip-permissions"]

    result = subprocess.run(cmd, text=True)
    spec_exists = Path(spec_rel_path).exists()
    report_exists = Path(report_rel_path).exists()
    return result.returncode == 0 and spec_exists and report_exists


def print_terminal_summary(results: list[dict]) -> None:
    print(f"\n{'='*70}")
    print("                AUTONOMOUS QA EXECUTION SUMMARY")
    print(f"{'='*70}")
    print(f"Base URL: {BASE_URL}")
    print(f"Total Endpoints Processed: {len(results)}\n")
    print(f"{'Endpoint':<32} | {'Status'}")
    print(f"{'-'*32}-|-{'-'*30}")
    for item in results:
        if item["skipped"]:
            status = "SKIPPED (Already Audited)"
        elif item["success"]:
            status = "PASS"
        else:
            status = "ACTION NEEDED"
        print(f"{item['route']:<32} | {status}")
    print(f"{'='*70}\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Autonomous per-endpoint Playwright MCP QA & Audit Pipeline"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-test all endpoints even if a .spec.ts and audit report already exist.",
    )
    parser.add_argument(
        "--endpoint",
        type=str,
        default=None,
        help="Run the pipeline for a single specific route (e.g., --endpoint /rentals/shops/).",
    )
    parser.add_argument(
        "--cli",
        type=str,
        default=DEFAULT_AGENT_CLI,
        choices=["claude", "copilot"],
        help="Headless agent CLI to invoke (default: claude).",
    )
    args = parser.parse_args()

    TESTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    cli_path = resolve_cli_executable(args.cli)

    if args.endpoint:
        route = args.endpoint if args.endpoint.startswith("/") else f"/{args.endpoint}"
        endpoints = [route]
    else:
        endpoints = discover_django_endpoints()

    print(f"[DISCOVERY] Endpoints queued ({len(endpoints)}): {endpoints}")

    summary = []
    for route in endpoints:
        slug = slugify_route(route)
        spec_file = TESTS_DIR / f"{slug}.spec.ts"
        report_file = REPORTS_DIR / f"{slug}-audit.md"

        if not args.force and spec_file.exists() and report_file.exists():
            print(f"[SKIP] {route} already has {spec_file} and {report_file}. Use --force to re-run.")
            summary.append({"route": route, "slug": slug, "success": True, "skipped": True})
            continue

        success = run_agent_for_endpoint(route, slug, cli_path, args.cli)
        summary.append({"route": route, "slug": slug, "success": success, "skipped": False})

    print_terminal_summary(summary)


if __name__ == "__main__":
    main()