import io
import zipfile

from conftest import register
from openpyxl import Workbook, load_workbook
from test_admin import ADMIN_PASSWORD, as_admin
from test_barangays import account, load_areas
from test_cases import headers


def sheet(*rows, header=("Email", "Role", "Barangay")):
    book = Workbook()
    page = book.active
    page.append(list(header))
    for row in rows:
        page.append(list(row))
    data = io.BytesIO()
    book.save(data)
    return data.getvalue()


def upload(client, data, apply=False):
    return client.post(
        "/admin/accounts/import",
        files={"file": ("staff.xlsx", data, "application/octet-stream")},
        data={"apply": "true" if apply else "false"},
        headers=headers(client),
    )


def test_preview_flags_each_problem_and_saves_nothing(client):
    load_areas()
    account("taken@example.test", "staff", "South")
    as_admin(client)
    data = sheet(
        ("  New.One@Example.test ", "", "south"),
        ("new.one@example.test", "staff", "South"),
        ("taken@example.test", "staff", "South"),
        ("not-an-email", "staff", "South"),
        ("boss@example.test", "admin", "South"),
        ("nowhere@example.test", "staff", "Atlantis"),
        ("loose@example.test", "staff", ""),
        ("odd@example.test", "resident", ""),
        (None, None, None),
        ("chief@example.test", "Administrator", None),
    )
    response = upload(client, data)
    assert response.status_code == 200, response.text
    rows = {row["row"]: row for row in response.json()["rows"]}
    assert rows[2] == {"row": 2, "email": "new.one@example.test", "role": "staff", "barangay": "South", "error": None}
    assert rows[3]["error"] == "This email is already in the file"
    assert rows[4]["error"] == "Email already registered"
    assert rows[5]["error"] == "Not an email address"
    assert rows[6]["error"].startswith("Administrators see every barangay")
    assert rows[7]["error"] == "No barangay with this name"
    assert rows[8]["error"] == "Staff need a barangay"
    assert rows[9]["error"] == "Role must be staff or administrator"
    assert 10 not in rows  # blank rows are skipped
    assert rows[11]["role"] == "administrator" and rows[11]["error"] is None
    assert response.json()["created"] == []
    # Applying a sheet with any problem saves nothing either.
    assert upload(client, data, apply=True).json()["created"] == []
    emails = [item["email"] for item in client.get("/admin/accounts", params={"role": "staff"}).json()]
    assert "new.one@example.test" not in emails


def test_apply_creates_every_account_with_a_generated_password_that_signs_in(client):
    load_areas()
    as_admin(client)
    data = sheet(("ana.staff@example.test", "staff", "North"), ("ben.admin@example.test", "administrator", ""))
    response = upload(client, data, apply=True)
    assert response.status_code == 200, response.text
    created = {item["email"]: item for item in response.json()["created"]}
    assert set(created) == {"ana.staff@example.test", "ben.admin@example.test"}
    assert created["ana.staff@example.test"]["barangay"] == "North"
    password = created["ana.staff@example.test"]["password"]
    assert len(password) == 16 and password != created["ben.admin@example.test"]["password"]
    client.cookies.clear()
    signed_in = client.post("/auth/login", json={"email": "ana.staff@example.test", "password": password})
    assert signed_in.status_code == 200 and signed_in.json()["role"] == "staff"
    # The same sheet again finds them registered.
    as_admin(client)
    rows = upload(client, data).json()["rows"]
    assert all(row["error"] == "Email already registered" for row in rows)


def test_only_administrators_import_and_download_the_template(client):
    load_areas()
    account("south@example.test", "staff", "South")
    client.cookies.clear()
    assert (
        client.post("/auth/login", json={"email": "south@example.test", "password": ADMIN_PASSWORD}).status_code == 200
    )
    assert upload(client, sheet(("x@example.test", "staff", "South"))).status_code == 403
    assert client.get("/admin/accounts/import/template").status_code == 403
    client.cookies.clear()
    register(client, "ana@example.test")
    assert client.get("/admin/accounts/import/template").status_code == 403
    as_admin(client)
    # Without the CSRF header, nothing is read.
    plain = client.post("/admin/accounts/import", files={"file": ("s.xlsx", sheet(), "application/octet-stream")})
    assert plain.status_code == 403


def test_template_lists_barangays_and_reads_back_as_a_valid_preview(client):
    load_areas()
    as_admin(client)
    response = client.get("/admin/accounts/import/template")
    assert response.status_code == 200
    assert "barangai-staff-template.xlsx" in response.headers["content-disposition"]
    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["Accounts", "Barangays", "Instructions"]
    assert [cell.value for cell in book["Accounts"][1]] == ["Email", "Role", "Barangay"]
    assert {row[0] for row in book["Barangays"].iter_rows(min_row=2, values_only=True)} >= {"North", "South"}
    assert any("passwords" in (row[0] or "") for row in book["Instructions"].iter_rows(values_only=True))
    # The example rows are valid as they stand, so the template itself previews cleanly.
    rows = upload(client, response.content).json()["rows"]
    assert len(rows) == 2 and all(row["error"] is None for row in rows)


def test_refuses_files_that_are_not_usable_sheets(client):
    load_areas()
    as_admin(client)
    assert upload(client, b"email,role\nx@example.test,staff\n").status_code == 422
    assert upload(client, sheet(("x@example.test",), header=("Name",))).status_code == 422
    assert upload(client, sheet()).status_code == 422  # no accounts
    too_many = sheet(*[(f"p{n}@example.test", "administrator", "") for n in range(101)])
    assert "at most 100" in upload(client, too_many).json()["detail"]
    assert upload(client, b"0" * 1_000_001).status_code == 413
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/big.xml", b"0" * 25_000_000)
    assert upload(client, bomb.getvalue()).status_code == 422
