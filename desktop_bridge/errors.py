class BridgeError(Exception):
    """Only trusted, content-free diagnostics may be constructed here."""
    def __init__(self, status, category, message, parameter=None, refusal=None):
        super().__init__(category)
        self.status, self.category, self.message, self.parameter = status, category, message, parameter
        self.refusal = refusal  # Allowlisted classifier category (D-65), never provider text.

    def body(self):
        metadata = {"error_type": self.category}
        if self.parameter:
            metadata["parameter"] = self.parameter
        if self.refusal:
            metadata["refusal_category"] = self.refusal
        return {"error": {"code": self.status, "message": self.message, "metadata": metadata}}
