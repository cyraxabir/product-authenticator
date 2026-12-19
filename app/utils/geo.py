def get_client_ip(x_forwarded_for: str | None = None) -> str:
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return "unknown"
