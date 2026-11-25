"""Shared wording for the local greeting and spoken report summaries."""


def greeting(hour: int) -> str:
    return "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"


def addressed_summary(text: str, address: str) -> str:
    first, _, rest = text.removesuffix(".").partition(". ")
    return f"{first}, {address}." + (f" {rest}." if rest else "")
