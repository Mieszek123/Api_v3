import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app.db import User
from app.mail import mail_backend
from app.schemas import UserCreate, UserRead, UserUpdate
from app.users import current_active_user, fastapi_users
from app.routes import router
from app.gql.schema import graphql_router
from app.auth_tokens import router as auth_tokens_router
from app.rate_limit import auth_rate_limit


@asynccontextmanager
async def lifespan(app: FastAPI):
    mail_backend()  # zła konfiguracja maili = brak startu, a nie 500 po zapisaniu konta
    yield


app = FastAPI(lifespan=lifespan)

app.include_router(router)

# własny login (access + refresh token) zamiast fastapi_users.get_auth_router
app.include_router(auth_tokens_router, prefix="/auth/jwt", tags=["auth"])
app.include_router(
    fastapi_users.get_register_router(UserRead, UserCreate),
    prefix="/auth",
    tags=["auth"],
)
app.include_router(
    fastapi_users.get_reset_password_router(),
    prefix="/auth",
    tags=["auth"],
)
app.include_router(
    fastapi_users.get_verify_router(UserRead),
    prefix="/auth",
    tags=["auth"],
)
app.include_router(
    fastapi_users.get_users_router(UserRead, UserUpdate),
    prefix="/users",
    tags=["users"],
)

app.include_router(graphql_router, prefix="/graphql")

from fastapi.middleware.cors import CORSMiddleware

# przed CORS, żeby odpowiedź 429 też dostała nagłówki CORS (ostatnio dodany middleware jest zewnętrzny)
app.middleware("http")(auth_rate_limit)

app.add_middleware(
    CORSMiddleware,
    # lista originów po przecinku w CORS_ORIGINS; domyślnie lokalny frontend + testforge
    allow_origins=os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,https://testforge.pl,https://admin.testforge.pl"
    ).split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/authenticated-route")
async def authenticated_route(user: User = Depends(current_active_user)):
    return {"message": f"Hello {user.email}!"}