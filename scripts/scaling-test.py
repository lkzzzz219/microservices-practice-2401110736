"""Verify one-to-two-to-one product-service scaling through the CampusTrade gateway."""

import argparse
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time
import uuid
from collections import Counter
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import ProxyHandler, Request, build_opener


ROOT = Path(__file__).resolve().parents[1]
ORIGINAL_SERVICE = "product-service"
REPLICA_SERVICE = "product-service-2"
ORIGINAL_INSTANCE = "product-a"
REPLICA_INSTANCE = "product-b"
TRANSIENT_STATUS = {500, 502, 503, 504}


class VerificationError(Exception):
    """A diagnostic message containing no credentials or response bodies."""


class GatewayUnavailable(VerificationError):
    """A connection failure that may clear during a discovery transition."""


def require_text(data, key):
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise VerificationError(f"Expected nonempty response field {key}")
    return value


class Compose:
    def __init__(self, timeout):
        self.timeout = timeout
        self.command = ["docker", "compose"]
        env_file = os.environ.get("CONFIG_ENV_FILE")
        if env_file:
            self.command += ["--env-file", env_file]

    def run(self, *args, timeout=25, announce=False):
        if announce:
            print("COMPOSE docker compose " + " ".join(args), flush=True)
        try:
            output = subprocess.run(
                self.command + list(args),
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise VerificationError(f"Compose {' '.join(args)} exceeded its time limit") from error
        if output.returncode:
            if args[0] == "ps" or not announce:
                raise VerificationError(f"Compose {' '.join(args)} exited {output.returncode}")
            # Commands use only service names. Avoid echoing arbitrary Compose diagnostics
            # that may include values from a failed substitution or broken env file.
            raise VerificationError(
                f"Compose {' '.join(args)} exited {output.returncode}. Inspect docker compose ps -a."
            )
        return output.stdout.strip()

    def stop(self, service):
        # An optional replica may not have been created on a clean checkout.
        if self.container(service, required=False) is not None:
            self.run("stop", "--timeout", "15", service, timeout=45, announce=True)

    def start(self, service):
        self.run("start", "--wait", "--wait-timeout", str(self.timeout), service,
                 timeout=self.timeout + 30, announce=True)

    def up(self, service, *, no_dependencies=False):
        args = ["up", "-d", "--no-build", "--wait", "--wait-timeout", str(self.timeout)]
        if no_dependencies:
            args.append("--no-deps")
        self.run(*args, service, timeout=self.timeout + 45, announce=True)

    def container(self, service, required=True):
        result = self.run("ps", "--all", "--no-trunc", "--quiet", service)
        ids = result.splitlines()
        if len(ids) > 1:
            raise VerificationError(f"Expected one Compose container for {service}, got {len(ids)}")
        if not ids:
            if required:
                raise VerificationError(f"Missing Compose container for {service}")
            return None
        return ids[0]

    def state(self, service, expected_id, running):
        current_id = self.container(service)
        if current_id != expected_id:
            raise VerificationError(f"{service} changed container ID during the experiment")
        # Inspect only operational fields. Full inspect output contains the container environment.
        shape = "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}|{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}"
        try:
            result = subprocess.run(
                ["docker", "inspect", "--type", "container", "--format", shape, current_id],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
            )
        except subprocess.TimeoutExpired as error:
            raise VerificationError(f"Docker inspect timed out for {service}") from error
        fields = result.stdout.strip().split("|")
        if result.returncode or len(fields) != 3:
            raise VerificationError(f"Could not inspect {service}")
        state, health, addresses = fields
        if not running:
            if state != "exited":
                raise VerificationError(f"{service} is not stopped (state={state})")
            print(f"CONTAINER {service} id={current_id} state=stopped", flush=True)
            return set()
        if state != "running" or health != "healthy" or not addresses.split():
            raise VerificationError(f"{service} is not ready (state={state}, health={health})")
        endpoints = {f"{address}:8082" for address in addresses.split()}
        print(f"CONTAINER {service} id={current_id} state=running health=healthy "
              f"endpoints={','.join(sorted(endpoints))}", flush=True)
        return endpoints


class Registry:
    def __init__(self, settings):
        self.base = f"http://127.0.0.1:{local_port(settings, 'NACOS_SERVER_PORT', '18849')}/nacos"
        self.group = settings.get("NACOS_GROUP") or "PERSONAL_GROUP"
        self.namespace = settings.get("NACOS_NAMESPACE") or "public"
        self.login_fields = {
            "username": settings.get("NACOS_USERNAME") or "nacos",
            "password": settings.get("NACOS_PASSWORD"),
        }
        if not self.login_fields["password"]:
            raise VerificationError("Missing NACOS_PASSWORD in the local environment")
        self.opener = build_opener(ProxyHandler({}))
        self.token = None

    def request(self, path, *, fields=None, timeout=5):
        headers = {"Accept": "application/json"}
        if self.token:
            headers["accessToken"] = self.token
        data = urlencode(fields).encode() if fields else None
        request = Request(self.base + path, data=data, headers=headers)
        try:
            with self.opener.open(request, timeout=timeout) as response:
                result = json.load(response)
        except HTTPError as error:
            with error:
                if error.code == 404 and fields is None:
                    return {"hosts": []}
                if error.code in TRANSIENT_STATUS:
                    raise GatewayUnavailable(f"Nacos returned HTTP {error.code}") from error
                raise VerificationError(f"Nacos returned HTTP {error.code}") from error
        except (URLError, TimeoutError, ConnectionError) as error:
            raise GatewayUnavailable("Nacos unavailable or timed out") from error

        if not isinstance(result, dict) or result.get("code", 0) not in (0, 200):
            raise VerificationError("Nacos returned an unsuccessful API result")
        return result.get("data", result)

    def wait(self, expected, timeout):
        path = "/v3/admin/ns/instance/list?" + urlencode(
            {"serviceName": ORIGINAL_SERVICE, "groupName": self.group, "namespaceId": self.namespace}
        )
        start = time.monotonic()
        deadline = start + timeout
        attempts = 0
        count = len(expected)
        observed = []
        print(f"WAIT Nacos {ORIGINAL_SERVICE} for {count} healthy instance(s) matching the Compose containers",
              flush=True)
        while time.monotonic() < deadline:
            attempts += 1
            try:
                if not self.token:
                    login = self.request("/v3/auth/user/login", fields=self.login_fields,
                                         timeout=max(0.1, min(5, deadline - time.monotonic())))
                    self.token = require_text(login, "accessToken")
                result = self.request(path, timeout=max(0.1, min(5, deadline - time.monotonic())))
            except GatewayUnavailable:
                time.sleep(min(1, max(0, deadline - time.monotonic())))
                continue
            hosts = result.get("hosts", []) if isinstance(result, dict) else result
            healthy = sorted(
                f"{host['ip']}:{host['port']}"
                for host in hosts
                if host.get("healthy") is True and host.get("enabled", True) is True
            )
            observed = healthy
            if len(healthy) == count and all(set(healthy) & endpoints for endpoints in expected):
                print(f"NACOS {ORIGINAL_SERVICE} group={self.group} namespace={self.namespace} "
                      f"healthy={count} endpoints={','.join(healthy)} "
                      f"attempts={attempts} elapsed={time.monotonic() - start:.1f}s", flush=True)
                return
            time.sleep(min(1, max(0, deadline - time.monotonic())))
        raise VerificationError(
            f"Nacos expected {count} healthy instance(s) at the Compose addresses, last observed {observed}"
        )


class Gateway:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"
        self.opener = build_opener(ProxyHandler({}))
        self.token = None

    def request(self, method, path, *, payload=None, timeout=5):
        headers = {"Accept": "application/json"}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = Request(self.base + path, data=body, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=timeout) as response:
                status = response.status
                response_headers = response.headers
                data = json.load(response)
        except HTTPError as error:
            with error:
                return error.code, error.headers, None
        except (URLError, TimeoutError, ConnectionError) as error:
            raise GatewayUnavailable(f"{method} {path}: gateway unavailable or timed out") from error
        except (ValueError, UnicodeError) as error:
            raise VerificationError(f"{method} {path}: expected JSON") from error
        if not isinstance(data, dict):
            raise VerificationError(f"{method} {path}: expected a JSON object")
        return status, response_headers, data

    def require(self, method, path, expected, **options):
        status, headers, data = self.request(method, path, **options)
        if status != expected:
            raise VerificationError(f"{method} {path}: expected HTTP {expected}, got HTTP {status}")
        return headers, data

    def login(self, password):
        _, data = self.require("POST", "/api/auth/login", 200,
                               payload={"username": "admin", "password": password}, timeout=15)
        self.token = require_text(data, "access_token")
        _, identity = self.require("GET", "/api/auth/me", 200)
        return require_text(identity, "userId")


def check_fields(actual, expected):
    for key, wanted in expected.items():
        value = actual.get(key)
        if key == "price":
            try:
                matched = Decimal(str(value)) == Decimal(str(wanted))
            except InvalidOperation:
                matched = False
        else:
            matched = value == wanted
        if not matched:
            raise VerificationError(f"Product field {key} does not match the experimental record")


def gateway_instance(headers):
    if headers.get("X-Gateway-Route") != ORIGINAL_SERVICE:
        raise VerificationError("The response lacks the gateway route marker for product-service")
    instance = headers.get("X-Instance-Id")
    if instance not in {ORIGINAL_INSTANCE, REPLICA_INSTANCE}:
        raise VerificationError("The product response lacks a recognized X-Instance-Id")
    return instance


def evidence(method, path, status, instance, record):
    subset = {key: record[key] for key in ("id", "title", "price", "status")}
    print(
        f"{method} {path} -> HTTP {status} route={ORIGINAL_SERVICE} "
        f"X-Instance-Id={instance} {json.dumps(subset, ensure_ascii=False)}",
        flush=True,
    )


def create_item(gateway, seller_id, run_id, phase, instance):
    payload = {
        "sellerId": seller_id,
        "title": f"Week12-{run_id}-{phase}",
        "description": f"CampusTrade application scaling experiment {run_id}: {phase}",
        "price": 12.50 if phase == "baseline" else 23.75,
    }
    # A failed POST may have reached the database. Never retry a write.
    headers, data = gateway.require("POST", "/api/items", 201, payload=payload, timeout=15)
    record = {"id": require_text(data, "id"), **payload, "status": "ON_SALE"}
    check_fields(data, record)
    actual_instance = gateway_instance(headers)
    if actual_instance != instance:
        raise VerificationError(f"POST /api/items expected {instance}, got {actual_instance}")
    evidence("POST", "/api/items", 201, actual_instance, record)
    return record


def wait_for_reads(gateway, record, expected_instances, timeout):
    path = "/api/items/" + quote(record["id"], safe="")
    targets = set(expected_instances)
    seen = set()
    retries = Counter()
    stable_reads = 0
    attempts = 0
    start = time.monotonic()
    if len(targets) == 1:
        print(f"WAIT {path} for three consecutive reads from {next(iter(targets))}", flush=True)
    else:
        print(f"WAIT {path} for both product-a and product-b", flush=True)
    deadline = start + timeout

    while time.monotonic() < deadline:
        attempts += 1
        try:
            status, headers, value = gateway.request(
                "GET", path, timeout=max(0.1, min(5, deadline - time.monotonic())))
        except GatewayUnavailable:
            status, headers, value = 0, None, None
        if status == 200:
            actual_instance = gateway_instance(headers)
            check_fields(value, record)
            if actual_instance in targets:
                if actual_instance not in seen:
                    evidence("GET", path, 200, actual_instance, record)
                seen.add(actual_instance)
                stable_reads += 1
                if seen == targets and (len(targets) == 2 or stable_reads == 3):
                    elapsed = time.monotonic() - start
                    retry_summary = ", ".join(f"{key} x{value}" for key, value in sorted(retries.items()))
                    print(
                        f"READ VERIFIED instances={','.join(sorted(seen))} "
                        f"attempts={attempts} elapsed={elapsed:.1f}s retries={retry_summary or 'none'}",
                        flush=True,
                    )
                    return
            else:
                stable_reads = 0
                retries[f"previous instance {actual_instance}"] += 1
        elif status == 0 or status in TRANSIENT_STATUS:
            stable_reads = 0
            retries[f"HTTP {status}" if status else "connection unavailable"] += 1
        else:
            raise VerificationError(f"GET {path}: expected HTTP 200, got HTTP {status}")
        time.sleep(min(0.5, max(0, deadline - time.monotonic())))

    raise VerificationError(
        f"GET {path}: discovery did not converge after {attempts} attempt(s) in {timeout}s. "
        f"Expected {','.join(sorted(targets))}, observed {','.join(sorted(seen)) or 'none'}, "
        f"transient responses {dict(retries)}."
    )


def verify(compose, gateway, registry, admin_password, discovery_timeout, pause):
    original_id = None
    completed = False
    run_id = uuid.uuid4().hex[:12]
    print(f"CampusTrade Week 12 scaling | gateway {gateway.base} | run {run_id}", flush=True)
    try:
        print("=== 1 BASELINE | product-a only ===", flush=True)
        compose.stop(REPLICA_SERVICE)
        compose.up("gateway-service")
        original_id = compose.container(ORIGINAL_SERVICE)
        original_endpoints = compose.state(ORIGINAL_SERVICE, original_id, running=True)
        registry.wait([original_endpoints], discovery_timeout)
        _, health = gateway.require("GET", "/actuator/health", 200)
        if health.get("status") != "UP":
            raise VerificationError("Gateway health status is not UP")
        seller_id = gateway.login(admin_password)
        # A read probe confirms routing after a previous run stopped the second instance.
        wait_for_product_route(gateway, discovery_timeout)
        baseline = create_item(gateway, seller_id, run_id, "baseline", ORIGINAL_INSTANCE)
        wait_for_reads(gateway, baseline, {ORIGINAL_INSTANCE}, discovery_timeout)

        print("=== 2 SCALE UP | product-a and product-b ===", flush=True)
        compose.up(REPLICA_SERVICE, no_dependencies=True)
        replica_id = compose.container(REPLICA_SERVICE)
        if replica_id == original_id:
            raise VerificationError("The second instance must use a different container")
        original_endpoints = compose.state(ORIGINAL_SERVICE, original_id, running=True)
        replica_endpoints = compose.state(REPLICA_SERVICE, replica_id, running=True)
        registry.wait([original_endpoints, replica_endpoints], discovery_timeout)
        wait_for_reads(gateway, baseline, {ORIGINAL_INSTANCE, REPLICA_INSTANCE}, discovery_timeout)
        if pause:
            print(f"HOLD both instances for up to {pause}s for inspection", flush=True)
            time.sleep(pause)

        print("=== 3 STOP ORIGINAL | product-b serves reads and writes ===", flush=True)
        compose.stop(ORIGINAL_SERVICE)
        compose.state(ORIGINAL_SERVICE, original_id, running=False)
        replica_endpoints = compose.state(REPLICA_SERVICE, replica_id, running=True)
        registry.wait([replica_endpoints], discovery_timeout)
        wait_for_reads(gateway, baseline, {REPLICA_INSTANCE}, discovery_timeout)
        second = create_item(gateway, seller_id, run_id, "replica-write", REPLICA_INSTANCE)
        if second["id"] == baseline["id"]:
            raise VerificationError("The second write reused the baseline item ID")
        wait_for_reads(gateway, second, {REPLICA_INSTANCE}, discovery_timeout)

        print("=== 4 RESTORE then SCALE DOWN | product-a ===", flush=True)
        compose.start(ORIGINAL_SERVICE)
        original_endpoints = compose.state(ORIGINAL_SERVICE, original_id, running=True)
        replica_endpoints = compose.state(REPLICA_SERVICE, replica_id, running=True)
        registry.wait([original_endpoints, replica_endpoints], discovery_timeout)
        wait_for_reads(gateway, second, {ORIGINAL_INSTANCE, REPLICA_INSTANCE}, discovery_timeout)
        compose.stop(REPLICA_SERVICE)
        compose.state(REPLICA_SERVICE, replica_id, running=False)
        original_endpoints = compose.state(ORIGINAL_SERVICE, original_id, running=True)
        registry.wait([original_endpoints], discovery_timeout)
        wait_for_reads(gateway, baseline, {ORIGINAL_INSTANCE}, discovery_timeout)
        wait_for_reads(gateway, second, {ORIGINAL_INSTANCE}, discovery_timeout)
        completed = True
        print(f"PASS scaling-test baseline={baseline['id']} replicaWrite={second['id']} final={ORIGINAL_INSTANCE}",
              flush=True)
    finally:
        if original_id and not completed:
            try:
                print("RECOVERY restoring the original product instance", flush=True)
                compose.start(ORIGINAL_SERVICE)
                compose.state(ORIGINAL_SERVICE, original_id, running=True)
                compose.stop(REPLICA_SERVICE)
            except VerificationError as error:
                print(f"RECOVERY incomplete: {error}", file=sys.stderr)


def wait_for_product_route(gateway, timeout):
    # A config read is available on both instances and leaves the data unchanged.
    path = "/api/items/config"
    end = time.monotonic() + timeout
    attempts = 0
    stable = 0
    while time.monotonic() < end:
        attempts += 1
        try:
            status, headers, _ = gateway.request("GET", path, timeout=max(0.1, min(5, end - time.monotonic())))
        except GatewayUnavailable:
            status, headers = 0, None
        if status == 200 and gateway_instance(headers) == ORIGINAL_INSTANCE:
            stable += 1
            if stable == 3:
                print(f"BASELINE ROUTE {ORIGINAL_INSTANCE} ready after {attempts} read(s)", flush=True)
                return
        elif status in {0, 200, *TRANSIENT_STATUS}:
            stable = 0
        else:
            raise VerificationError(f"GET {path}: unexpected HTTP {status}")
        time.sleep(min(0.5, max(0, end - time.monotonic())))
    raise VerificationError("Gateway did not settle on product-a before the baseline write")


def local_port(settings, name, default):
    port = settings.get(name) or default
    if not port.isascii() or not port.isdecimal() or len(port) > 5 or not 1 <= int(port) <= 65535:
        raise VerificationError(f"{name} must be a number between 1 and 65535")
    return port


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose-timeout", type=int, default=180, help="seconds per Compose readiness wait")
    parser.add_argument("--discovery-timeout", type=int, default=120, help="seconds per gateway read check")
    parser.add_argument("--hold-dual", type=int, default=0, metavar="SECONDS",
                        help="leave both verified instances up briefly for a screenshot (0-300)")
    args = parser.parse_args()
    if args.compose_timeout < 1 or args.discovery_timeout < 1 or not 0 <= args.hold_dual <= 300:
        parser.error("timeouts must be positive and --hold-dual must be between 0 and 300")
    settings = runpy.run_path(str(ROOT / "scripts/config-admin.py"))["environment"]()
    port = local_port(settings, "GATEWAY_PORT", "8080")
    password = settings.get("AUTH_ADMIN_PASSWORD")
    if not password:
        raise VerificationError("Missing AUTH_ADMIN_PASSWORD in the local environment")
    verify(Compose(args.compose_timeout), Gateway(port), Registry(settings), password,
           args.discovery_timeout, args.hold_dual)


if __name__ == "__main__":
    try:
        main()
    except VerificationError as error:
        print(f"FAIL scaling-test: {error}", file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError) as error:
        print(f"FAIL scaling-test: local configuration or runtime error ({type(error).__name__})",
              file=sys.stderr)
        sys.exit(1)
