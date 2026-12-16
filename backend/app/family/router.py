import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy import select

from app.auth.deps import CurrentUser
from app.core.deps import DbSession
from app.family.models import FamilyMember
from app.family.service import access_via_family, family_slots
from app.notifications.mailer import get_mailer

router = APIRouter(prefix="/family", tags=["family"])


class MemberIn(BaseModel):
    email: EmailStr


class MemberOut(BaseModel):
    id: uuid.UUID
    email: str


class FamilyOut(BaseModel):
    slots: int  # сколько всего мест на подписке
    members: list[MemberOut]
    owner: str | None  # если пользователь сам подключён к чужой семейной подписке


async def _out(db, user) -> FamilyOut:
    members = await db.scalars(select(FamilyMember).where(FamilyMember.owner_id == user.id))
    owner = await access_via_family(db, user)
    return FamilyOut(
        slots=await family_slots(db, user.id),
        members=[MemberOut(id=m.id, email=m.email) for m in members],
        owner=(owner.name or owner.email) if owner else None,
    )


@router.get("")
async def my_family(user: CurrentUser, db: DbSession) -> FamilyOut:
    return await _out(db, user)


@router.post("/members", status_code=201)
async def add_member(body: MemberIn, user: CurrentUser, db: DbSession) -> FamilyOut:
    """Подключить родственника по почте. Он входит в Sourex со своей почтой и видит цены."""
    email = body.email.lower()
    slots = await family_slots(db, user.id)
    if slots == 0:
        raise HTTPException(403, "Подключать родственников можно на семейном тарифе")
    if email == user.email:
        raise HTTPException(400, "Это ваша почта")
    current = list(await db.scalars(select(FamilyMember).where(FamilyMember.owner_id == user.id)))
    if any(m.email == email for m in current):
        raise HTTPException(409, "Этот человек уже подключён")
    if len(current) >= slots:
        raise HTTPException(409, f"На вашем тарифе можно подключить {slots} человек")
    db.add(FamilyMember(owner_id=user.id, email=email))
    await db.commit()
    who = user.name or user.email
    await get_mailer().send(
        email,
        "Вас подключили к семейной подписке Sourex",
        f"{who} подключил(а) вас к своей подписке Sourex: вам открыты оптовые цены на "
        f"автозапчасти. Войдите на sourex.ru с этой почтой ({email}).",
    )
    return await _out(db, user)


@router.delete("/members/{member_id}")
async def remove_member(member_id: uuid.UUID, user: CurrentUser, db: DbSession) -> FamilyOut:
    m = await db.get(FamilyMember, member_id)
    if m is None or m.owner_id != user.id:
        raise HTTPException(404, "Не найдено")
    await db.delete(m)
    await db.commit()
    return await _out(db, user)
