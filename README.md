# AI Invoice to Google Sheets

Invoices arrive by email as PDFs, scans or photos. This project reads them with Claude, checks the numbers in code, and adds one clean row per invoice to Google Sheets. Anything that doesn't add up (a wrong total, a duplicate, a missing field) is flagged in the sheet and emailed to someone to check.

```mermaid
flowchart LR
    A[Gmail: new email<br/>with invoice] --> B[Invoice API<br/>Claude extracts + code validates]
    B --> C{Already in<br/>the sheet?}
    C --> D[(Google Sheets)]
    D --> E{Status OK?}
    E -- No --> F[Email alert]
```

## Screenshots

| Invoice log in Google Sheets | Alert email |
|---|---|
| ![Invoice log](docs/screenshots/sheet.png) | ![Alert email](docs/screenshots/alert-email.png) |

![n8n workflow](docs/screenshots/n8n-workflow.png)

**How the work is split**

- **Invoice API (Python, this repo)** does the AI part: Claude reads the document and returns structured data, and plain code validates it. It stores nothing and needs only a Claude API key.
- **n8n** does the plumbing with the client's own Google login (OAuth): watches Gmail, writes to Google Sheets, sends the alert. No service accounts, key files or SMTP passwords.

## What it does

- **Reads any invoice layout**: digital PDFs, scanned or photographed invoices (PNG/JPG/image-only PDFs), and other languages and number formats (`1.234,56`, `DD/MM/YYYY`). No templates or per-vendor rules.
- **Structured extraction**: Claude returns JSON that must match a typed schema (`src/invoice_ai/models.py`): vendor, tax ID, invoice number, dates, currency, line items, subtotal, tax and total.
- **Validation in plain code**, not by the model:
  | Check | Result |
  |---|---|
  | Line items add up to the subtotal (or total, for tax-inclusive receipts) | error |
  | Subtotal + tax = total | error |
  | Same vendor + invoice number, or same file, already in the sheet | error (duplicate) |
  | Missing vendor, number, date or total | error |
  | Invalid or future invoice date | error |
  | Quantity x unit price differs from the line amount | warning |
  | Invoice older than `MAX_INVOICE_AGE_DAYS`, due date before issue date | warning |
- **Google Sheets output**: one row per invoice with `Status` (`OK`, `NEEDS_REVIEW`, `FAILED`), the extracted fields, what to check, and a line-item summary, in a pre-formatted sheet colored by status.
- **HTML email alert** for every invoice that needs review or failed, with the invoice details and what to check.
- **Errors are reported, not swallowed**: API failures, unreadable files and refusals become a `FAILED` row plus an alert.
- **Cheap**: with Claude Haiku 5.5 a one-page invoice uses about 4,000 input and 300-550 output tokens, well under US$0.001 per invoice at published prices.

## 1. Try it locally (5 minutes, only a Claude API key)

```bash
git clone https://github.com/AgustinBlandino/ai-invoice-to-sheets.git
cd ai-invoice-to-sheets
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env                                   # add your ANTHROPIC_API_KEY

invoice-ai process samples/invoices
```

Output:

```
OK            acme-office-supplies-INV-10482.pdf            1,188.55 USD
OK            brightline-cloud-BL-2026-1187-scanned.pdf       528.00 USD
OK            distribuidora-del-sur-A-0003-00012877.pdf   323,900.06 ARS
NEEDS_REVIEW  northwind-logistics-NW-55310.pdf              1,024.20 USD  [error] Line items add up to 752.20 but the subtotal says 1,024.20 (difference 272.00).
NEEDS_REVIEW  resent-acme-office-supplies-INV-10482.pdf     1,188.55 USD  [error] Invoice INV-10482 from Acme Office Supplies Inc. was already recorded.

5 processed: 3 OK, 2 need review.
```

Local runs write `output/invoices.csv` and `output/line_items.csv` (delete `output/` to start over). `invoice-ai watch inbox/` processes files dropped into a folder.

The sample invoices in `samples/invoices/` are synthetic (fictional companies and numbers): a clean invoice, a scanned one, a Spanish-language one in ARS, one whose items don't add up, and the same invoice sent twice. `samples/generate_samples.py` recreates them.

## 2. Run the API

```bash
invoice-ai serve --port 8000        # docs at http://localhost:8000/docs
```

```bash
curl -X POST "http://localhost:8000/invoices?source=manual" \
  -H "X-API-Key: $API_TOKEN" \
  -F "file=@samples/invoices/northwind-logistics-NW-55310.pdf"
```

The response has the extracted `invoice`, the `status`, the list of `issues`, and a `row` object whose keys are the sheet's column names, ready to append. The API itself keeps no data.

To reach the API from n8n Cloud, it needs a public HTTPS address:

- **For a demo or test**: a free Cloudflare quick tunnel, no account needed. Run `cloudflared tunnel --url http://localhost:8000` and use the `https://....trycloudflare.com` address it prints. The address changes every time you start it.
- **To run permanently**: deploy to Railway (below).

