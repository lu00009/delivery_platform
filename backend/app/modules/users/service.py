from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users import repository
from app.modules.users.errors import AdminEmailChangeNotAllowed, EmailInUse
from app.modules.users.models import User, UserRole
from app.modules.users.schemas import ProfileOut, ProfileUpdateIn

EMAIL_UNIQUE_CONSTRAINT = "uq_users_email"


def profile_out(user: User) -> ProfileOut:
    return ProfileOut(
        id=user.id,
        phone=user.phone,
        phone_verified=user.phone_verified,
        role=user.role,
        status=user.status,
        full_name=user.full_name,
        email=user.email,
        preferred_language=user.preferred_language,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


async def update_profile(session: AsyncSession, user: User, changes: ProfileUpdateIn) -> ProfileOut:
    fields = changes.model_dump(exclude_unset=True)
    # Lock the row: login-method changes (phone, Google) lock it too.
    locked = await repository.get_by_id_for_update(session, user.id)
    if locked is None:  # impossible: the user was just authenticated in this transaction
        raise RuntimeError("authenticated user vanished")

    if "email" in fields and fields["email"] != locked.email:
        # An admin's email is their login; changing it needs more than an access token.
        if locked.role is UserRole.ADMIN:
            raise AdminEmailChangeNotAllowed()
        if fields["email"] is not None:
            other = await repository.get_by_email(session, fields["email"])
            if other is not None and other.id != locked.id:
                raise EmailInUse()

    for name, value in fields.items():
        setattr(locked, name, value)
    try:
        # A savepoint, so a lost race on the unique email keeps the session usable.
        async with session.begin_nested():
            await session.flush()
    except IntegrityError as exc:
        if EMAIL_UNIQUE_CONSTRAINT in str(exc.orig):
            raise EmailInUse() from exc
        raise
    return profile_out(locked)
