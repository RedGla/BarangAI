"""Administrator tools in the dashboard: create staff and administrator accounts, move staff to another barangay,
set a new password for someone who forgot theirs, ban or delete any account, and delete a report outright.
Everything here is for administrators only; staff keep deciding residents' deletion requests for their barangay.

Deleting a resident removes them and all their reports, as when residents delete themselves. Staff and
administrators appear in other people's report histories, so deleting one keeps the row for that history but
removes the email, password, sign-ins and role: the account can never sign in or be told about reports again."""

import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import delete_report as deletion
from .accounts import erase_resident
from .auth import MAX_PASSWORD, get_current_user, hash_password, rate_limit, require_csrf, require_role
from .db import get_db
from .media import delete_image
from .models import Barangay, LoginSession, Notification, OAuthIdentity, Report, User, now

router = APIRouter(prefix="/admin")
log = logging.getLogger(__name__)
ROLES = ("resident", "staff", "administrator")
DESK_ROLES = ("staff", "administrator")
REMOVED = "removed"
PAGE = 100


class NewAccount(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=12, max_length=MAX_PASSWORD)
    role: str = Field(pattern="^(staff|administrator)$")
    barangay_id: str | None = None


class Move(BaseModel):
    barangay_id: str = Field(min_length=1, max_length=36)


class NewPassword(BaseModel):
    password: str = Field(min_length=12, max_length=MAX_PASSWORD)


class Ban(BaseModel):
    banned: bool


def administrator(user: User) -> User:
    require_role(user, ("administrator",))
    return user


def account_data(user: User, reports: int = 0):
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "barangay_id": user.barangay_id,
        "barangay": user.barangay.name if user.barangay_id else None,
        "google": bool(user.identities),
        "banned": user.banned_at is not None,
        "reports": reports,
    }


def report_count(db: Session, user_id: str) -> int:
    return db.scalar(select(func.count()).select_from(Report).where(Report.resident_id == user_id)) or 0


def target(db: Session, account_id: str, user: User) -> User:
    """Another live account. Administrators manage their own account in account settings."""
    account = db.get(User, account_id)
    if not account or account.role not in ROLES:
        raise HTTPException(404, "Account not found")
    if account.id == user.id:
        raise HTTPException(409, "Manage your own account in account settings")
    return account


def barangay_for(db: Session, barangay_id: str | None) -> Barangay | None:
    if not barangay_id:
        return None
    area = db.get(Barangay, barangay_id)
    if not area:
        raise HTTPException(422, "Choose a barangay from the list")
    return area


def sign_out(db: Session, account_id: str):
    db.execute(delete(LoginSession).where(LoginSession.user_id == account_id))


