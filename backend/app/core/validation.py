"""Ответ 422 с русскими текстами (контракты, «Общие правила»).

Формат FastAPI сохраняем: {"detail": [{"type", "loc", "msg", "ctx"}]}.
Поле "input" не отдаём: в нём было бы введённое значение, в том числе пароль.
"""

from typing import Any

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter, ValidationError

FIELD_NAMES = {
    "email": "Email",
    "password": "Пароль",
    "new_password": "Пароль",
    "current_password": "Пароль",
    "full_name": "Имя",
    "recovery_code": "Код",
    # клиника (раздел 9)
    "name": "Название",
    "address": "Адрес",
    "phone": "Телефон",
    "opens_at": "Открытие",
    "closes_at": "Закрытие",
    "work_days": "Рабочие дни",
    "breed": "Порода",
    "sex": "Пол",
    "species": "Вид",
    "specialization": "Специализация",
    "on_vacation": "Отпуск",
    "kind": "Вид особенности",
    "title": "Название",
    "description": "Описание",
    "date": "Дата",
    "appetite": "Аппетит",
    "energy": "Энергия",
    "symptoms": "Симптомы",
    "note": "Заметка",
}


def _message(error: dict[str, Any]) -> str:
    loc = error.get("loc") or ()
    field = FIELD_NAMES.get(str(loc[-1]), "Поле") if loc else "Поле"
    ctx = error.get("ctx") or {}
    match error["type"]:
        case "missing":
            return "Заполните поле"
        case "string_type":
            return f"{field}: ожидается строка"
        case "null_not_allowed":
            return f"{field}: null не допускается — не передавайте поле, чтобы не менять его"
        case "string_too_short" if ctx.get("min_length") == 1:
            return f"{field} не может быть пустым"
        case "string_too_short":
            return f"{field} — не короче {ctx['min_length']} символов"
        case "string_too_long":
            return f"{field} — не длиннее {ctx['max_length']} символов"
        case "enum" if loc and loc[-1] == "species":
            return "Вид: собака, кошка или другое"
        case "enum" if loc and loc[-1] == "sex":
            return "Пол: male, female или unknown"
        case "enum" if loc and loc[-1] in ("appetite", "energy"):
            return f"{field}: low, normal или high"
        case "float_type" if loc and loc[-1] == "weight":
            return "Вес: ожидается число"
        case "greater_than_equal" | "less_than_equal" if loc and loc[-1] == "weight":
            return "Вес — от 0,1 до 200 кг"
        case "bool_type":
            return f"{field}: ожидается true или false"
        case "json_invalid":
            return "Тело запроса — не JSON"
        case "model_attributes_type" | "dict_type":
            return "Тело запроса должно быть объектом"
        case "enum" if loc and loc[-1] == "kind":
            return "Вид особенности: allergy или chronic"
    # Наши PydanticCustomError уже с русским текстом
    return str(error["msg"])


def validation_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Тип Exception, а не RequestValidationError, — иначе mypy ругается на add_exception_handler
    assert isinstance(exc, RequestValidationError)
    detail = [
        {"type": e["type"], "loc": e["loc"], "msg": _message(e), "ctx": e.get("ctx")}
        for e in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(detail)})


def validate_value(field_type: Any, value: object, field: str) -> Any:
    """Проверка значения по типу поля вне HTTP — в сиде и CLI.

    Те же правила, что у API (schemas/fields.py); ошибка — ValueError с русским текстом.
    """
    try:
        return TypeAdapter(field_type).validate_python(value)
    except ValidationError as exc:
        raise ValueError(_message({**exc.errors()[0], "loc": (field,)})) from None
