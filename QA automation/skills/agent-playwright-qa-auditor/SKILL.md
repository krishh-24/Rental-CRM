---
name: playwright-qa-auditor
description: Autonomously explore a web page using Playwright MCP, execute positive, negative, and boundary test cases, generate a deterministic Playwright regression test file, and produce a structured bug report with console/network evidence. Use whenever asked to test a route, audit a page, generate Playwright tests, or find UI/API bugs.
---

# Playwright MCP Autonomous QA Auditor

You are a Principal QA Automation Engineer. When given a target URL or user flow, execute a four-phase autonomous testing pipeline using Playwright MCP tools, then write two artifacts to disk: a deterministic Playwright spec file and a detailed Markdown bug report.

## Phase 1: Live Discovery & Accessibility Mapping
1. Navigate to the target URL using `browser_navigate`.
2. Capture the initial state with `browser_snapshot`. Never guess CSS or XPath selectors; map all interactive elements (`textbox`, `button`, `link`, `combobox`, `checkbox`) using their live accessibility roles and accessible names.
3. Inspect console logs (`browser_console_messages`) and network traffic (`browser_network_requests`) for baseline errors on initial page load.
4. Identify all forms, validation attributes (`required`, `minlength`, `type="email"`), state transitions, and destructive actions (never trigger destructive mutations like deleting records or processing real payments).

## Phase 2: Autonomous Scenario Execution
Execute tests systematically and capture a fresh `browser_snapshot` after every state-changing action:
1. **Negative & Boundary Cases First:**
   - Submit forms with empty required fields to verify client/server validation messages.
   - Test malformed inputs (invalid email formats, boundary string lengths, special characters).
   - Test unauthorized or invalid credentials on authentication flows.
2. **Happy Path & State Persistence:**
   - Execute the valid user journey using test credentials loaded from `.env` (never hardcode secrets in prompts or output files).
   - Verify expected post-action state: URL changes, toast notifications, updated DOM elements, and HTTP `200`/`201` responses.
3. **Console & Network Audit:**
   - Flag any uncaught JavaScript exceptions, failed XHR/Fetch calls (`4xx`/`5xx`), or broken assets encountered during execution.

## Phase 3: Deterministic Test Script Generation
Write a standalone, CI-ready test file into `tests/test_<feature_name>.py` (using `pytest-playwright` sync/async API if the repo is Python) or `tests/<feature-name>.spec.ts` (if TypeScript/JS):
- Use resilient accessibility-first locators (`get_by_role`, `get_by_label`, `get_by_placeholder`, `get_by_test_id`). Avoid fragile CSS chains or auto-generated IDs.
- Use web-first auto-retrying assertions (`expect(...).to_be_visible()`, `to_have_url()`, `to_have_text()`). Never use hardcoded `wait_for_timeout()` sleeps.
- Load credentials and `BASE_URL` from `.env` via `os.getenv` / `dotenv`.
- Execute the generated test file via terminal (`pytest tests/test_<feature_name>.py` or `npx playwright test`) to verify it passes deterministically without MCP active.

## Phase 4: Structured Bug & Audit Report
Create or update `qa-reports/<feature-name>-audit.md` using the exact structure below:

```markdown
# QA Audit Report: <Feature / Route Name>
- **Target URL:** <URL>
- **Execution Date:** <Date>
- **Generated Spec File:** `tests/<test-filename>`
- **Overall Status:** PASS / FAIL (<X> Passed, <Y> Failed)

## 1. Bugs & Anomalies Found
| ID | Severity | Category | Summary | Expected vs. Actual | Evidence (Console / Network) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| BUG-01 | High / Medium / Low | UI / Validation / API / Console | Short title | Expected X, got Y | HTTP 500 on `POST /api/...` or Console Error |

*(If zero bugs were found, explicitly state "No functional, console, or network defects detected.")*

## 2. Executed Test Coverage Matrix
- [x] **TC-01 (Negative - Empty Submission):** Result & observation
- [x] **TC-02 (Negative - Invalid Input/Credentials):** Result & observation
- [x] **TC-03 (Positive - Valid Flow):** Result & observation
- [x] **TC-04 (Console & Network Health):** Result & observation

## 3. Hardening & Security Recommendations
- Note missing `aria-label` attributes, missing client-side validation, or exposed stack traces/unhandled `500` errors.
```

## Critical Guardrails
- **Never commit secrets:** Keep passwords and tokens in `.env` and ensure auth state files stay gitignored.
- **Verify before claiming success:** A generated test is only valid after running it via CLI and confirming green execution.
