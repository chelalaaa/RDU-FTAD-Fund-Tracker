# RDU & FTAD Fund and Document Tracker v5 (multi-user)
Python + Streamlit + Supabase PostgreSQL / Auth. **Source package only; no application is deployed and no office records are included or transferred.**

## What changed from v4
- Browser interface, shared PostgreSQL database, separate staff logins and scoped access.
- Financial overview for both units or one unit/year, with allocation, obligation, disbursement, unobligated balance, unpaid obligations and utilization. Financial totals include archived transactions.
- Active document location, office arrival date, calendar-day aging and pending count by office. Manila calendar dates; same-office updates do not restart aging. Completed/cancelled/archived documents are excluded from active location monitoring. 4–7 and 8+ days are illustrative follow-up thresholds only.
- Expense particulars and expense types cover procurement, TEV, overtime, personnel, fund downloads, registration, reimbursements and other expenses.
- Fund/expense add/edit/delete; archive/restore, document routing, history, checklist, shared attachments, and CSV exports.
- Dashboard polls the database every 10 seconds while the active dashboard session is open. Editing forms are intentionally not auto-refreshed; their original revision is retained. A stale save is rejected; close/reopen the record and reconcile changes.
- All operations are protected by PostgreSQL role checks, a transactional write lock, and revision validation. An independent audit table records application writes, including deletions, with before/after data and authenticated actor. It is not immutable against project/database administrators.
- Preflight/migration utility for v4 SQLite. Existing IDs, amounts, history, archive flags, checklists and qualifying attachments are preserved. Legacy expense type starts as Procurement and legacy actor names are unknown.

## 1. Approval and test environment
Obtain office ICT/security and data-governance approval before putting government financial or procurement data on external hosting. Use **synthetic records only** while setting up and testing. Use an organization-controlled account, private repository, approved storage and a credential owner. The app is an internal monitoring tool, not an official accounting system. Validate reports against authorized records.

For official use, review security, privacy, retention, backups, access lifecycle, and acceptable hosting arrangements. Free tiers are not a production SLA; they have usage/storage limits and may pause or sleep. The supplied design targets a small office team, not a large-volume archival platform.

## 2. Create an empty Supabase test project
1. Go to https://supabase.com/dashboard and create a new project under an authorized account. A Free plan can be used for the synthetic pilot.
2. In SQL Editor, open the supplied **schema.sql** and execute the entire script once. It creates a private tracker schema, tables, default-deny RLS, and five explicitly granted authenticated RPCs. Do not run it on an existing production project without review. The script is for a new empty tracker schema.
3. In Authentication settings, turn off public sign-ups and anonymous sign-ins; keep email/password authentication enabled. Create or invite each test user in Authentication > Users. Ensure users can sign in and have verified email where required. No open registration is implemented in the app.
4. Copy each user's Auth UUID. Open **setup_accounts.sql**, replace the example UUIDs and names, uncomment the appropriate rows, and execute them in SQL Editor. Use one private account per person. Add only approved users to tracker.profiles.

| Role | Read | Write |
| --- | --- | --- |
| admin | RDU + FTAD | RDU + FTAD |
| rdu | RDU | RDU |
| ftad | FTAD | FTAD |
| chief | RDU + FTAD | None |

Accounts and password changes are administered in Supabase Auth, not directly in Streamlit. Revoke access promptly by setting active=false in tracker.profiles, and manage/revoke the Auth account/session as appropriate. Admins in the app manage both units' records but cannot administer user roles; the project administrator manages roles in SQL Editor. Do not share login credentials. Consider additional MFA and external access controls before production; MFA enforcement is not built into this prototype.

5. Copy the project's HTTPS URL and **publishable key** from the Supabase Connect/API Keys area. A legacy anon key also works. Do NOT use a secret/service_role key or PostgreSQL password in the Streamlit app. The app sends each signed-in user's JWT to the database API, whose RPCs enforce authorization; raw tracker tables are not available to browser users.

