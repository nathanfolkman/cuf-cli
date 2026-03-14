"""CUF Health portal CLI."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Load .env from all standard locations (earlier ones take priority via override=False)
for _env_path in [
    Path.cwd() / ".env",
    Path.home() / ".cuf" / ".env",
    Path.home() / ".config" / "cuf" / ".env",
    Path.home() / "git" / "cuf-mcp" / ".env",
]:
    if _env_path.exists():
        load_dotenv(_env_path, override=False)

from cuf_client import CufClient  # noqa: E402


def _get_client() -> CufClient:
    username = os.environ.get("CUF_USERNAME", "")
    password = os.environ.get("CUF_PASSWORD", "")
    if not username or not password:
        print("Error: CUF_USERNAME and CUF_PASSWORD must be set", file=sys.stderr)
        sys.exit(1)
    out_dir = Path.home() / ".cuf" / "downloads"
    out_dir.mkdir(parents=True, exist_ok=True)
    return CufClient(username, password, out_dir)


def _out(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


# ── Parse prescription (shared logic) ────────────────────────────────────────

def _build_prompt(text: str) -> str:
    return f"""You are a medical data extraction assistant. Extract the key fields from the following Portuguese prescription text and return ONLY valid JSON (no markdown, no explanation).

Use this exact schema:
{{
  "patient": "string",
  "date": "YYYY-MM-DD",
  "doctor": "string",
  "specialty": "string",
  "medications": [
    {{
      "name": "string",
      "dci": "string",
      "strength": "string",
      "form": "string",
      "quantity": "string",
      "posology": "string",
      "duration": "string"
    }}
  ],
  "prescription_number": "string",
  "notes": "string"
}}

Use null for missing fields. The text may be in Portuguese — handle it correctly.

