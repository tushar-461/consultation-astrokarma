class InsufficientBalance(Exception):
    """Raised when a debit would make the wallet balance negative."""

    def __init__(self, message: str = "Insufficient wallet balance.") -> None:
        self.message = message
        super().__init__(message)


class InvalidRecharge(Exception):
    """Raised for bad recharge amounts or conflicting status transitions."""

    def __init__(self, message: str = "Invalid recharge request.") -> None:
        self.message = message
        super().__init__(message)