## 3. Install/run using Windows CMD
Extract the entire ZIP. Open the extracted RDU_FTAD_Fund_Tracker_v5 folder, click File Explorer's address bar, type cmd and press Enter. Install Python 3.11 or 3.12 first if needed.

    py --version
    py -3 -m venv .venv
    .venv\Scripts\activate
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    copy .streamlit\secrets.toml.example .streamlit\secrets.toml
    notepad .streamlit\secrets.toml

In Notepad, replace the two placeholders with your approved test project URL and public API key. Save. Do not paste credentials in chat, commit the actual secrets file to Git, or include it in ZIPs with records.

    python -m streamlit run app.py

Alternatively, after installation, run START_WINDOWS.bat. Open the Local URL shown by CMD, normally http://localhost:8501. Sign in with an authorized test user. The app gets data from the centralized database; the laptop does not need a local SQLite DB. Do not expose the local development server to the public internet.

## 4. Simultaneous access via Streamlit Community Cloud (optional approved pilot)
Do not perform this step unless deployment is authorized. Use a new **private** GitHub repository and synthetic data.
1. Upload source files only from this package, including schema and requirements; do not upload .streamlit/secrets.toml, .venv, data, SQLite files, credentials or attachments. .gitignore is included. The SQL script is not executed by Streamlit.
2. Visit https://share.streamlit.io, sign in and connect GitHub. Create an app from your private repository, select the branch and set entrypoint to app.py.
3. In Advanced settings choose Python 3.12 and paste the two values from your local secrets.toml into Secrets. Save. Deploy only after approval.
4. Verify App settings > Sharing limits access to specified viewers. Invite authorized colleagues. The hosting access gate is additional to the app's Supabase sign-in. If you cannot maintain private sharing, do not use that deployment for office data.
5. Share the resulting app link only with approved users. Each laptop opens the link in a browser and signs in individually; Python does not need installing on client laptops. Dashboard updates about every ten seconds while connected and actively open. Registers refresh on interaction/reload; they are not live editing grids.

Community Cloud currently limits private apps per account and free resources; consult current plan terms. Supabase Free projects may be paused for inactivity. Monitor database size, egress and quotas, especially when attaching documents. Free service availability is not guaranteed. For production, use an approved government/organization-controlled hosting and backup arrangement.

## 5. Migrating existing v4 data (not required for empty pilot)
Keep the original v4 app and data unchanged. Close v4 and use its Back up data feature or copy its entire data folder including attachments. The migration program starts with a read-only local preflight. It checks source integrity, linked IDs, dates, monetary ranges, balances and attachment availability. It does not connect to a remote database unless --apply is given and you explicitly confirm.

    python migrate_v4.py "C:\path\to\backup\fund_tracker.sqlite3"

Review the counts and financial totals printed locally. The 2 MiB limit is per attachment; if any attachment is too large or missing, the script stops. If explicitly acceptable, --skip-attachments excludes ALL attachments; keep originals safely in the old backup. The application stores files as private database binary data, not public links.

ONLY after approval, test against an **empty** approved destination database and reconcile the dry run:
    python -m pip install -r requirements-migration.txt
    python migrate_v4.py "C:\path\to\backup\fund_tracker.sqlite3" --apply

The script requests confirmation ('IMPORT APPROVED') and a hidden PostgreSQL connection URI. In Supabase Connect, choose the session pooler connection (IPv4-friendly) and obtain the server root certificate from the database settings. Use sslmode=verify-full and configure sslrootcert with the trusted CA path; percent-encode special characters in URI parameters. Do not reuse the connection URI as a web-app secret. The migration requires an authorized database owner/administrator credential, not an anon key. It writes all rows in a single database transaction, verifies row counts and monetary totals, sets ID sequences, and records unit-level import audit entries. It refuses a nonempty destination, so do not first create synthetic data in the intended import database. SQLite is not modified. If uncertain whether the remote commit succeeded, inspect the database before retrying.
Example URI shape ONLY: postgresql://postgres.PROJECT:ENCODED_PASSWORD@POOLER_HOST:5432/postgres?sslmode=verify-full&sslrootcert=C%3A%2Fpath%2Fca.crt
Review imported totals, archived records, file access, document aging and expense types in both unit views. The originally registered/routed date is used for office arrival when known; no physical receipt dates are invented. Old 'Procurement' categories may need correction.

