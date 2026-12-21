# QA Audit Report: Accounts Login
- **Target URL:** `http://localhost:8000/accounts/login/`
- **Execution Date:** 2026-11-25
- **Generated Spec File:** `TypeScript/test/accounts-login.spec.ts`
- **Overall Status:** PASS (4 Passed, 0 Failed)

## 1. Bugs & Anomalies Found
No functional, console, or network defects detected.

| ID | Severity | Category | Summary | Expected vs. Actual | Evidence (Console / Network) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| — | — | — | No confirmed defects; there are no bug reproduction steps to report. | Authentication rejected invalid inputs and accepted the configured test account. | Invalid login POSTs returned HTTP 200; successful login returned HTTP 302 followed by dashboard HTTP 200. No console errors, warnings, or failed requests were observed. |

### Executed cases

| Case | Steps and inputs | Expected outcome | Actual outcome |
| :--- | :--- | :--- | :--- |
| **TC-01 — Empty required fields (negative)** | In a fresh headed browser context, open `/accounts/login/`; leave `Email or Username` and `Password` empty; click **Sign In**. Verify both controls are required and visible and the route remains the login page. | Empty credentials must not authenticate or leave the login flow. | Both fields had `required`; browser stayed on `/accounts/login/`, both controls remained visible, and the dashboard was not reached. Initial GET returned HTTP 200; no login POST was observed for this empty attempt. PASS. |
| **TC-02 — Invalid credentials (negative)** | Enter `invalid@example.invalid` and `Wrong!Pass123`; submit. Also repeated through the live MCP browser after logging out. | Reject the credentials, stay on the login route, and show a generic failure message. | Login POST returned HTTP 200; “Invalid email/username or password. Please try again.” was displayed. No account-existence detail or stack trace was exposed. PASS. |
| **TC-03 — Maximum username length (boundary)** | Enter exactly 254 `a` characters (the declared username `maxlength`) and `Boundary!Pass123`; submit. | Accept the maximum permitted input length and safely reject non-matching credentials. | The 254-character value was retained; POST returned HTTP 200 and the generic authentication error appeared. PASS. |
| **TC-04 — Valid test-user login (positive)** | Load `TEST_USER_EMAIL` and `TEST_USER_PASSWORD` from the root `.env`; enter both and submit. No credentials are recorded here. | Authenticate and redirect to the dashboard. | POST `/accounts/login/` returned HTTP 302; redirected GET `/` returned HTTP 200 and the Financial Dashboard was visible. The live MCP browser also displayed the successful welcome alert. PASS. |
| **TC-05 — Authenticated/anonymous route and logout behavior** | In the live MCP session, navigate to `/accounts/login/` while already authenticated; log out; then revisit the login route anonymously. | Authenticated users should be redirected away from login; logout should end the session and expose the login form. | Authenticated GET `/accounts/login/` returned HTTP 302 to `/` (HTTP 200). GET `/accounts/logout/` returned HTTP 302 to `/login/` (HTTP 200), and anonymous GET `/accounts/login/` returned HTTP 200 with the login form. PASS. |
| **TC-06 — Console and network health** | Inspect live MCP console messages and captured requests during initial navigation, invalid submission, successful login, and dashboard rendering. | No uncaught console errors, failed assets, or unexpected 4xx/5xx responses. | Login and dashboard document responses were HTTP 200/302 as expected. Captured local and CDN stylesheets, scripts, and font requests returned HTTP 200. No console errors/warnings or failed requests were seen. Three informational autofocus messages (“Autofocus processing was blocked because a document already has a focused element”) were recorded; none were errors. PASS. |

### HTTP response evidence

| Request | Status |
| :--- | :--- |
| Authenticated `GET /accounts/login/` → `GET /` | 302 → 200 |
| `GET /accounts/logout/` → `GET /login/` | 302 → 200 |
| Anonymous `GET /accounts/login/` | 200 |
| Invalid-credential `POST /login/` (live MCP) | 200 |
| Invalid-credential `POST /accounts/login/` (headed spec) | 200 |
| Boundary `POST /accounts/login/` (headed spec) | 200 |
| Valid-credential `POST /accounts/login/` → `GET /` | 302 → 200 |
| Captured CSS, JS, and font assets | 200 |

## 2. Executed Test Coverage Matrix
- [x] **TC-01 (Negative - Empty Submission):** Required fields remain empty; submit; verified login page and both fields remain visible; HTTP GET 200, no POST observed.
- [x] **TC-02 (Negative - Invalid Input/Credentials):** `invalid@example.invalid` / `Wrong!Pass123`; generic authentication error; POST HTTP 200.
- [x] **TC-03 (Boundary - Maximum Username Length):** 254-character username / non-matching password; value retained and safely rejected; POST HTTP 200.
- [x] **TC-04 (Positive - Valid Flow):** `.env` test credentials; POST HTTP 302, dashboard GET HTTP 200 and dashboard heading visible.
- [x] **TC-05 (Session Routing):** Authenticated redirect, logout redirect, and anonymous login page statuses verified.
- [x] **TC-06 (Console & Network Health):** No console errors/warnings or failed network requests; captured assets returned HTTP 200.

## 3. Hardening & Security Recommendations
- Keep login failures generic, as currently observed, to avoid disclosing whether a username or email is registered.
- Preserve the accessible field labels, `autocomplete="username"` / `autocomplete="current-password"`, required controls, and username maximum length when modifying the form.
