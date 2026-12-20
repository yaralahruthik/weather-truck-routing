"""Limits on what one visitor may ask for. `entry.py` supplies the counting."""

from http import HTTPStatus
from ipaddress import IPv6Address, IPv6Network, ip_address

from django.http import HttpRequest

from truck_routing.platform import services
from truck_routing.platform.responses import ErrorCode, Problem


async def check_limit(request: HttpRequest, action: str) -> None:
    if not await services.current().limiter.allows(action, _visitor(request)):
        raise Problem(
            HTTPStatus.TOO_MANY_REQUESTS,
            ErrorCode.TOO_MANY_REQUESTS,
            "You have made too many requests. Wait a minute and try again.",
        )


def _visitor(request: HttpRequest) -> str:
    """The visitor's address. One IPv6 customer controls a whole /64, so that counts as one."""
    text: str = request.headers.get("cf-connecting-ip", "local")
    try:
        address = ip_address(text)
    except ValueError:
        return text
    if isinstance(address, IPv6Address):
        return str(IPv6Network((address, 64), strict=False))
    return text
