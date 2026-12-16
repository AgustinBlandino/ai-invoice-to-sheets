# AI Invoice to Google Sheets

Invoices arrive as PDFs, scans or email attachments. This project reads them with Claude, checks the numbers in code, and writes one clean row per invoice to Google Sheets. Anything that doesn't add up (a wrong total, a duplicate, a missing field) is flagged in the sheet and emailed to someone to check.

```mermaid
flowchart LR
    A[Email inbox / folder / n8n / API] --> B[Claude extracts<br/>vendor, dates, line items, totals]
    B --> C{Validation in code}
    C -- OK --> D[(Google Sheets<br/>Invoices + Line Items)]
    C -- Needs review --> D
    C -- Needs review --> E[Email alert]
```

## What it does

- **Reads any invoice layout**: digital PDFs, scanned or photographed invoices (PNG/JPG/image-only PDFs), and invoices in other languages and number formats (for example `1.234,56` and `DD/MM/YYYY`). No templates or per-vendor rules.
- **Structured extraction**: Claude returns JSON that must match a typed schema (`src/invoice_ai/models.py`): vendor, tax ID, invoice number, dates, currency, line items, subtotal, tax and total.
- **Validation in plain code**, not by the model:
  | Check | Result |
  |---|---|
  | Line items add up to the subtotal (or total, for tax-inclusive receipts) | error |
  | Subtotal + tax = total | error |
  | Same vendor + invoice number already in the sheet | error (duplicate) |
  | Same file processed twice | error, and Claude is not called again |
  | Missing vendor, number, date or total | error |
  | Invalid or future invoice date | error |
  | Quantity x unit price differs from the line amount | warning |
  | Invoice older than `MAX_INVOICE_AGE_DAYS`, due date before issue date | warning |
- **Google Sheets output**: an `Invoices` tab (one row per invoice, with `Status` and `Issues` columns) and a `Line Items` tab. Tabs and headers are created on first run.
- **Alerts**: an email (SMTP, e.g. Gmail) for every invoice that needs review or fails. A Slack webhook is also supported.
- **Four ways in**: CLI on a file or folder, a watched folder, an IMAP mailbox (Gmail, Outlook...), or an HTTP API that n8n, Make or Zapier can call. An n8n workflow is included.
- **Errors are reported, not swallowed**: API failures, unreadable files and refusals become a `FAILED` row plus an alert, and the batch keeps going.

## Quick start (local, no Google account needed)

```bash
git clone https://github.com/AgustinBlandino/ai-invoice-to-sheets.git
cd ai-invoice-to-sheets
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env          # add your ANTHROPIC_API_KEY

invoice-ai --sink csv process samples/invoices
```

Output (abridged; your run may also show warnings if Claude adds a note):

```
OK            acme-office-supplies-INV-10482.pdf            1,188.55 USD
OK            brightline-cloud-BL-2026-1187-scanned.pdf       528.00 USD
OK            distribuidora-del-sur-A-0003-00012877.pdf   323,900.06 ARS
NEEDS_REVIEW  northwind-logistics-NW-55310.pdf              1,024.20 USD  [error] Line items add up to 752.20 but the subtotal says 1,024.20 (difference 272.00).
NEEDS_REVIEW  resent-acme-office-supplies-INV-10482.pdf     1,188.55 USD  [error] Invoice INV-10482 from Acme Office Supplies Inc. was already recorded.

5 processed: 3 OK, 2 need review.
```

Results go to `output/invoices.csv` and `output/line_items.csv`. Delete the `output/` folder to start over.

The sample invoices in `samples/invoices/` are synthetic (fictional companies and numbers) and cover the main cases: a clean invoice, a scanned one, a Spanish-language one in ARS, one whose items don't add up, and the same invoice sent twice. `samples/generate_samples.py` recreates them.

## Google Sheets setup

1. In Google Cloud Console, create a project, enable the **Google Sheets API**, and create a **service account**. Download its JSON key as `service-account.json` in the project folder (it is git-ignored).
2. Create a Google Sheet and **share it with the service account's email** (Editor).
3. In `.env`, set `SINK=sheets`, `GOOGLE_SHEET_ID` (the long ID in the sheet URL) and `GOOGLE_SERVICE_ACCOUNT_FILE`.
4. Run `invoice-ai process samples/invoices`.

Tip: add conditional formatting on the `Status` column (`NEEDS_REVIEW` in amber, `FAILED` in red) so the review queue stands out.

## Inputs

```bash
invoice-ai process path/to/invoice.pdf     # one file
invoice-ai process path/to/folder          # every PDF/image in a folder
invoice-ai watch inbox/                    # poll a folder; files move to inbox/processed or inbox/review
invoice-ai imap                            # unread emails with invoice attachments (IMAP_* in .env)
invoice-ai serve --port 8000               # HTTP API, docs at http://localhost:8000/docs
```

