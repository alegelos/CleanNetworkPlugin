"""Validate the public HTTPS origin shared by the service and release builder."""
import ipaddress
import re
from urllib.parse import urlsplit


def https_origin(value: str) -> str:
    """Validate operator configuration, never accepting wildcard authorities."""
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
        if (
            not value.isascii()
            or any(character.isspace() for character in value)
            or parsed.scheme != "https"
            or not hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or (port is not None and not 1 <= port <= 65535)
        ):
            raise ValueError
        try:
            ipaddress.ip_address(hostname)
        except ValueError:
            if len(hostname) > 253 or any(
                not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in hostname.split(".")
            ):
                raise ValueError from None
        authority = f"[{hostname}]" if ":" in hostname else hostname
        if port is not None and port != 443:
            authority += f":{port}"
        return f"https://{authority}"
    except ValueError:
        raise ValueError("Public and allowed origins must be HTTPS origins without paths or wildcards.") from None
