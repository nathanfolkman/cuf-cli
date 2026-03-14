---
name: cuf-cli
version: 1.0.0
description: "CUF Health: Appointments, documents, invoices, prescriptions."
metadata:
  openclaw:
    category: "health"
    requires:
      bins: ["cuf"]
---

# cuf CLI

Read-only CLI for the CUF health portal (saudecuf.pt). All commands output JSON to stdout.

**Credentials:** Set `CUF_USERNAME` and `CUF_PASSWORD` in `.env` or environment.

## Commands

### Appointments

```bash
cuf appointments list [--date-from YYYY-MM-DD]   # upcoming (defaults to today)
cuf appointments list-past                        # all past appointments
```

### Clinical Documents

```bash
cuf documents list                  # list all clinical documents
cuf documents get <id> [-o PATH]    # download PDF; prints saved path
```

### Invoices

```bash
cuf invoices list                              # list settled invoices
cuf invoices get <payment_number> [-o PATH]   # download invoice PDF
```

`payment_number` is the `paymentNumber` field from `invoices list`, e.g. `FT 2024/12345`.

### Exam Results

```bash
cuf exams list   # list active exam results
```

### Prescriptions

```bash
cuf prescriptions list [--years N]            # list (default: last 3 years)
cuf prescriptions get <download_url> [-o PATH]  # download prescription PDF
cuf prescriptions parse <file_path> [--model MODEL]  # extract structured data with Ollama
```

`download_url` is the `download_url` field from `prescriptions list`.
`--model` defaults to `llama3.2`; use a vision model (e.g. `llava`) for image-based PDFs.

### Notifications

```bash
cuf notifications list [--include-read]   # list notifications (unread by default)
```

### Patient

```bash
cuf patient info   # name, contacts, identity
```

## Cautions

- This is a **read-only** portal — no write operations exist.
- File downloads default to `~/.cuf/downloads/`.
- Prescriptions are fetched from `www.cuf.pt` (Drupal), which uses a separate session from the GraphQL API.