PRESCRIPTION TEXT:
{text}"""


async def _parse_prescription_vision(file_path: str, model: str) -> dict:
    import fitz  # pymupdf
    import base64
    import re
    import ollama

    doc = fitz.open(file_path)
    images = []
    for page in doc:
        pix = page.get_pixmap(dpi=150)
        images.append(base64.b64encode(pix.tobytes("png")).decode())
    doc.close()

    if not images:
        return {"error": "Could not render PDF pages as images"}

    prompt = _build_prompt("[image-based prescription — extract from the image]")
    response = ollama.chat(
        model=model,
        messages=[{"role": "user", "content": prompt, "images": images}],
    )
    raw = response["message"]["content"]
    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if not match:
        return {"error": "No JSON in model response", "raw": raw}
    return json.loads(match.group())


async def _parse_prescription(file_path: str, model: str) -> dict:
    import pdfplumber
    import re
    import ollama

    text = ""
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            text += page.extract_text() or ""

    if len(text.strip()) < 50:
        return await _parse_prescription_vision(file_path, model)

    prompt = _build_prompt(text)
    response = ollama.chat(model=model, messages=[{"role": "user", "content": prompt}])
    raw = response["message"]["content"]
    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if not match:
        return {"error": "No JSON in model response", "raw": raw}
    return json.loads(match.group())


# ── Command handlers ──────────────────────────────────────────────────────────

async def cmd_appointments_list(args) -> None:
    async with _get_client() as c:
        _out(await c.list_appointments(date_from=args.date_from))


async def cmd_appointments_list_past(args) -> None:
    async with _get_client() as c:
        _out(await c.list_past_appointments())


async def cmd_documents_list(args) -> None:
    async with _get_client() as c:
        _out(await c.list_clinical_documents())


async def cmd_documents_get(args) -> None:
    out_path = Path(args.output) if args.output else None
    async with _get_client() as c:
        if out_path:
            # Override out_dir for this download
            c.out_dir = out_path.parent
        path = await c.get_clinical_document(args.id)
        if out_path:
            path.rename(out_path)
            path = out_path
        print(str(path))


async def cmd_invoices_list(args) -> None:
    async with _get_client() as c:
        _out(await c.list_invoices())


async def cmd_invoices_get(args) -> None:
    out_path = Path(args.output) if args.output else None
    async with _get_client() as c:
        if out_path:
            c.out_dir = out_path.parent
        path = await c.get_invoice(args.payment_number)
        if out_path:
            path.rename(out_path)
            path = out_path
        print(str(path))


async def cmd_exams_list(args) -> None:
    async with _get_client() as c:
        _out(await c.list_exam_results())


async def cmd_prescriptions_list(args) -> None:
    years = list(range(args.years)) if args.years else None
    if args.years:
        from datetime import date
        current = date.today().year
        years = list(range(current, current - args.years, -1))
    async with _get_client() as c:
        _out(await c.list_prescriptions(years=years))


async def cmd_prescriptions_get(args) -> None:
    out_path = Path(args.output) if args.output else None
    async with _get_client() as c:
        if out_path:
            c.out_dir = out_path.parent
        path = await c.get_prescription(args.download_url)
        if out_path:
            path.rename(out_path)
            path = out_path
        print(str(path))


async def cmd_prescriptions_parse(args) -> None:
    result = await _parse_prescription(args.file_path, args.model)
    _out(result)


async def cmd_notifications_list(args) -> None:
    async with _get_client() as c:
        _out(await c.get_notifications(include_read=args.include_read))


async def cmd_patient_info(args) -> None:
    async with _get_client() as c:
        _out(await c.get_patient_info())


# ── Argument parser ───────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cuf", description="CUF Health portal CLI")
    sub = parser.add_subparsers(dest="group", required=True)

    # appointments
    appt = sub.add_parser("appointments")
    appt_sub = appt.add_subparsers(dest="command", required=True)

    appt_list = appt_sub.add_parser("list")
    appt_list.add_argument("--date-from", dest="date_from", default=None)

    appt_sub.add_parser("list-past")

    # documents
    docs = sub.add_parser("documents")
    docs_sub = docs.add_subparsers(dest="command", required=True)

    docs_sub.add_parser("list")

    docs_get = docs_sub.add_parser("get")
    docs_get.add_argument("id")
    docs_get.add_argument("-o", "--output", default=None)

    # invoices
    inv = sub.add_parser("invoices")
    inv_sub = inv.add_subparsers(dest="command", required=True)

    inv_sub.add_parser("list")

    inv_get = inv_sub.add_parser("get")
    inv_get.add_argument("payment_number")
    inv_get.add_argument("-o", "--output", default=None)

    # exams
    exams = sub.add_parser("exams")
    exams_sub = exams.add_subparsers(dest="command", required=True)
    exams_sub.add_parser("list")

    # prescriptions
    presc = sub.add_parser("prescriptions")
    presc_sub = presc.add_subparsers(dest="command", required=True)

    presc_list = presc_sub.add_parser("list")
    presc_list.add_argument("--years", type=int, default=None)

    presc_get = presc_sub.add_parser("get")
    presc_get.add_argument("download_url")
    presc_get.add_argument("-o", "--output", default=None)

    presc_parse = presc_sub.add_parser("parse")
    presc_parse.add_argument("file_path")
    presc_parse.add_argument("--model", default="llama3.2")

    # notifications
    notif = sub.add_parser("notifications")
    notif_sub = notif.add_subparsers(dest="command", required=True)

    notif_list = notif_sub.add_parser("list")
    notif_list.add_argument("--include-read", action="store_true", default=True)

    # patient
    patient = sub.add_parser("patient")
    patient_sub = patient.add_subparsers(dest="command", required=True)
    patient_sub.add_parser("info")

    return parser


_DISPATCH = {
    ("appointments", "list"): cmd_appointments_list,
    ("appointments", "list-past"): cmd_appointments_list_past,
    ("documents", "list"): cmd_documents_list,
    ("documents", "get"): cmd_documents_get,
    ("invoices", "list"): cmd_invoices_list,
    ("invoices", "get"): cmd_invoices_get,
    ("exams", "list"): cmd_exams_list,
    ("prescriptions", "list"): cmd_prescriptions_list,
    ("prescriptions", "get"): cmd_prescriptions_get,
    ("prescriptions", "parse"): cmd_prescriptions_parse,
    ("notifications", "list"): cmd_notifications_list,
    ("patient", "info"): cmd_patient_info,
}


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    handler = _DISPATCH.get((args.group, args.command))
    if handler is None:
        parser.print_help()
        sys.exit(1)
    try:
        asyncio.run(handler(args))
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
