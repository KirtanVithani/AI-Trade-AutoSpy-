from __future__ import annotations


class AppError(Exception):
    """An expected failure with a message that tells the user what to do next."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status
