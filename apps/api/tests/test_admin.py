from conftest import register
from test_barangays import account, load_areas
from test_cases import PASSWORD, headers, login, resident_report, walk

ADMIN_PASSWORD = "account-password-123"


def as_admin(client):
    client.cookies.clear()
    assert client.post("/auth/login", json={"email": "admin@example.test", "password": ADMIN_PASSWORD}).status_code == 200


def find(client, email):
    return next(item for item in client.get("/admin/accounts", params={"q": email}).json() if item["email"] == email)


def area_id(client, name):
    return next(item["id"] for item in client.get("/rewards/barangays").json() if item["name"] == name)


def test_only_administrators_reach_the_admin_tools(client, photo):
    load_areas()
    account("south@example.test", "staff", "South")
    report = resident_report(client, photo, "ana@example.test")
    for email, password in (("ana@example.test", PASSWORD), ("south@example.test", ADMIN_PASSWORD)):
        client.cookies.clear()
        assert client.post("/auth/login", json={"email": email, "password": password}).status_code == 200
        assert client.get("/admin/accounts").status_code == 403
        new = {"email": "x@example.test", "password": "long-enough-password", "role": "staff"}
        assert client.post("/admin/accounts", json=new, headers=headers(client)).status_code == 403
        assert client.delete(f"/admin/reports/{report}", headers=headers(client)).status_code == 403
    as_admin(client)
    ana = find(client, "ana@example.test")
    client.cookies.clear()
    login(client, "ana@example.test")
    assert client.post(f"/admin/accounts/{ana['id']}/ban", json={"banned": False}, headers=headers(client)).status_code == 403
    as_admin(client)
    # Without the CSRF header, nothing changes.
    assert client.delete(f"/admin/reports/{report}").status_code == 403


def test_administrator_creates_staff_in_a_barangay_who_can_then_sign_in(client):
    load_areas()
    as_admin(client)
    south = area_id(client, "South")
    body = {"email": "New.Staff@example.test", "password": "staff-password-123", "role": "staff"}
    assert client.post("/admin/accounts", json=body, headers=headers(client)).status_code == 422  # needs a barangay
    made = client.post("/admin/accounts", json={**body, "barangay_id": south}, headers=headers(client))
    assert made.status_code == 201, made.text
    assert made.json()["barangay"] == "South" and made.json()["email"] == "new.staff@example.test"
    assert client.post("/admin/accounts", json={**body, "barangay_id": south}, headers=headers(client)).status_code == 409
    admin_with_area = {"email": "a2@example.test", "password": "admin-password-123", "role": "administrator",
                       "barangay_id": south}
    assert client.post("/admin/accounts", json=admin_with_area, headers=headers(client)).status_code == 422
    resident = {"email": "r@example.test", "password": "long-enough-password", "role": "resident"}
    assert client.post("/admin/accounts", json=resident, headers=headers(client)).status_code == 422
    north = area_id(client, "North")
    moved = client.patch(f"/admin/accounts/{made.json()['id']}", json={"barangay_id": north}, headers=headers(client))
    assert moved.json()["barangay"] == "North"
    client.cookies.clear()
    signed_in = client.post("/auth/login", json={"email": "new.staff@example.test", "password": "staff-password-123"})
    assert signed_in.json()["role"] == "staff" and signed_in.json()["barangay"] == "North"


def test_password_reset_signs_the_account_out(client):
    load_areas()
    register(client, "ana@example.test")
    as_admin(client)
    ana = find(client, "ana@example.test")
    other = client.__class__(client.app)
    assert other.post("/auth/login", json={"email": "ana@example.test", "password": PASSWORD}).status_code == 200
    reset = client.post(f"/admin/accounts/{ana['id']}/password", json={"password": "a-brand-new-password"},
                        headers=headers(client))
    assert reset.status_code == 204
    assert other.get("/auth/me").status_code == 401
    me = client.get("/auth/me").json()
    assert client.post(f"/admin/accounts/{me['id']}/password", json={"password": "a-brand-new-password"},
                       headers=headers(client)).status_code == 409
    client.cookies.clear()
    assert client.post("/auth/login", json={"email": "ana@example.test", "password": "a-brand-new-password"}).status_code == 200


