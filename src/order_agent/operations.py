"""Shared order operations used by the Cursor SDK tools and the MCP server."""

from __future__ import annotations

import logging
from typing import Any, Callable

from .booker_client import BookerClient
from .logging_config import log_operation_failure, preview, redact

log = logging.getLogger(__name__)

BOOKING_PROPERTIES = {
    "firstname": {"type": "string", "description": "Guest first name"},
    "lastname": {"type": "string", "description": "Guest last name"},
    "totalprice": {"type": "number", "description": "Total order price"},
    "depositpaid": {"type": "boolean", "description": "Whether the deposit is paid"},
    "checkin": {"type": "string", "description": "Check-in date, YYYY-MM-DD"},
    "checkout": {"type": "string", "description": "Check-out date, YYYY-MM-DD"},
    "additionalneeds": {"type": "string", "description": "Extras such as Breakfast"},
}

LIST_ORDERS_SCHEMA = {
    "type": "object",
    "properties": {
        "firstname": {"type": "string"},
        "lastname": {"type": "string"},
        "checkin": {"type": "string", "description": "YYYY-MM-DD"},
        "checkout": {"type": "string", "description": "YYYY-MM-DD"},
    },
}

GET_DELETE_SCHEMA = {
    "type": "object",
    "properties": {"booking_id": {"type": "integer"}},
    "required": ["booking_id"],
}

CREATE_ORDER_SCHEMA = {
    "type": "object",
    "properties": BOOKING_PROPERTIES,
    "required": [
        "firstname",
        "lastname",
        "totalprice",
        "depositpaid",
        "checkin",
        "checkout",
    ],
}

UPDATE_ORDER_SCHEMA = {
    "type": "object",
    "properties": {"booking_id": {"type": "integer"}, **BOOKING_PROPERTIES},
    "required": ["booking_id"],
}

REPLACE_ORDER_SCHEMA = {
    "type": "object",
    "properties": {"booking_id": {"type": "integer"}, **BOOKING_PROPERTIES},
    "required": [
        "booking_id",
        "firstname",
        "lastname",
        "totalprice",
        "depositpaid",
        "checkin",
        "checkout",
    ],
}


def booking_from_args(args: dict[str, Any], partial: bool) -> dict[str, Any]:
    booking: dict[str, Any] = {}
    for field in ("firstname", "lastname", "additionalneeds"):
        if field in args and args[field] is not None:
            booking[field] = str(args[field])
    if "totalprice" in args and args["totalprice"] is not None:
        booking["totalprice"] = args["totalprice"]
    if "depositpaid" in args and args["depositpaid"] is not None:
        booking["depositpaid"] = bool(args["depositpaid"])
    dates: dict[str, str] = {}
    if args.get("checkin"):
        dates["checkin"] = str(args["checkin"])
    if args.get("checkout"):
        dates["checkout"] = str(args["checkout"])
    if dates:
        booking["bookingdates"] = dates
    if not partial:
        missing = [
            field
            for field in ("firstname", "lastname", "totalprice", "depositpaid")
            if field not in booking
        ]
        if "bookingdates" not in booking or "checkin" not in dates or "checkout" not in dates:
            missing.append("checkin/checkout")
        if missing:
            raise ValueError("Missing required fields: " + ", ".join(missing))
        booking.setdefault("additionalneeds", "")
    elif not booking:
        raise ValueError("Provide at least one field to update.")
    return booking


def optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def tool_result(fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        return fn()
    except Exception as err:
        log.warning("[ERROR] operation exception: %s", err)
        return {"ok": False, "error": str(err)}


def _run(name: str, args: dict[str, Any], fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    log.info("[METHOD] %s params=%s", name, preview(redact(args)))
    result = tool_result(fn)
    log_operation_failure(name, result)
    return result


def list_orders(client: BookerClient, args: dict[str, Any]) -> dict[str, Any]:
    return _run(
        "list_orders",
        args,
        lambda: client.list_bookings(
            firstname=optional_str(args.get("firstname")),
            lastname=optional_str(args.get("lastname")),
            checkin=optional_str(args.get("checkin")),
            checkout=optional_str(args.get("checkout")),
        ),
    )


def get_order(client: BookerClient, args: dict[str, Any]) -> dict[str, Any]:
    return _run("get_order", args, lambda: client.get_booking(int(args["booking_id"])))


def create_order(client: BookerClient, args: dict[str, Any]) -> dict[str, Any]:
    return _run(
        "create_order",
        args,
        lambda: client.create_booking(booking_from_args(args, partial=False)),
    )


def update_order(client: BookerClient, args: dict[str, Any]) -> dict[str, Any]:
    def _update() -> dict[str, Any]:
        booking_id = int(args["booking_id"])
        updates = {key: value for key, value in args.items() if key != "booking_id"}
        return client.patch_booking(booking_id, booking_from_args(updates, partial=True))

    return _run("update_order", args, _update)


def replace_order(client: BookerClient, args: dict[str, Any]) -> dict[str, Any]:
    def _replace() -> dict[str, Any]:
        booking_id = int(args["booking_id"])
        payload = {key: value for key, value in args.items() if key != "booking_id"}
        return client.replace_booking(booking_id, booking_from_args(payload, partial=False))

    return _run("replace_order", args, _replace)


def delete_order(client: BookerClient, args: dict[str, Any]) -> dict[str, Any]:
    return _run("delete_order", args, lambda: client.delete_booking(int(args["booking_id"])))
