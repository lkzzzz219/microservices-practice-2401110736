"""Real Nacos + authenticated gateway validation; restore edited documents on exit."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
import uuid
import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("config_admin", ROOT / "scripts/config-admin.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
PATHS = {"user-service": "/api/users/config", "product-service": "/api/items/config",
         "order-service": "/api/orders/config", "gateway-service": "/api/config"}


class Verification:
    def __init__(self, profile):
        self.admin = module.ConfigAdmin()
        self.profile = profile
        self.base = self.admin.cfg.get("GATEWAY_URL", "http://127.0.0.1:" + self.admin.cfg.get("GATEWAY_PORT", "8080"))
        self.saved = {}
        self.origins = {}
        self.user = self.manager = None

    def request(self, method, path, body=None, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(self.base + path, method=method, headers=headers,
                data=json.dumps(body).encode() if body is not None else None)
        try:
            response = urllib.request.urlopen(request, timeout=15)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            raw = response.read().decode()
            return response.status, json.loads(raw) if raw else None

    @staticmethod
    def check(actual, expected, label):
        if actual != expected:
            raise AssertionError(f"{label}: expected {expected}, got {actual}")

    def login(self, name, password_key):
        status, data = self.request("POST", "/api/auth/login", {
            "username": name, "password": self.admin.cfg[password_key]})
        self.check(status, 200, "login " + name)
        return data["access_token"]

    def data_id(self, service, profile=None):
        return service + "-" + (profile or self.profile) + ".yaml"

    def edit(self, service, *, notice=None, accepting=None, profile=None):
        data_id = self.data_id(service, profile)
        if data_id not in self.saved:
            self.saved[data_id] = self.admin.read(data_id)
        document = yaml.safe_load(self.saved[data_id])
        if not isinstance(document, dict):
            raise AssertionError("Configuration must be a YAML mapping")
        values = document.setdefault("campustrade", {})
        if notice is not None:
            values["notice"] = notice
        if accepting is not None:
            values["accepting-orders"] = accepting
        self.admin.publish(data_id, yaml.safe_dump(document, allow_unicode=True, sort_keys=False))
        print(f"PUBLISH {data_id} / {self.admin.group}" +
              (f" accepting-orders={accepting}" if accepting is not None else ""), flush=True)

    def wait(self, service, predicate, *, stable=True):
        deadline = time.monotonic() + 90
        samples = {}
        # product-service has two instances; both must apply configuration.
        wanted = 2 if service == "product-service" else 1
        while time.monotonic() < deadline:
            status, data = self.request("GET", PATHS[service], token=self.manager)
            if status == 200:
                self.check(data["profile"], self.profile, "active profile")
                self.check(data["dataId"], self.data_id(service), "Data ID")
                self.check(data["group"], self.admin.group, "Group")
                self.check(data["environment"], self.profile, "remote environment marker")
                if stable and service in self.origins:
                    original = self.origins[service].get(data["instance"])
                    if original is None:
                        raise AssertionError("Unexpected service instance during verification")
                    self.check(data["startupId"], original["startupId"], "same process startupId")
                    self.check(data["startedAt"], original["startedAt"], "same process startedAt")
                if predicate(data):
                    samples[data["instance"]] = data
                    if len(samples) == wanted:
                        return samples
            time.sleep(.5)
        raise AssertionError("Timed out waiting for applied config: " + service)

    def show(self, samples):
        for data in samples.values():
            print("READ " + json.dumps(data, ensure_ascii=False, sort_keys=True), flush=True)

    def main(self):
        self.admin.login()
        self.manager = self.login("admin", "AUTH_ADMIN_PASSWORD")
        self.user = self.login("student", "AUTH_USER_PASSWORD")
        for service in PATHS:
            status, _ = self.request("GET", PATHS[service])
            self.check(status, 401, "config without JWT")
            status, _ = self.request("GET", PATHS[service], token=self.user)
            self.check(status, 403, "config with USER role")
            samples = self.wait(service, lambda d: True, stable=False)
            self.origins[service] = samples
            self.show(samples)
        print("PASS configuration endpoints require ADMIN and expose only whitelisted values", flush=True)
        marker = "config-test-" + uuid.uuid4().hex[:10]
        for service in PATHS:
            self.edit(service, notice=marker)
        for service in PATHS:
            self.show(self.wait(service, lambda d: d["notice"] == marker))
        print("PASS all four services (including both product instances) read new Nacos values without restart", flush=True)

        other = "test" if self.profile == "dev" else "dev"
        self.edit("order-service", notice="isolated-" + marker, profile=other)
        time.sleep(3)
        self.show(self.wait("order-service", lambda d: d["notice"] == marker))
        print(f"PASS changing {other} Data ID did not change {self.profile} service", flush=True)

        self.edit("order-service", notice=marker, accepting=True)
        self.wait("order-service", lambda d: d["notice"] == marker and d["acceptingOrders"] is True)
        status, buyer = self.request("GET", "/api/auth/me", token=self.user)
        self.check(status, 200, "buyer identity")
        status, seller = self.request("GET", "/api/auth/me", token=self.manager)
        self.check(status, 200, "seller identity")
        status, item = self.request("POST", "/api/items", {"sellerId": seller["userId"],
                "title": marker, "description": "Nacos Config verification", "price": 12.50}, self.manager)
        self.check(status, 201, "publish valid item")
        orders_path = "/api/orders?buyerId=" + buyer["userId"]
        status, before = self.request("GET", orders_path, token=self.user)
        self.check(status, 200, "orders before switch")
        self.edit("order-service", notice=marker, accepting=False)
        self.show(self.wait("order-service", lambda d: d["acceptingOrders"] is False))
        body = {"buyerId": buyer["userId"], "itemId": item["id"]}
        status, result = self.request("POST", "/api/orders", body, self.user)
        self.check(status, 503, "disabled orders")
        if "disabled by configuration" not in result.get("detail", ""):
            raise AssertionError("503 did not originate from the configuration switch")
        status, unchanged = self.request("GET", orders_path, token=self.user)
        self.check(status, 200, "orders while disabled")
        self.check(len(unchanged), len(before), "no local write while disabled")
        status, available = self.request("GET", "/api/items/" + item["id"], token=self.user)
        self.check(status, 200, "item while disabled")
        self.check(available["status"], "ON_SALE", "no remote reservation while disabled")
        print(f"POST /api/orders -> HTTP 503 {json.dumps(result)}", flush=True)
        print(f"PASS disabled: order count {len(before)} -> {len(unchanged)}; product remains ON_SALE", flush=True)

        self.edit("order-service", notice=marker, accepting=True)
        self.show(self.wait("order-service", lambda d: d["acceptingOrders"] is True))
        status, order = self.request("POST", "/api/orders", body, self.user)
        self.check(status, 201, "orders re-enabled")
        status, after = self.request("GET", orders_path, token=self.user)
        self.check(status, 200, "orders after recovery")
        self.check(len(after), len(before) + 1, "successful local write")
        print(f"POST /api/orders -> HTTP 201 {json.dumps(order)}", flush=True)
        print(f"PASS enabled: order count {len(before)} -> {len(after)}; same service startupId", flush=True)
        # Leave demo product available again through the regular cancellation workflow.
        status, _ = self.request("POST", "/api/orders/" + order["id"] + "/cancel", {}, self.user)
        self.check(status, 200, "cancel verification order")

    def restore(self):
        failed = []
        for data_id, content in self.saved.items():
            try:
                self.admin.publish(data_id, content)
                print("RESTORED " + data_id, flush=True)
            except Exception:
                failed.append(data_id)
        for service in PATHS:
            data_id = self.data_id(service)
            if data_id in self.saved and data_id not in failed:
                original = yaml.safe_load(self.saved[data_id])["campustrade"]
                try:
                    self.wait(service, lambda d: d["notice"] == original["notice"] and
                              d["acceptingOrders"] == original.get("accepting-orders", True))
                except Exception:
                    failed.append(data_id)
        if failed:
            raise AssertionError("Restore failed: " + ", ".join(failed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=module.PROFILES, default="dev")
    args = parser.parse_args()
    verification = Verification(args.profile)
    try:
        verification.main()
    finally:
        verification.restore()
    print("PASS config-test: initial load, four-service refresh, environment isolation, business switch and restore", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("FAIL config-test: " + type(error).__name__ + ": " + str(error), file=sys.stderr)
        sys.exit(1)
