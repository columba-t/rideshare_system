class AppError(Exception):
    """Базовая ошибка бизнес-логики. Преобразуется в HTTP-ответ в main.py."""

    status_code = 400

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class NotFoundError(AppError):
    status_code = 404


class DuplicateError(AppError):
    status_code = 409


class ConflictError(AppError):
    status_code = 409


class BusinessRuleError(AppError):
    status_code = 400
