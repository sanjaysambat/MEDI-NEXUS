from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """JSON uses camelCase to match the frontend TypeScript interfaces."""
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


def ok(data: object, message: str = "Request completed successfully") -> dict:
    return {"success": True, "data": data, "message": message}


def paged(items: list, page: int, limit: int, total: int) -> dict:
    return {"success": True, "data": items, "meta": {"page": page, "limit": limit, "total": total}, "message": "Request completed successfully"}
