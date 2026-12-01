import hmac
import os

import strawberry

from fastapi import Depends, Request
from sqlalchemy import select
from strawberry.extensions import MaskErrors, MaxAliasesLimiter, MaxTokensLimiter, QueryDepthLimiter
from strawberry.fastapi import GraphQLRouter

from app.db import async_session_maker
from app.gql.mutations import Mutation
from app.gql.queries import Query
from app.models import User as UserModel
from app.users import fastapi_users

optional_user = fastapi_users.current_user(active=True, optional=True)

# konto, w imieniu którego działa ADMIN_API_TOKEN; zakładane ręcznie (rejestracja + is_superuser w bazie)
SERVICE_ADMIN_EMAIL = "api-admin@testforge.pl"


async def get_context(request: Request, user: UserModel | None = Depends(optional_user)):
    # ADMIN_API_TOKEN (zmienna z GitLaba) = stały token admina bez logowania; brak zmiennej = wyłączone.
    # Nie wygasa: wyciek = zmienić zmienną i zrobić redeploy.
    token = os.environ.get("ADMIN_API_TOKEN")
    if user is None and token and hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {token}"):
        async with async_session_maker() as session:
            user = await session.scalar(
                select(UserModel).where(
                    UserModel.email == SERVICE_ADMIN_EMAIL, UserModel.is_superuser, UserModel.is_active
                )
            )
    return {"user": user}




def should_mask_error(error) -> bool:
    # maskujemy tylko wyjątki z resolverów (mają path); błędy walidacji zapytania i zmiennych
    # (np. zły UUID) powstają przed wykonaniem i zostają jawne, tak jak nasze PermissionError/ValueError
    original = error.original_error
    return bool(error.path) and original is not None and not isinstance(original, (PermissionError, ValueError))


# Limity chronią przed zapytaniami, które jednym żądaniem zajmują serwer i bazę (głęboko zagnieżdżone,
# setki aliasów tego samego pola, gigantyczny tekst zapytania). Najgłębsze prawdziwe zapytanie
# (me { roles { permissions { name } } }) ma głębokość 4, więc 10 zostawia zapas.
MAX_QUERY_DEPTH = 10
MAX_ALIASES = 30
MAX_TOKENS = 3000

schema = strawberry.Schema(
    query=Query,
    mutation=Mutation,
    extensions=[
        lambda: QueryDepthLimiter(max_depth=MAX_QUERY_DEPTH),
        lambda: MaxAliasesLimiter(max_alias_count=MAX_ALIASES),
        lambda: MaxTokensLimiter(max_token_count=MAX_TOKENS),
        lambda: MaskErrors(should_mask_error),
    ],
)
# GraphiQL (GUI w przeglądarce) tylko gdy GRAPHIQL=1, czyli lokalnie; na prod testujemy Postmanem
graphql_router = GraphQLRouter(
    schema, context_getter=get_context, graphql_ide="graphiql" if os.getenv("GRAPHIQL") == "1" else None
)
