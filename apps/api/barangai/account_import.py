"""Adding many staff and administrator accounts at once from a spreadsheet, for administrators only.

The administrator downloads a template, fills in one row per person (email, role, barangay) and uploads it. The
first upload is a preview: every row comes back checked, and nothing is saved. Applying saves every row in one
transaction, and only when no row has a problem, so a sheet is never half imported. Passwords are never taken from
the sheet, since spreadsheets get emailed and shared: the server generates one per account and returns it once, for
the administrator to hand over in person. Residents sign up themselves, so the sheet cannot add them."""

import io
import logging
import re
import secrets
import zipfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy import select
from sqlalchemy.orm import Session

from .admin import administrator
from .auth import get_current_user, hash_password, rate_limit, require_csrf
from .db import get_db
from .models import Barangay, User

router = APIRouter(prefix="/admin/accounts/import")
log = logging.getLogger(__name__)

MAX_ROWS = 100  # Each password hash takes a moment on the free host, so a full sheet still finishes in under a minute.
MAX_FILE_BYTES = 1_000_000
# An .xlsx file is a zip; refusing large unpacked contents keeps a small "zip bomb" from filling memory.
MAX_UNPACKED_BYTES = 20_000_000
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
ROLE_NAMES = {"staff": "staff", "administrator": "administrator", "admin": "administrator"}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
LETTERS = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_password() -> str:
    """16 characters without look-alikes (no l, 1, O or 0), the same as the dashboard's Generate button."""
    return "".join(secrets.choice(LETTERS) for _ in range(16))


def cell_text(value) -> str:
    return "" if value is None else " ".join(str(value).split())


def read_rows(data: bytes) -> list[tuple[int, str, str, str]]:
    """(sheet row number, email, role, barangay) for every non-blank row of the first sheet."""
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "The file is over 1 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED_BYTES:
                raise HTTPException(422, "The file is too large to read")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Upload an Excel .xlsx file, such as the template") from None
    try:
        sheet = book.worksheets[0]
        rows = sheet.iter_rows(max_col=10, values_only=True)
        header = [cell_text(value).lower() for value in next(rows, ())]
        if "email" not in header:
            raise HTTPException(422, "The first row needs an Email column, as in the template")
        columns = {name: header.index(name) if name in header else None for name in ("email", "role", "barangay")}
        found = []
        for number, values in enumerate(rows, start=2):
            email, role, barangay = (
                cell_text(values[index]) if index is not None and index < len(values) else ""
                for index in columns.values()
            )
            row = (number, email.lower(), role.lower(), barangay)
            if any(row[1:]):
                found.append(row)
                if len(found) > MAX_ROWS:
                    raise HTTPException(422, f"Add at most {MAX_ROWS} accounts per file")
        return found
    finally:
        book.close()


def check(db: Session, rows: list[tuple[int, str, str, str]]) -> list[dict]:
    """Each row with the account it would create, or its first problem."""
    areas = {area.name.casefold(): area for area in db.scalars(select(Barangay))}
    emails = [email for _, email, _, _ in rows]
    taken = set(db.scalars(select(User.email).where(User.email.in_(emails)))) if emails else set()
    seen = set()
    checked = []
    for number, email, role_text, barangay_text in rows:
        role = ROLE_NAMES.get(role_text or "staff")
        area = areas.get(barangay_text.casefold()) if barangay_text else None
        if not EMAIL.match(email) or len(email) > 320:
            problem = "Not an email address"
        elif email in seen:
            problem = "This email is already in the file"
        elif email in taken:
            problem = "Email already registered"
        elif not role:
            problem = "Role must be staff or administrator"
        elif barangay_text and not area:
            problem = "No barangay with this name"
        elif role == "administrator" and area:
            problem = "Administrators see every barangay, so leave the barangay blank"
        elif role == "staff" and not area and areas:
            problem = "Staff need a barangay"
        else:
            problem = None
        seen.add(email)
        checked.append(
            {
                "row": number,
                "email": email,
                "role": role or role_text,
                "barangay": area.name if area else barangay_text or None,
                "barangay_id": area.id if area else None,
                "error": problem,
            }
        )
    return checked


def public(row: dict) -> dict:
    return {key: row[key] for key in ("row", "email", "role", "barangay", "error")}


