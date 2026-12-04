# Phase 3 Video Presentation Script (about 12–15 minutes)

Split the scenes between group members. Keep the browser, the Azure Portal and VS Code open before you start recording.

## 0. Intro (1 min)
* Group name and members.
* "Phase 2 cleaned the CSV and computed charts on every request. In Phase 3 we made it compute once per file change, added data interaction with pagination, and secured it with login, OAuth and encryption."
* Show the architecture diagram from the README.

## 1. Data cleaning and result calculation happen once (4 min, rubric 20 marks)
1. VS Code: open `backend/function_app.py` and show the `process_dataset` **blob trigger** on `datasets/All_Diets.csv`.
2. Open `core/pipeline.py`: explain the SHA-256 version check, cleaning (`core/cleaning.py`: trim, lower-case diet types, coerce numbers, fill missing macros with diet mean, drop duplicates, derived calories and ratios), saving `cleaned/All_Diets_clean.csv`, then `core/analytics.py` computing bar, pie, scatter, heatmap and clusters and storing **one Cosmos DB document**.
3. Explain the read path in `core/api.py` (`_load_insights`): worker memory cache → Cosmos document. Nothing touches the raw CSV.
4. **Demo:**
   * Dashboard → *Caching & Data Processing*: one `processed` run for v1.
   * Click *Get Nutritional Insights* several times: the line under the buttons shows `cache HIT · source: memory · server 0.0x ms`. Processing count stays **1**.
   * Upload v2: `./infra/upload_dataset.sh <storage> <rg> data/All_Diets_v2.csv` (or upload in the Portal → Storage → `datasets`).
   * Azure Portal → Function App → `process_dataset` → Invocations/Logs: one execution, "Processed dataset …".
   * Refresh status: a second `processed` run with the new version and row counts; charts and recipe count change.
   * Upload v2 again: run shows `skipped – content unchanged`. Click the chart buttons again: still served from cache.
   * Cosmos DB Data Explorer → `cache` container: show `insights` and `dataset_state` documents.

## 2. Registration, login and OAuth (4 min, rubric 30 marks)
1. Open the site logged out: only the login/register card is visible. Show that `GET /api/insights` without a token returns **401** (browser dev tools or `curl`).
2. Register a new user. Explain `core/users.py` and `core/security.py`:
   * bcrypt hash with random salt (cost 12). The password is never stored.
   * Email and name encrypted with Fernet (AES-128-CBC + HMAC); the document id is an HMAC blind index of the email.
   * JWT signed with HS256, 8 h expiry.
3. Cosmos Data Explorer → `users`: show `password_hash` starting `$2b$12$` and `email_enc` / `name_enc` ciphertext. Point out Cosmos encryption at rest is always on (Portal → Cosmos → *Data Encryption*).
4. Logout (top right), then a wrong password shows a generic error and the right password logs in.
5. OAuth: click **GitHub** (and/or Google). Explain the flow: `/api/auth/github/login` builds a signed `state` containing a per-tab nonce → GitHub consent → `/callback` verifies state, exchanges the code server-side with the client secret, reads the profile, creates or links the user, issues our JWT and redirects with `#token` (fragment, not sent to servers). The SPA checks the nonce. Show the user name and "GitHub login" at the top right.

## 3. Data interaction and pagination (3 min, rubric 20 marks)
* Pick **Keto** in the diet filter → results and total update.
* Type a keyword (e.g. `salmon`, then `salmon bowl`): live search, every word must match.
* Combine cuisine filter and sort by protein (high → low).
* Pagination: next, previous, jump to page numbers, change page size to 25, show "Showing 11–20 of N · page 2 of M". Show the `page`, `page_size`, `total_pages` fields in the network tab.
* Click *Get Clusters*: k-means clusters of recipes by macros (precomputed).

## 4. Wrap-up (1 min)
* Recap rubric items and the security headers / HTTPS.
* Mention `infra/cleanup.sh` to delete resources after grading.
