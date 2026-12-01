"""Create an order through the local gateway and verify its asynchronous notification."""

import argparse
import json
from pathlib import Path
import runpy
import sys
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener


class VerificationError(Exception):
    """A failure message that is safe to include in verification output."""


class Gateway:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"
        self.opener = build_opener(ProxyHandler({}))

    def request(self, method, path, *, payload=None, token=None, timeout=15):
        headers = {"Accept": "application/json"}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        request = Request(self.base + path, data=body, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=timeout) as response:
                status = response.status
                result = json.load(response)
        except HTTPError as error:
            with error:
                return error.code, None
        except (URLError, TimeoutError) as error:
            raise VerificationError(f"{method} {path}: local gateway unavailable or timed out") from error
        except (ValueError, UnicodeError) as error:
            raise VerificationError(f"{method} {path}: expected a JSON response") from error
        if not isinstance(result, dict):
            raise VerificationError(f"{method} {path}: expected a JSON object")
        return status, result

    def require(self, method, path, expected, **options):
        status, data = self.request(method, path, **options)
        if status != expected:
            raise VerificationError(f"{method} {path}: expected HTTP {expected}, got HTTP {status}")
        return data

    def login(self, username, password):
        data = self.require("POST", "/api/auth/login", 200,
                            payload={"username": username, "password": password})
        token = required_text(data, "access_token")
        identity = self.require("GET", "/api/auth/me", 200, token=token)
        return token, required_text(identity, "userId")


def required_text(data, field):
    value = data.get(field)
    if not isinstance(value, str) or not value:
        raise VerificationError(f"Missing or invalid response field {field}")
    return value


def wait_notification(gateway, order_path, order_id, buyer_id, token, timeout):
    path = order_path + "/notification"
    deadline = time.monotonic() + timeout
    attempts = 0
    while (remaining := deadline - time.monotonic()) > 0:
        attempts += 1
        status, data = gateway.request("GET", path, token=token, timeout=min(5, remaining))
        if status == 200:
            notification = {field: required_text(data, field)
                            for field in ("eventId", "orderId", "buyerId", "type")}
            if (notification["orderId"], notification["buyerId"], notification["type"]) != (
                    order_id, buyer_id, "ORDER_CREATED"):
                raise VerificationError("Notification does not match the newly created order and buyer")
            print(f"GET {path} -> HTTP 200 ({attempts} poll(s))", flush=True)
            print(f"CONSUMED {json.dumps(notification, ensure_ascii=False)}", flush=True)
            return
        if status != 404:
            raise VerificationError(f"GET {path}: unexpected HTTP {status}")
        if attempts == 1:
            print(f"GET {path} -> HTTP 404, waiting for asynchronous delivery", flush=True)
        time.sleep(min(.5, max(0, deadline - time.monotonic())))
    raise VerificationError(f"GET {path}: notification still missing after {timeout}s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=int, default=45, help="seconds to wait for notification (default 45)")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    # Reuse the repository's .env parser, including CONFIG_ENV_FILE and process overrides.
    config_admin = Path(__file__).resolve().with_name("config-admin.py")
    settings = runpy.run_path(str(config_admin))["environment"]()
    port = settings.get("GATEWAY_PORT", "8080")
    if not port.isascii() or not port.isdecimal() or len(port) > 5 or not 1 <= int(port) <= 65535:
        raise VerificationError("GATEWAY_PORT must be a number between 1 and 65535")
    required = ("AUTH_USER_PASSWORD", "AUTH_ADMIN_PASSWORD")
    if any(not settings.get(name) for name in required):
        raise VerificationError("Missing AUTH_USER_PASSWORD or AUTH_ADMIN_PASSWORD in the local environment")

    gateway = Gateway(port)
    print(f"CampusTrade Week 11 RabbitMQ verification | gateway {gateway.base}", flush=True)
    health = gateway.require("GET", "/actuator/health", 200)
    if health.get("status") != "UP":
        raise VerificationError("Gateway health status is not UP")
    buyer_token, buyer_id = gateway.login("student", settings["AUTH_USER_PASSWORD"])
    seller_token, seller_id = gateway.login("admin", settings["AUTH_ADMIN_PASSWORD"])
    if buyer_id == seller_id:
        raise VerificationError("Demo buyer and seller must be different users")

    item = gateway.require("POST", "/api/items", 201, token=seller_token, payload={
        "sellerId": seller_id,
        "title": "RabbitMQ verification " + uuid.uuid4().hex[:12],
        "description": "Week 11 asynchronous notification verification",
        "price": 12.50,
    })
    item_id = required_text(item, "id")
    order = gateway.require("POST", "/api/orders", 201, token=buyer_token,
                            payload={"buyerId": buyer_id, "itemId": item_id})
    order_id = required_text(order, "id")
    if (order.get("status"), order.get("buyerId"), order.get("itemId")) != ("CREATED", buyer_id, item_id):
        raise VerificationError("Order creation returned an unexpected status, buyer, or item")
    print(f"POST /api/orders -> HTTP 201 orderId={order_id} status=CREATED", flush=True)

    order_path = "/api/orders/" + quote(order_id, safe="")
    wait_notification(gateway, order_path, order_id, buyer_id, buyer_token, args.timeout)
    cancelled = gateway.require("POST", order_path + "/cancel", 200, token=buyer_token)
    if cancelled.get("status") != "CANCELLED":
        raise VerificationError("Demo order cancellation did not release the order")
    print(f"POST {order_path}/cancel -> HTTP 200 status=CANCELLED", flush=True)
    print("PASS message-test: the notification from user-service matches the order from order-service", flush=True)


if __name__ == "__main__":
    try:
        main()
    except VerificationError as error:
        print(f"FAIL message-test: {error}", file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError) as error:
        print(f"FAIL message-test: local configuration or network error ({type(error).__name__})", file=sys.stderr)
        sys.exit(1)