@router.get("/accounts")
def list_accounts(
    role: str | None = Query(default=None, pattern="^(resident|staff|administrator)$"),
    q: str | None = Query(default=None, max_length=320),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Up to 100 accounts, by email within each role. Search by part of the email."""
    administrator(user)
    reports = (
        select(Report.resident_id, func.count().label("total")).group_by(Report.resident_id).subquery()
    )
    query = (
        select(User, func.coalesce(reports.c.total, 0))
        .outerjoin(reports, reports.c.resident_id == User.id)
        .where(User.role.in_((role,) if role else ROLES))
    )
    if q and q.strip():
        needle = q.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.where(User.email.like(f"%{needle}%", escape="\\"))
    rows = db.execute(query.order_by(User.role, User.email).limit(PAGE)).all()
    return [account_data(account, total) for account, total in rows]


@router.post("/accounts", status_code=201)
def create_account(body: NewAccount, request: Request, db: Session = Depends(get_db), user: User = Depends(require_csrf)):
    """Staff and administrator accounts only: residents sign up themselves."""
    administrator(user)
    rate_limit(request, "admin_accounts", 20, key=user.id)
    email = body.email.strip().lower()
    area = barangay_for(db, body.barangay_id)
    if body.role == "administrator" and area:
        raise HTTPException(422, "Administrators see every barangay, so they do not belong to one")
    if body.role == "staff" and not area and db.scalar(select(Barangay.id).limit(1)):
        raise HTTPException(422, "Staff need a barangay")
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "Email already registered")
    password_hash = hash_password(body.password)
    account = User(email=email, password_hash=password_hash, role=body.role, barangay_id=area.id if area else None)
    db.add(account)
    db.commit()
    db.refresh(account)
    log.info("An administrator created a %s account", body.role)
    return account_data(account)


@router.patch("/accounts/{account_id}")
def move_account(account_id: str, body: Move, db: Session = Depends(get_db), user: User = Depends(require_csrf)):
    """Moves staff to another barangay. Administrators belong to none."""
    administrator(user)
    account = target(db, account_id, user)
    if account.role != "staff":
        raise HTTPException(409, "Only staff belong to a barangay")
    account.barangay_id = barangay_for(db, body.barangay_id).id
    db.commit()
    db.refresh(account)
    return account_data(account)


@router.post("/accounts/{account_id}/password", status_code=204)
def reset_password(
    account_id: str,
    body: NewPassword,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_csrf),
):
    """For someone who forgot their password: the site sends no email. Signs the account out everywhere."""
    administrator(user)
    rate_limit(request, "admin_accounts", 20, key=user.id)
    account = target(db, account_id, user)
    if account.identities:
        raise HTTPException(409, "This account signs in with Google")
    account.password_hash = hash_password(body.password)
    sign_out(db, account.id)
    db.commit()


@router.post("/accounts/{account_id}/ban")
def ban_account(account_id: str, body: Ban, db: Session = Depends(get_db), user: User = Depends(require_csrf)):
    """A banned account is signed out and cannot sign in; its reports stay. Lifting the ban lets it sign in again."""
    administrator(user)
    account = target(db, account_id, user)
    if body.banned:
        account.banned_at = account.banned_at or now()
        sign_out(db, account.id)
    else:
        account.banned_at = None
    db.commit()
    db.refresh(account)
    action = "banned" if body.banned else "unbanned"
    log.info("Administrator %s %s %s account %s", user.id, action, account.role, account.id)
    return account_data(account, report_count(db, account.id))


@router.delete("/accounts/{account_id}", status_code=204)
def delete_account(account_id: str, db: Session = Depends(get_db), user: User = Depends(require_csrf)):
    administrator(user)
    account = target(db, account_id, user)
    role, account_id = account.role, account.id
    if role == "resident":
        images = erase_resident(db, account.id)
        # The rows are still uncommitted if storage refuses, so the administrator can simply try again.
        for location in images:
            delete_image(location)
        db.commit()
        log.info("Administrator %s deleted resident account %s (%d photos removed)", user.id, account_id, len(images))
        return
    # Kept for the report histories it appears in, with nothing left that identifies or signs in.
    account.email = f"removed-{account.id}@deleted.invalid"
    account.password_hash = hash_password(secrets.token_urlsafe(48))
    account.role = REMOVED
    account.barangay_id = None
    account.preferences = None
    account.banned_at = account.banned_at or now()
    for model, column in (
        (Notification, Notification.user_id),
        (OAuthIdentity, OAuthIdentity.user_id),
        (LoginSession, LoginSession.user_id),
    ):
        db.execute(delete(model).where(column == account.id))
    db.commit()
    log.info("Administrator %s deleted %s account %s", user.id, role, account_id)


@router.delete("/reports/{report_id}", status_code=204)
def delete_report(report_id: str, db: Session = Depends(get_db), user: User = Depends(require_csrf)):
    """Removes a report, its photos and history at once, and takes back its points (never below zero)."""
    administrator(user)
    report = db.scalar(select(Report).where(Report.id == report_id).with_for_update())
    if not report:
        raise HTTPException(404, "Report not found")
    images = deletion.erase_rows(db, report)
    for location in images:
        delete_image(location)
    db.commit()
    log.info("Administrator %s deleted report %s (%d photos removed)", user.id, report_id, len(images))