For Gmail over IMAP, turn on 2-step verification and use an [App Password](https://myaccount.google.com/apppasswords).

### HTTP API

```bash
curl -X POST "http://localhost:8000/invoices?source=manual" \
  -H "X-API-Key: $API_TOKEN" \
  -F "file=@samples/invoices/northwind-logistics-NW-55310.pdf"
```

Returns the extracted invoice, the status and the list of issues as JSON. Query options: `write=false` to skip the sheet, `notify=false` to skip alerts.

## n8n workflow

`n8n/invoice-to-sheets.workflow.json` is a ready-to-import workflow:

**Gmail trigger** (unread emails with attachments) → **split attachments** → **HTTP request to this API** (extract, validate, write to Sheets) → **IF status is not OK** → **email alert**.

It works on n8n Cloud and on self-hosted n8n. After importing (*Workflows → Import from file*):

1. **New invoice email**: connect your Gmail account.
2. **Extract + validate (Claude)**: replace the URL with your API address (`https://<your-app>.up.railway.app/invoices`, or `http://invoice-api:8000/invoices` with the local `docker compose`). Create a **Header Auth** credential with name `X-API-Key` and your `API_TOKEN` as the value.
3. **Email alert**: connect Gmail and set the recipient.
4. Activate the workflow.

The same API works from Make or Zapier with an HTTP module that posts the file as multipart form data.

## Deploy on Railway

The API runs as one small service. Railway builds it from the `Dockerfile` (`railway.json` sets the health check).

1. In Railway: **New Project → Deploy from GitHub repo** and pick this repository.
2. In the service's **Variables**, add the values from `.env.example`: `ANTHROPIC_API_KEY`, `API_TOKEN`, `SINK=sheets`, `GOOGLE_SHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON` (the whole key file pasted as one line) and the `SMTP_*` / `ALERT_EMAIL_*` values. Railway sets `PORT` itself.
3. Under **Settings → Networking**, click **Generate Domain**. Check `https://<your-app>.up.railway.app/health` returns `{"status": "ok"}`.
4. Use that domain in the n8n workflow.

n8n can live in n8n Cloud, or in the same Railway project from Railway's n8n template. If both are on Railway, n8n can call the API over the private network at `http://<service-name>.railway.internal:<PORT>/invoices`.

To run everything on your own machine instead: `docker compose up --build` starts the API on :8000 and n8n on :5678.

## Configuration

All settings are environment variables; see [`.env.example`](.env.example). The main ones:

| Variable | Default | Notes |
|---|---|---|
| `ANTHROPIC_API_KEY` | | Or sign in with `ant auth login` |
| `CLAUDE_MODEL` | `claude-haiku-5-5` | Cheapest current model and accurate on the samples. Try `claude-sonnet-5-5` for hard scans or handwriting |
| `CLAUDE_EFFORT` | `medium` | `low` is cheaper for clean digital PDFs |
| `SINK` | `sheets` | `csv` for local runs |
| `AMOUNT_TOLERANCE` | `0.05` | Rounding tolerance for amount checks |
| `SMTP_*`, `ALERT_EMAIL_*` | | Email alerts (Gmail: `smtp.gmail.com` and an App Password) |
| `SLACK_WEBHOOK_URL` | | Optional Slack alerts |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | | Service account key as one line, for hosts without files (Railway) |
| `API_TOKEN` | | Required `X-API-Key` for the HTTP API. Always set it if the API is reachable from outside your machine |

## Accuracy check

`scripts/check_accuracy.py` runs the real extractor on every sample and compares each field with the hand-checked answers in `samples/expected/`. Use it after changing the prompt, the schema or the model. Add a client's real invoices (and their expected JSON) to measure accuracy on their documents before going live.

## Tests

```bash
pytest
```

The tests cover the validation rules, the full pipeline on the sample invoices, duplicate handling, failure handling and the HTTP API. They use a stand-in extractor that returns the expected JSON, so they run offline and cost nothing.

## Project structure

```
src/invoice_ai/
  extractor.py   Claude call: PDF/image -> InvoiceData (structured outputs)
  validator.py   business rules -> list of issues
  pipeline.py    extract -> validate -> write -> alert, for one document
  sinks.py       Google Sheets and CSV writers, duplicate lookups
  alerts.py      email (SMTP) and Slack webhook alerts
  sources.py     files, watched folder, IMAP mailbox
  api.py         FastAPI app for n8n / Make / Zapier
  cli.py         `invoice-ai` command
n8n/             importable n8n workflow
railway.json     Railway build and health check settings
samples/         synthetic invoices, expected results, generator
tests/           pytest suite
```

## Adapting it to a real business

- **Different fields** (PO number, cost center, payment terms): add them to `InvoiceData` and to `INVOICE_HEADERS`. Claude fills new fields with no extra prompt work in most cases.
- **Different destination** (Airtable, a CRM, QuickBooks, a database): write a new class with the same two methods as `CsvSink` (`known` and `write`).
- **Approval rules** (amount limits, approved vendor list, PO matching): add checks in `validator.py`.
- **Volume**: each invoice is one API call. For large backlogs, the Message Batches API halves the cost.

## Security notes

- Credentials live in `.env` and `service-account.json`, both git-ignored. Never commit them.
- Invoices are sent to the Claude API for processing. Check that this fits the client's data policies.
- Accounts, API keys and the Google service account should belong to the client, not the developer.