@router.get("/template")
def template(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """A workbook to fill in: an Accounts sheet with dropdowns, the barangay names to pick from, and instructions."""
    administrator(user)
    names = [area.name for area in db.scalars(select(Barangay).order_by(Barangay.name))]
    book = Workbook()
    sheet = book.active
    sheet.title = "Accounts"
    sheet.append(["Email", "Role", "Barangay"])
    sheet.append(["juan.delacruz@example.test", "staff", names[0] if names else ""])
    sheet.append(["maria.santos@example.test", "administrator", ""])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="58CC02")
    for cell in (*sheet[2], *sheet[3]):
        cell.font = Font(italic=True, color="777777")
    sheet.column_dimensions["A"].width = 36
    sheet.column_dimensions["B"].width = 16
    sheet.column_dimensions["C"].width = 32
    sheet.freeze_panes = "A2"
    roles = DataValidation(type="list", formula1='"staff,administrator"', allow_blank=True)
    sheet.add_data_validation(roles)
    roles.add(f"B2:B{MAX_ROWS + 1}")

    listing = book.create_sheet("Barangays")
    listing.append(["Barangay names (copy exactly)"])
    listing["A1"].font = Font(bold=True)
    for name in names:
        listing.append([name])
    listing.column_dimensions["A"].width = 40
    if names:
        places = DataValidation(type="list", formula1=f"=Barangays!$A$2:$A${len(names) + 1}", allow_blank=True)
        sheet.add_data_validation(places)
        places.add(f"C2:C{MAX_ROWS + 1}")

    guide = book.create_sheet("Instructions")
    for line in (
        "How to add many staff accounts",
        "",
        "1. On the Accounts sheet, replace the two grey example rows with one row per person.",
        "2. Email: the address they will sign in with. Each email only once.",
        "3. Role: staff (the default when blank) or administrator.",
        "4. Barangay: required for staff, picked from the dropdown or the Barangays sheet. Leave it blank for "
        "administrators, who see every barangay.",
        f"5. At most {MAX_ROWS} people per file. Save as .xlsx.",
        "6. On the Accounts page, upload the file. Check the preview: any row with a problem is marked, and "
        "nothing is saved until every row is fixed and you press Add.",
        "7. BarangAI makes a password for each person and shows it once. Download the list and give each "
        "password to its owner in person, then delete the list.",
        "",
        "Do not type passwords into this sheet. Residents sign up themselves and cannot be added here.",
    ):
        guide.append([line])
    guide["A1"].font = Font(bold=True, size=14)
    guide.column_dimensions["A"].width = 110

    data = io.BytesIO()
    book.save(data)
    return Response(
        data.getvalue(),
        media_type=XLSX,
        headers={"Content-Disposition": 'attachment; filename="barangai-staff-template.xlsx"'},
    )


@router.post("")
def import_accounts(
    request: Request,
    file: UploadFile = File(...),
    apply: bool = Form(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_csrf),
):
    """Preview by default. With apply, creates every account in one transaction when no row has a problem, and
    returns each new account's generated password once."""
    administrator(user)
    rate_limit(request, "admin_import", 10, key=user.id)
    rows = check(db, read_rows(file.file.read(MAX_FILE_BYTES + 1)))
    if not rows:
        raise HTTPException(422, "The file has no accounts in it")
    if not apply or any(row["error"] for row in rows):
        return {"rows": [public(row) for row in rows], "created": []}
    created = []
    # Release the connection while hashing: each hash waits for one of two slots shared with sign-ins.
    db.rollback()
    for row in rows:
        password = new_password()
        account = User(
            email=row["email"], password_hash=hash_password(password), role=row["role"], barangay_id=row["barangay_id"]
        )
        db.add(account)
        created.append({"email": row["email"], "role": row["role"], "barangay": row["barangay"], "password": password})
    try:
        db.commit()
    except Exception:
        db.rollback()
        # Someone registered one of these emails while the passwords were being made.
        raise HTTPException(409, "An email was registered meanwhile. Upload the file again to check it.") from None
    log.info("Administrator %s added %d accounts from a spreadsheet", user.id, len(created))
    return {"rows": [public(row) for row in rows], "created": created}