## 6. Operations
Register distinct allocations, not both a parent and its duplicate suballocations. Register each expense against its fund. Enter **cumulative** obligation and disbursement totals, not the latest payment increment. Estimated cost does not reduce available funds.
- Unobligated = allocation - obligation
- Unpaid = obligation - disbursement
- Obligation utilization = obligation / allocation
- Disbursement rate = disbursement / obligation
Zero denominators display a dash. Disbursement cannot exceed obligation; combined obligations cannot exceed fund allocation. Signed adjustments are made by updating verified cumulative values, not by negative amounts.
Route documents when they move to a different office. Date held starts when the move is recorded in Manila time; typing an office and saving an edit also registers a move. If you need actual historical receipt dates, preserve the evidence and have an authorized administrator reconcile the initial records.
Use Archive for valid historical records: the financial totals remain. Delete only errors or duplicates and after backup. Fund deletion is blocked if linked records exist. Permanent transaction deletion removes dependent history/checklist/files and alters fund totals, but its before-state stays in the audit trail. Audit display shows latest 500 permitted events; SQL owner can retrieve older entries. The FY filter applies to funds/transactions, not audit; audit is unit-scoped. Attachments are limited to 2 MiB each; validate official checklist requirements separately.

## 7. Backup and operational safeguards
The local ZIP does not back up online data. Have the project administrator schedule approved, encrypted database backups (including tracker schema, attachment bytes, audit history and required authentication/user-role mapping), store backups securely, and test restoration. Free-tier platform backup retention is limited; do not depend on it. Use a secure database client such as pg_dump and the Supabase backup documentation. Never commit database dumps or attachment files to GitHub. The app uses TLS and scoped RPCs, but does not implement MFA enforcement, file malware scanning or an independently tamper-proof audit system. Review those needs with ICT before production.

## 8. Test before using real data
Offline tests: python -m unittest -v
Use only synthetic examples in a disposable approved project for the following acceptance checks:
- Create admin, RDU, FTAD and Chief accounts. An unassigned account must be denied.
- Add 1,000.00 RDU and 2,000.00 FTAD allocations. Verify RDU and FTAD cannot read each other's data or manipulate another unit using crafted RPC requests. Verify Chief is read-only and admin sees both.
- On two laptops, open the same transaction in edit mode. Save one. Attempt save on the other: it must reject the stale revision.
- Try two simultaneous obligations against the same 1,000.00 fund: amounts of 700.00 each cannot both succeed.
- Route a test transaction Budget → Accounting, confirm location/age updates on second dashboard within the polling interval plus network delay. Same-office edit must not reset aging.
- Check files are visible only to allowed roles; verify file size limit and delete confirmation. Archive preserves totals; deleting a test transaction removes amounts and preserves audit record. A fund with linked transactions cannot be deleted.
- Verify denied actions using the logged-in user access token against RPC endpoints (not service-role credentials). Test sign-out and revocation; check audit actor/old/new snapshots.
- Confirm backups and access restrictions before real-data migration.

Validation in the generation environment: Python source compilation, offline unit tests, and synthetic SQLite preflight were performed. The actual Supabase SQL, live authentication, concurrent writes and Streamlit deployment require testing in an approved project; no actual account, cloud service or production endpoint was contacted or provisioned.

## Official references
- Supabase Auth settings https://supabase.com/docs/guides/auth/general-configuration
- API keys https://supabase.com/docs/guides/getting-started/api-keys
- PostgreSQL connection https://supabase.com/docs/guides/database/connecting-to-postgres
- Verified TLS connection https://supabase.com/docs/guides/database/psql
- Supabase project pausing https://supabase.com/docs/guides/platform/free-project-pausing
- Streamlit deployment https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
- Secrets https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management
- Private app sharing https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app
- Automatic fragment refresh https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment
