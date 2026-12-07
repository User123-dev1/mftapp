# GMP Asset Manager

Equipment, instrument and reference-standard asset management for GMP-regulated
pharmaceutical and biotech facilities. It reads barcodes from any scanner and
enforces the controls that 21 CFR Part 11, EU GMP Annex 11 and ALCOA+ expect.

Built with Python 3.10+, FastAPI and SQLite. It has no other runtime dependencies.

## Quick start

```bash
cd GMP_ASSET_MANAGER
pip install -r requirements.txt
python run_server.py            # http://127.0.0.1:8000
```

On first start an `admin` account is created. The temporary password is printed
to the console, or you can set it with `GMP_ADMIN_PASSWORD`. The password must
be changed at first login. Then:

1. **Company setup** (admin, first login): enter the company name, site, address and the
   **asset ID prefix**, e.g. `ACME`. No assets can be registered until this is done.
2. As **admin**, go to **Administration** and add users (qa, technician, operator, viewer).
   - Click **Load standard pharma departments** to add QA, QC, Manufacturing, Facilities & Engineering,
     Validation, Microbiology, Warehouse, HR, … (19 in total).
   - Click **Load standard sites** to add USA - Maryland, China - Shanghai, Europe - Ireland/Germany/Switzerland, … (19 in total).
   - Both lists can be extended with **Add department** / **Add location**.
   - Loading again never duplicates or overwrites entries.
   - The same **Load standard list** links appear in the add-asset form while a list is empty.
3. As **technician**, click **+ Add new asset**:
   - The system generates the next asset ID (`ACME-000001`, `ACME-000002`, ...).
   - Choose **Active** or **Inactive**.
   - Print the barcode label straight from the confirmation dialog.
   - Equipment that already carries a tag can keep it (optional field).
4. Click **Add PM / trigger** to plan maintenance (see below).
5. GMP-impacting assets: record the calibration (e-signed), then **QA** approves it, qualifies the
   asset and **activates** it (e-signature).
6. Operators scan the asset at the point of use and get **FIT FOR USE** or **DO NOT USE** with reasons.

**Forgot the admin password or locked out?** Stop the server and run this from the same folder:
`python -m gmp_assets.reset_password admin`. It sets a temporary password, which must be changed at
next sign-in. The reset is recorded in the audit trail.

## Approvals, assignments and My tasks

**Asset induction (QA release).**
- A new asset is **Inactive - new** until it has been through induction.
- Open the asset and click **Submit for QA approval**. Pick a named QA approver and add a comment (e.g. IQ/OQ references).
- The approver sees the request under **My tasks** (and gets an e-mail if e-mail is configured). They click **Review & decide**:
  - **Approve** (e-signature): the asset is marked qualified and becomes **Active**.
  - **Reject** (e-signature, comment required): the asset stays inactive and can be resubmitted.
- New GMP equipment can *only* be activated this way.
- The approver must be a different person from the requester.
- Requests can be reassigned to another approver, or withdrawn.
- QA cannot approve while blockers remain (missing calibration, open deviation, blocking work order). These are shown in the review screen.

**Work orders are assigned to people.**
- Choose **Assign to** when creating a work order, or set a **default assignee** on a PM schedule or event trigger. Automatically raised work orders arrive already assigned.
- Only the assignee can complete the work order. Planners can **Assign / Reassign**.
- The assignee is notified.

**QA sign-off of work.**
- Tick **Completed work must be approved by QA** on a work order or PM schedule.
- On completion the technician picks a QA approver. The work order shows *awaiting QA approval*, and still blocks use if it is a blocking task, until QA approves.
- If QA rejects it, the work order re-opens for rework.

**My tasks** (first tab, with a counter) shows:
- approvals waiting for you
- work orders assigned to you
- unassigned work orders (for planners)
- your own pending requests

**Approvers** are users with the QA role.
- Administration has an **Approvers (QA)** panel, with **Add approver**.
- Every user has an e-mail address for notifications.

### Adding people from Microsoft 365

When adding a user or approver you can fill in their name and e-mail automatically:

- **Import from CSV.** Works straight away.
  1. In the Microsoft 365 admin centre, go to **Users > Active users > Export users**.
  2. Click **Import from CSV** and pick the file. Any CSV with a name column and an e-mail column also works.
  3. Click a person to fill in the form.
- **Find in Microsoft 365.** Live directory search. This needs a one-time setup by your IT / Entra ID administrator:
  1. In the Microsoft Entra admin centre, go to **App registrations > New registration** (e.g. "GMP Asset Manager").
  2. Under **API permissions**, add **Microsoft Graph > Application permissions > User.Read.All**, then click **Grant admin consent**.
  3. Under **Certificates & secrets**, create a **client secret**.
  4. Start the server with these values set:
     ```powershell
     $env:GMP_M365_TENANT_ID = "<directory (tenant) id>"
     $env:GMP_M365_CLIENT_ID = "<application (client) id>"
     $env:GMP_M365_CLIENT_SECRET = "<client secret value>"
     python run_server.py
     ```

### E-mail notifications (Office 365)

Approvers and assignees are e-mailed when work lands on them, and requesters when a request is decided.

- Configure SMTP before starting the server:
  ```powershell
  $env:GMP_SMTP_HOST = "smtp.office365.com"
  $env:GMP_SMTP_PORT = "587"
  $env:GMP_SMTP_USER = "gmp-notifications@yourcompany.com"
  $env:GMP_SMTP_PASSWORD = "<mailbox password or app password>"
  $env:GMP_SMTP_FROM = "gmp-notifications@yourcompany.com"
  $env:GMP_BASE_URL = "http://your-server:8000"   # link used in the e-mails
  ```
- The sending mailbox needs **Authenticated SMTP** enabled in Exchange Online. If your tenant blocks SMTP AUTH, use your organisation's SMTP relay host instead.
- Every message is stored in an outbox (`GET /api/notifications`, admin only). Failed sends are retried hourly.
- Without e-mail, people still see their work under **My tasks**.

## Active / inactive

**Active** means in service and usable. **Inactive** means new, or taken out of service.

- Non-GMP equipment can be registered as Active, or activated later by a technician.
- GMP-impacting equipment (direct/indirect impact), and anything needing calibration, starts Inactive.
  It can only be activated by QA with an electronic signature, once it is qualified and calibrated with no open deviations.
- Deactivating needs a reason. **Quarantine** and **Retire** remain available for GMP holds and end of life.

## PM schedules, event triggers and work orders

Each asset can have any number of maintenance plans:

| Trigger | Behaviour |
|---|---|
| **Time-based**: every N days, weeks or months | A work order is raised automatically when the PM comes due, optionally *N* days early (lead time). This is checked hourly and whenever work orders are listed. Completing it moves the next due date forward from the completion date. Cancelling skips that occurrence. |
| **Event-based** | A work order is raised the moment the event happens: asset moved, activated, deactivated, quarantined, calibration failed, corrective repair recorded, or deviation closed. Example: *"Post-move leak test, complete within 2 days"*. |

- **Blocks use** (on by default): the asset shows **DO NOT USE** while an event work order is open, or a scheduled PM is overdue.
- You can also raise manual work orders.
- Completing a work order needs an e-signature and creates a maintenance record.
- The **Work orders** tab lists everything open, overdue and completed.
- Schedules can be paused and resumed, with a reason that goes into the audit trail.

API docs: `http://127.0.0.1:8000/docs`. Tests: `python -m pytest tests`.

## Barcode support

| Input method | How |
|---|---|
| USB / Bluetooth scanner (keyboard wedge) | Scan into the Scan screen. The field keeps focus and Enter submits. |
| Device camera (tablet, phone, laptop) | Press **Use camera**. It uses the native `BarcodeDetector`, with a ZXing fallback. The page must be on HTTPS or localhost. |
| Serial / RS-232 / USB-CDC scanner | `python -m gmp_assets.serial_bridge --port COM3 --user op1` (needs `pyserial`) |
| Integrations, MES, LIMS | `POST /api/scan {"data": "..."}` |

What the parser understands:

- **Symbologies**: Code 128, Code 39, EAN/UPC, GS1-128, GS1 DataMatrix, GS1 QR and GS1 DataBar. It uses the AIM symbology identifier when the scanner sends one (`]C1`, `]d2`, `]Q3`, ...).
- **GS1 Application Identifiers**: GTIN (01), batch/lot (10), expiry (17), serial (21), SSCC (00), GIAI (8004), GRAI (8003), GLN (414), NHRN/NDC (710-714), and others.
  - Check digits are validated.
  - Dates use the GS1 century rule. `DD=00` means the last day of the month.
- **FNC1/GS separators**: keyboard-wedge scanners often can't send ASCII 29. You can configure them to send `|`, `~`, `<GS>` or `{GS}` instead, and all of these are accepted. The UI also maps `Ctrl+]` to a separator.
- **Human-readable GS1** input is accepted, e.g. `(01)09501101530003(17)271231(10)LOT1`.

How a scan resolves:

1. Asset tag
2. Location code
3. GS1 GIAI, or GTIN + serial, to an asset
4. Otherwise it is shown as a GS1 item (e.g. a reagent), with an **EXPIRED** flag when the expiry date has passed.

A malformed scan, such as one with a bad check digit, is rejected. It is never matched to the wrong record.

**Labels** (v1.5) carry **only the asset number** - printed, and encoded in the code. Two code types:

- **QR code (default)** - readable by **phone cameras** as well as scanners. It holds a short link to the
  asset (`<GMP_BASE_URL>/A/ABZ-000001`): scanning it with a phone opens the asset's **live** record after
  sign-in, so the details are never stale on a label. Scanned inside the app it finds the asset directly.
- **Code 128 barcode** - for handheld scanners only (most phone cameras can't read it).

Labels are laid out in **printer dots** (every bar or QR square is a whole number of dots), so nothing is
rescaled by the browser or driver. Defaults: **QR, 2 x 1 in, 300 dpi** (e.g. Brady i3300; QR squares are
8 dots / ~0.7 mm). Also 2.25x1.25, 3x1, 3x2, 4x2 in at 203/300/600 dpi, chosen in the label dialog and
remembered per browser. Codes too small to scan reliably are refused with a message.

| Output | Endpoint |
|---|---|
| Exact-size PDF (best for printing) | `GET /api/assets/{tag}/label.pdf?style=qr&size=2x1&dpi=300`, `/api/locations/{code}/label.pdf` |
| Batch PDF, one page per label | `GET /api/assets/labels.pdf?tags=A,B,C` (max 500) |
| SVG with physical size | `GET /api/assets/{tag}/label.svg?size=...&dpi=...` |
| Label data for label software | `GET /api/assets/labels.csv` (same filters as the register: `status`, `location`, `q`, or `tags`) |

**Printing on a Brady i3300:** in the printer driver's preferences pick the 2 x 1 in label (or the stock you
load) and 300 dpi; open the PDF and print at **Actual size / 100%**, not "Fit". For Loftware, NiceLabel,
BarTender or Brady Workstation, design the label there and import the CSV as its data source
(columns: asset_tag, description, location_code, location_name, department, status, calibration_required,
calibration_due_on, pm_due_on, manufacturer, model, serial_number, gtin, company, site).

The encoder (`barcode.code128_values`) also supports GS1-128. Printed output is checked against an
independent decoder (zxing-cpp) in `tests/test_labels.py`.

**Move mode**: scan a location barcode, then scan assets. Each move is recorded in the audit trail.

## GMP / data-integrity controls

| Requirement | Implementation |
|---|---|
| Audit trail (11.10(e), Annex 11 §9) | Every change records who, what, when (server UTC), the old and new values, and the reason. Entries are **SHA-256 hash-chained**. DB triggers block UPDATE/DELETE. `GET /api/audit/verify` detects any tampering. CSV export is available. |
| Electronic signatures (11.50, 11.70, 11.200) | The signer re-enters their password. The signature manifest shows full name, date/time and meaning (performed / approved / rejected / released). Each signature is bound to a hash of the signed record content. |
| Access control (11.10(d), (g)) | Roles are admin, qa, technician, operator and viewer. Permissions are checked on the server. |
| Segregation of duties | Admins cannot approve GMP records. The person who performed a calibration cannot approve it. |
| Credential controls (11.300) | PBKDF2 password hashing, complexity rules, 90-day expiry, no re-use of the last 5 passwords, and a forced change on first login. Lockout after 5 failed attempts, counting both logins and signatures. 15-minute idle timeout. User IDs are never re-used. |
| Operational checks (11.10(f)) | Enforced lifecycle: commissioning → in service ↔ out of service / quarantine → retired. Release needs qualification, current calibration and PM, and no open deviations. |
| Calibration traceability | Reference standards must be registered, in service and within calibration on the date they are used. Otherwise an external certificate reference is required. |
| Out-of-tolerance handling | A failed as-found or as-left result automatically **quarantines** the asset and opens a numbered **deviation** that asks for a product-impact assessment. Closing it needs a QA signature. |
| Contemporaneous / original records | Timestamps come from the server. Activity dates cannot be in the future. Records are never deleted (assets are retired). Edits need a reason and use optimistic locking. |
| Maintenance | PM and corrective work are e-signed. "Requalification required" blocks use until QA requalifies the asset. |

## Configuration (environment variables)

Company details are set in the UI. Environment variables:
`GMP_DB_PATH`, `GMP_ADMIN_USERNAME`, `GMP_ADMIN_PASSWORD`, `GMP_SESSION_IDLE_MINUTES` (15),
`GMP_MAX_FAILED_LOGINS` (5), `GMP_PASSWORD_MAX_AGE_DAYS` (90), `GMP_PASSWORD_MIN_LENGTH` (10),
`GMP_PBKDF2_ITERATIONS` (310000), `GMP_SITE_NAME`, `GMP_LABEL_SIZE` (2x1), `GMP_LABEL_DPI` (300), `GMP_LABEL_STYLE` (qr or code128; default qr).

For production, run behind TLS, for example `run_server.py --ssl-keyfile ... --ssl-certfile ...` or behind a reverse proxy.

## Validation note

This software provides technical controls. It does not make a site compliant on
its own. Before GMP use it must be validated for its intended use under your
computerized-system validation process (e.g. GAMP 5: URS, risk assessment,
IQ/OQ/PQ, traceability matrix). It also needs:

- SOPs for user administration, backup/restore and periodic audit-trail review
- time synchronization on the server
- regular backups of the SQLite file (including the `-wal` file)
- a documented decision on whether you need LDAP/AD single sign-on, which is not included

The automated test suite (`tests/`) can serve as supporting OQ evidence.

## Layout

```
gmp_assets/
  barcode.py        GS1/AIM parsing, check digits, Code 128 / GS1-128 SVG generation
  services.py       business rules (lifecycle, calibration, deviations, e-signatures)
  audit.py          hash-chained audit trail and verification
  security.py       passwords, sessions, roles/permissions
  db.py             SQLite schema with append-only / no-delete triggers
  api.py            FastAPI REST API + serves the web UI
  serial_bridge.py  serial/COM scanner client
  static/index.html scan station and management UI
tests/              barcode and end-to-end GMP workflow tests
```
