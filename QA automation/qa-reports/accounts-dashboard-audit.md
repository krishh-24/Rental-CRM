# QA Audit Report: Accounts Dashboard
- **Target URL:** `http://localhost:8000/accounts/dashboard`
- **Execution Date:** 2026-11-25
- **Generated Spec File:** `TypeScript/test/accounts-dashboard.spec.ts`
- **Overall Status:** FAIL (5 automated tests passed, 0 failed; 3 confirmed bugs)

The headed Playwright suite is green, but the live audit found accessibility and date-filter usability/validation defects. The route requires authentication; the configured test account was read from `.env` and its credentials are intentionally omitted.

## 1. Bugs & Anomalies Found
| ID | Severity | Category | Summary | Expected vs. Actual | Evidence (Console / Network) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| BUG-01 | Medium | Accessibility | Custom date inputs have no accessible names | Expected “From Date” and “To Date” to be programmatically associated labels. Actual: both date inputs have zero associated labels and no accessible name in the live snapshot. | `input.labels.length === 0`; accessibility snapshot presents two unnamed textboxes. No console errors. |
| BUG-02 | Low | UI | Applied custom dates are cleared from the filter fields | Expected the submitted range to remain in the date controls so users can review or adjust it. Actual: after applying `2026-11-25` through `2026-11-25`, the URL and date-range caption retain the selection, but both date controls render empty. | `GET /accounts/dashboard/?period=custom&date_from=2026-11-25&date_to=2026-11-25` returned HTTP 200; resulting snapshot shows empty date textboxes and the caption `25 Nov 2026 – 25 Nov 2026`. |
| BUG-03 | Medium | Validation | Reversed custom ranges are submitted without a warning or correction | Expected a start date later than the end date to be rejected or normalized consistently before applying. Actual: the reversed range is submitted as-is; the caption sorts the dates chronologically while the query parameters remain reversed. | `GET /accounts/dashboard/?period=custom&date_from=2026-12-01&date_to=2026-11-30` returned HTTP 200; caption displayed `30 Nov 2026 – 01 Dec 2026`. No validation message or console error. |

### Executed test cases

| Case | Steps and inputs | Expected outcome | Actual outcome |
| :--- | :--- | :--- | :--- |
| **TC-01 — Authentication and protected route (positive)** | Open the requested route without a session; follow the login redirect; enter the configured `.env` test credentials; submit. | Anonymous access should reach login; valid credentials should return to the requested dashboard. | `GET /accounts/dashboard` returned **301** to the slash URL; `GET /accounts/dashboard/` returned **302** to `/login/?next=/accounts/dashboard/` (**200**); login `POST` returned **302** and dashboard `GET` returned **200**. Dashboard heading and content rendered. PASS. |
| **TC-02 — Dashboard content and quick actions (positive)** | Inspect the authenticated dashboard, summary cards, date-filter controls, charts, operational tables, shop list, and Quick Actions menu. Do not select any action that creates or changes records. | Key dashboard sections and navigation should render, and quick actions should be discoverable without triggering mutations. | Financial Dashboard, balance/income/expense summaries, transaction/rent/tenant sections, three shop rows, and Quick Actions links (Add Shop, Add Tenant, Create Lease, Collect Rent, Record Income, Record Expense) were visible. Document response **200**; no mutation was submitted. PASS. |
| **TC-03 — Empty custom date range (negative)** | Open **Custom**, clear both date fields, then click **Apply Filter**. | Required fields should prevent submission and keep the user on the current dashboard. | Both controls have `required`; browser validity reports each empty field as invalid (`Please fill out this field.`). No navigation/submission occurred; URL stayed on the dashboard. PASS. |
| **TC-04 — Reversed custom date range (boundary/negative)** | Set **From Date** to `2026-12-01` and **To Date** to `2026-11-30`; apply. | Reject or consistently normalize an end date earlier than the start date. | Request was accepted with HTTP **200** and URL retained the reversed dates. Caption showed `30 Nov 2026 – 01 Dec 2026`; no validation feedback appeared. **FAIL — BUG-03.** |
| **TC-05 — Single-day custom range (positive boundary)** | Set both custom date fields to `2026-11-25`; apply. The generated deterministic test repeats this using `2025-02-28`. | An inclusive one-day interval should apply and display that date. | Live request returned HTTP **200**, URL retained both selected dates, and the caption showed `25 Nov 2026 – 25 Nov 2026`. The generated test’s `2025-02-28` interval also returned **200**. The resulting controls were blank after navigation. PASS with usability issue **BUG-02**. |
| **TC-06 — Preset date filters (positive)** | Select **Today**, **This Month**, and **This Year** in the headed Playwright suite. | Each preset should load the dashboard with its matching `period` query parameter. | Each navigation returned HTTP **200**, preserved the expected period (`today`, `this_month`, `this_year`), and rendered the dashboard. PASS. |
| **TC-07 — Malformed date query (negative input)** | Navigate to `?period=custom&date_from=not-a-date&date_to=9999-99-99`. | Malformed date parameters should not crash the page or expose a server error. | Dashboard returned HTTP **200** and rendered its normal sections; no server error or console error was observed. PASS. |
| **TC-08 — Accessible date-filter names (accessibility)** | Open **Custom** and inspect the two date inputs through the accessibility snapshot and DOM label metadata. | Each date control should expose a meaningful accessible name matching its visible purpose. | Both appeared as unnamed textboxes; each had zero associated `<label>` elements. **FAIL — BUG-01.** |
| **TC-09 — Console and network health** | Inspect live browser console and requests across initial redirect, login, dashboard load, preset/custom filters, malformed query, and assets. | No uncaught exceptions, failed requests/assets, or unexpected 4xx/5xx responses. | **0** console errors, **0** warnings, and no failed requests observed. Initial route returned **301 → 302 → 200**; login `POST` returned **302**; dashboard and filter requests returned **200**. Captured local CSS/JS and CDN CSS/JS/font assets returned **200**. PASS. |

