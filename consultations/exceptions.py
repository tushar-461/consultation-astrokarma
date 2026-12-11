class InvalidStateTransition(Exception):
    """Raised when a session action is not allowed from the current status."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class SessionPermissionDenied(Exception):
    """Raised when the caller is not allowed to act on this session."""

    def __init__(self, message: str = "You cannot perform this action on this session.") -> None:
        self.message = message
        super().__init__(message)


class InsufficientBalanceToStart(Exception):
    """Raised when wallet balance is below the minimum required to start."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)
