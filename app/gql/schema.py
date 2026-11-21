import strawberry

from fastapi import Depends
from strawberry.extensions import MaskErrors
from strawberry.fastapi import GraphQLRouter

from app.gql.mutations import Mutation
from app.gql.queries import Query
from app.models import User as UserModel
from app.users import fastapi_users

optional_user = fastapi_users.current_user(active=True, optional=True)


async def get_context(user: UserModel | None = Depends(optional_user)):
    return {"user": user}




def should_mask_error(error) -> bool:
    # maskujemy tylko wyjątki z resolverów (mają path); błędy walidacji zapytania i zmiennych
    # (np. zły UUID) powstają przed wykonaniem i zostają jawne, tak jak nasze PermissionError/ValueError
    original = error.original_error
    return bool(error.path) and original is not None and not isinstance(original, (PermissionError, ValueError))


schema = strawberry.Schema(query=Query, mutation=Mutation, extensions=[lambda: MaskErrors(should_mask_error)])
graphql_router = GraphQLRouter(
    schema,
    context_getter=get_context,
    graphql_ide="graphiql",
)