### HTTP response evidence

| Request | Status |
| :--- | :--- |
| Anonymous `GET /accounts/dashboard` → `/accounts/dashboard/` | 301 |
| Anonymous `GET /accounts/dashboard/` → login URL | 302 |
| `GET /login/?next=/accounts/dashboard/` | 200 |
| Valid login `POST /login/?next=/accounts/dashboard/` | 302 |
| Authenticated dashboard `GET /accounts/dashboard/` | 200 |
| Preset filter `GET` requests (`today`, `this_month`, `this_year`) | 200 each |
| Empty required-date submission | Blocked by browser validation; no request |
| Reversed custom range `GET` | 200 |
| Single-day custom range `GET` | 200 |
| Malformed-date dashboard `GET` | 200 |
| Captured local static files and CDN CSS/JS/font assets | 200 |

## 2. Executed Test Coverage Matrix
- [x] **TC-01 (Positive - Authentication):** Redirected to login while anonymous; `.env` test account authenticated and returned to the dashboard (301/302/200).
- [x] **TC-02 (Positive - Dashboard content):** Summary cards, dashboard sections, shop occupancy rows, and Quick Actions menu rendered; no destructive or record-creating action was triggered.
- [x] **TC-03 (Negative - Empty custom dates):** Required fields prevented form submission; URL remained unchanged.
- [x] **TC-04 (Boundary - Reversed dates):** Reversed dates were accepted and the query remained inverted while the caption sorted them (**BUG-03**).
- [x] **TC-05 (Positive boundary - Single-day custom date):** Same-day range applied with HTTP 200; selected range was not retained in form values (**BUG-02**).
- [x] **TC-06 (Positive - Presets):** Today, This Month, and This Year loaded with matching query parameters and HTTP 200.
- [x] **TC-07 (Negative - Malformed query):** Invalid date strings did not cause an error response; dashboard rendered with HTTP 200.
- [x] **TC-08 (Accessibility):** Custom date controls lacked accessible names (**BUG-01**).
- [x] **TC-09 (Console & Network Health):** No console errors/warnings, failed requests, or unexpected 4xx/5xx responses observed.
- [x] **Generated Playwright suite:** `npm --prefix TypeScript exec playwright test test/accounts-dashboard.spec.ts --headed` — **5 passed, 0 failed**.

## 3. Hardening & Security Recommendations
- Associate each custom date input with a visible `<label>` (or an equivalent `aria-label`/`aria-labelledby`) and verify its accessible name in the page snapshot.
- Preserve submitted date values in the custom filter after navigation.
- Validate `date_from <= date_to` server-side and client-side; either show an actionable validation message or normalize both the submitted values and displayed interval consistently.
- Keep credentials in `.env`; no credentials or authentication state were written to the spec or report.