def test_banned_accounts_are_signed_out_and_refused_until_lifted(client, photo):
    load_areas()
    resident_report(client, photo, "ana@example.test")
    other = client.__class__(client.app)
    assert other.post("/auth/login", json={"email": "ana@example.test", "password": PASSWORD}).status_code == 200
    as_admin(client)
    ana = find(client, "ana@example.test")
    banned = client.post(f"/admin/accounts/{ana['id']}/ban", json={"banned": True}, headers=headers(client))
    assert banned.json()["banned"] is True and banned.json()["reports"] == 1
    assert other.get("/auth/me").status_code == 401
    refused = other.post("/auth/login", json={"email": "ana@example.test", "password": PASSWORD})
    assert refused.status_code == 403 and "suspended" in refused.json()["detail"]
    # A wrong password still says only that the credentials are wrong.
    assert other.post("/auth/login", json={"email": "ana@example.test", "password": "wrong-password-x"}).status_code == 401
    me = client.get("/auth/me").json()
    assert client.post(f"/admin/accounts/{me['id']}/ban", json={"banned": True}, headers=headers(client)).status_code == 409
    client.post(f"/admin/accounts/{ana['id']}/ban", json={"banned": False}, headers=headers(client))
    assert other.post("/auth/login", json={"email": "ana@example.test", "password": PASSWORD}).status_code == 200


def test_deleting_a_resident_removes_their_reports_and_photos(client, photo):
    from barangai.db import session_for_url
    from barangai.models import Report, User

    load_areas()
    resident_report(client, photo, "ana@example.test")
    with session_for_url() as db:
        image = db.query(Report).one().image_path
    as_admin(client)
    ana = find(client, "ana@example.test")
    assert client.delete(f"/admin/accounts/{ana['id']}", headers=headers(client)).status_code == 204
    with session_for_url() as db:
        assert db.query(Report).count() == 0
        assert db.query(User).filter_by(email="ana@example.test").count() == 0
    from pathlib import Path

    assert not Path(image).exists()


def test_deleting_staff_keeps_history_but_removes_sign_in(client, photo):
    load_areas()
    account("south@example.test", "staff", "South")
    report = resident_report(client, photo, "ana@example.test", latitude="14.605", longitude="121.005")
    client.cookies.clear()
    client.post("/auth/login", json={"email": "south@example.test", "password": ADMIN_PASSWORD})
    walk(client, report, "Under Verification")
    as_admin(client)
    staff = find(client, "south@example.test")
    assert client.delete(f"/admin/accounts/{staff['id']}", headers=headers(client)).status_code == 204
    assert all(item["email"] != "south@example.test" for item in client.get("/admin/accounts").json())
    assert client.get(f"/reports/{report}").json()["status"] == "Under Verification"
    client.cookies.clear()
    assert client.post("/auth/login", json={"email": "south@example.test", "password": ADMIN_PASSWORD}).status_code == 401
    as_admin(client)
    assert client.delete(f"/admin/accounts/{staff['id']}", headers=headers(client)).status_code == 404


def test_administrator_deletes_a_report_and_its_points(client, photo):
    load_areas()
    report = resident_report(client, photo, "ana@example.test", latitude="14.605", longitude="121.005")
    as_admin(client)
    walk(client, report, "Under Verification", "Accepted")
    assert client.delete(f"/admin/reports/{report}", headers=headers(client)).status_code == 204
    assert client.get(f"/reports/{report}").status_code == 404
    assert client.delete(f"/admin/reports/{report}", headers=headers(client)).status_code == 404
    client.cookies.clear()
    login(client, "ana@example.test")
    assert client.get("/points").json()["balance"] == 0


def test_listing_filters_by_role_and_search(client):
    load_areas()
    account("south@example.test", "staff", "South")
    register(client, "ana@example.test")
    register(client, "100%_odd@example.test")
    as_admin(client)
    residents = client.get("/admin/accounts", params={"role": "resident"}).json()
    assert {item["email"] for item in residents} == {"ana@example.test", "100%_odd@example.test"}
    assert [item["email"] for item in client.get("/admin/accounts", params={"q": "%_"}).json()] == ["100%_odd@example.test"]
    staff = client.get("/admin/accounts", params={"role": "staff"}).json()
    assert [(item["email"], item["barangay"]) for item in staff] == [("south@example.test", "South")]