Set `API_TOKEN` in `.env` before exposing the API.

## 3. Import the n8n workflow

`n8n/invoice-to-sheets.workflow.json` works on n8n Cloud and self-hosted n8n:

**New invoice email** (Gmail) → **Split attachments** → **Extract + validate** (this API) → **Read existing rows** + **Check duplicates** → **Add row to sheet** → **Needs review?** → **Email alert** (Gmail)

1. In n8n: *Workflows → Import from file*, pick the JSON.
2. **Create the formatted sheet (once)**: open **Create sheet**, sign in with Google (Sheets OAuth), then run the **Run once: create formatted sheet** trigger. It creates an "AI Invoice Log" spreadsheet with styled headers, frozen first row and column, filters, number formats, and colors by status (green OK, amber needs review, red failed). The last node shows its link. Use the same credential in **Format columns**.
3. **Read existing rows** and **Add row to sheet**: pick the same Google credential, choose "AI Invoice Log" and the "Invoices" tab.
4. **New invoice email** and **Email alert**: sign in with Google (Gmail OAuth). In **Email alert**, set who gets the alerts. The alert is an HTML email with the invoice details, what to check, and a button to the log.
5. **Extract + validate**: replace `https://YOUR-INVOICE-API` with your API address (tunnel or Railway). Create a **Header Auth** credential with name `X-API-Key` and your `API_TOKEN` as the value.
6. Send yourself an email with one of the sample PDFs attached, then click *Test workflow* or activate it.

The same API works from Make or Zapier with an HTTP module that posts the file as multipart form data, followed by their Google Sheets and Gmail modules.

## Deploy on Railway

The API runs as one small service. Railway builds it from the `Dockerfile` (`railway.json` sets the health check).

1. In Railway: **New Project → Deploy from GitHub repo**, pick this repository.
2. In **Variables**, add `ANTHROPIC_API_KEY`, `API_TOKEN` and `PORT=8000`.
3. Under **Settings → Networking**, click **Generate Domain** with port 8000. `https://<your-app>.up.railway.app/health` should return `{"status": "ok"}`.
4. Use that domain in the n8n workflow.

n8n can stay in n8n Cloud or run in the same Railway project from Railway's n8n template. To run both on your own machine instead: `docker compose up --build` starts the API on :8000 and n8n on :5678.

## Configuration

All settings are environment variables; see [`.env.example`](.env.example).

| Variable | Default | Notes |
|---|---|---|
| `ANTHROPIC_API_KEY` | | Required |
| `API_TOKEN` | | `X-API-Key` the API requires. Set it whenever the API is public |
| `CLAUDE_MODEL` | `claude-haiku-5-5` | Cheapest current model, accurate on the samples. Try `claude-sonnet-5-5` for hard scans or handwriting |
| `CLAUDE_EFFORT` | `medium` | `low` is cheaper for clean digital PDFs |
| `AMOUNT_TOLERANCE` | `0.05` | Rounding tolerance for amount checks |
| `MAX_INVOICE_AGE_DAYS` | `365` | Older invoices get a warning |

## Accuracy check

`scripts/check_accuracy.py` runs the real extractor on every sample and compares each field with the hand-checked answers in `samples/expected/`. Use it after changing the prompt, schema or model, and add a client's real invoices (with their expected JSON) to measure accuracy on their documents before going live.

## Tests

```bash
pytest
```

The tests cover the validation rules, the pipeline on the sample invoices, duplicate handling, failure handling and the HTTP API. They use a stand-in extractor that returns the expected JSON, so they run offline and cost nothing.

## Project structure

```
src/invoice_ai/
  extractor.py   Claude call: PDF/image -> InvoiceData (structured outputs)
  validator.py   business rules -> list of issues
  pipeline.py    extract -> validate (-> local CSV) for one document
  sinks.py       sheet row layout and the local CSV writer
  sources.py     file, folder and watched-folder inputs
  api.py         FastAPI app for n8n / Make / Zapier
  cli.py         `invoice-ai` command
n8n/             importable n8n workflow
samples/         synthetic invoices, expected results, generator
scripts/         accuracy check against the real API
tests/           pytest suite
railway.json     Railway build and health check settings
```

## Adapting it to a real business

- **Different fields** (PO number, cost center, payment terms): add them to `InvoiceData` and `INVOICE_HEADERS`. Claude fills new fields with no extra prompt work in most cases.
- **Different destination** (Airtable, a CRM, QuickBooks): swap the Google Sheets nodes in n8n for that app's nodes. The API's `row` output stays the same.
- **Approval rules** (amount limits, approved vendor list, PO matching): add checks in `validator.py`.
- **Volume**: each invoice is one API call. For large backlogs, the Message Batches API halves the cost.

## Security notes

- The only secrets are the Claude API key and `API_TOKEN`, both in `.env` (git-ignored). Google access stays inside n8n's OAuth credentials.
- Invoices are sent to the Claude API for processing. Check that this fits the client's data policies.
- Accounts and API keys should belong to the client, not the developer.
