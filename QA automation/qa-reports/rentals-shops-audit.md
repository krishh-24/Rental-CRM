# QA Audit Report: Rental Shops
- **Target URL:** http://localhost:8000/rentals/shops
- **Execution Date:** 2026-11-26
- **Generated Spec File:** `TypeScript/test/rentals-shops.spec.ts`
- **Overall Status:** PASS (5 passed, 0 failed)

The route was already authenticated in the headed live browser session (the page showed the signed-in user and shop navigation), so no interactive login was needed for discovery. The generated CLI spec independently logs in using `TEST_USER_EMAIL` and `TEST_USER_PASSWORD` from the root `.env`; credentials are not embedded in this report or spec.

## 1. Bugs & Anomalies Found
| ID | Severity | Category | Summary | Expected vs. Actual | Evidence (Console / Network) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| BUG-01 | Low | Accessibility | Shop status filter has no accessible name | Expected a programmatic label; actual accessibility snapshot exposes an unnamed `combobox` and the select has no `aria-label`. | Live DOM inspection: `aria-label` was null; snapshot showed `combobox` without a name. No console/network failure associated. |

No functional, console, or network defects were detected. Search and filter requests completed successfully, including special-character and long-query submissions.

### Executed test case details

| Case | Steps and inputs | Expected | Actual |
| :--- | :--- | :--- | :--- |
| TC-01 — Initial page / positive baseline | Navigate to `/rentals/shops` in the headed browser. | Render the shop management list and shop summaries. | `/rentals/shops` redirected to its slash-terminated URL; page title was `Shops - Rental CRM`, with 4 shops, 3 occupied, and 1 vacant. |
| TC-02 — Negative / empty submission | Leave search and status empty; click **Filter**. | Empty optional filters are accepted and all shops remain visible; no validation error. | `GET /rentals/shops/?q=&status=` returned 200 and all 4 rows remained. |
| TC-03 — Positive / vacant filter | Select `Vacant Only`; click **Filter**. | Only vacant shops appear. | `GET /rentals/shops/?q=&status=vacant` returned 200; one row appeared: Shop-03, Vacant. |
| TC-04 — Positive / occupied filter | Select `Occupied Only`; click **Filter**. | Only occupied shops appear. | `GET /rentals/shops/?q=&status=occupied` returned 200; 3 rows appeared, all marked Occupied. |
| TC-05 — Negative / combined filters with no match | Search `Shop-03` while status is `occupied`; click **Filter**. | Show an empty-state message without an application error. | Request returned 200 and showed “No shops found matching your criteria.” |
| TC-06 — Positive / matching search | Keep `Shop-03` and select `All Statuses`; click **Filter**. | Show the matching shop. | `GET /rentals/shops/?q=Shop-03&status=` returned 200; exactly Shop-03 appeared with Vacant status. |
| TC-07 — Negative / script-like input | Search `<script>alert(1)</script>`; click **Filter**. | Treat input as search text, render no match, and do not execute or inject markup. | Encoded query returned 200; empty-state appeared, the textbox retained the literal query, and no executable script appeared under `main`. No console errors were observed. |
| TC-08 — Boundary / long query | Enter and submit a 2,048-character `a` query. | Accept the text input without an unhandled server error. | The input accepted the full value (no `maxlength` attribute); request returned 200 and showed the expected no-results state. |
| TC-09 — Console and network health | Inspect console and network activity across discovery and submissions. | No uncaught exceptions, failed requests, or HTTP 4xx/5xx responses. | No console errors or warnings; no failed requests or 4xx/5xx responses. See status summary below. |

### HTTP status summary

- Initial `GET /rentals/shops`: **301** canonical redirect to `/rentals/shops/`; redirected `GET`: **200**.
- Every submitted empty, status, combined-filter, name-search, script-like, and 2,048-character query returned **200**.
- Loaded CSS, JavaScript, and font assets observed during live discovery returned **200**.
- No HTTP **4xx** or **5xx** responses were observed.

## 2. Executed Test Coverage Matrix
- [x] **TC-01 (Positive - Initial List):** Page rendered with expected shop counts and 4 records; canonical trailing-slash redirect was followed.
- [x] **TC-02 (Negative - Empty Submission):** Empty optional filters returned the complete list without validation errors.
- [x] **TC-03/04 (Positive - Status Filters):** Vacant returned 1 matching row; occupied returned 3 matching rows.
- [x] **TC-05/06 (Negative and Positive - Search):** Combined criteria with no match showed the empty state; Shop-03 alone returned the expected row.
- [x] **TC-07 (Negative - Special Characters):** Script-like input was treated as literal search text; no script execution or markup injection observed.
- [x] **TC-08 (Boundary - Long Input):** A 2,048-character query was accepted and processed with a 200 response.
- [x] **TC-09 (Console & Network Health):** No console warnings/errors, failed requests, or 4xx/5xx responses found.

## 3. Hardening & Security Recommendations
- Give the status combobox an explicit visible `<label>` or `aria-label` so assistive technologies can identify its purpose.
- The search input has no `maxlength` constraint. The tested 2,048-character value was handled safely, but consider an application-appropriate maximum if unbounded search strings are not intended.
