"""Nacos v3 configuration setup. Credentials and login tokens never enter output."""
from pathlib import Path
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ("user-service", "product-service", "order-service", "gateway-service")
PROFILES = ("dev", "test", "prod")


def environment():
    values = {}
    source = ROOT / os.environ.get("CONFIG_ENV_FILE", ".env")
    if source.exists():
        for line in source.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    values.update(os.environ)
    return values


class ConfigAdmin:
    def __init__(self):
        self.cfg = environment()
        self.group = self.cfg.get("NACOS_CONFIG_GROUP", "PERSONAL_CONFIG")
        self.namespace = self.cfg.get("NACOS_NAMESPACE") or "public"
        self.base = "http://127.0.0.1:" + self.cfg.get("NACOS_SERVER_PORT", "18849") + "/nacos"
        self.token = None

    def request(self, path, form=None):
        headers = {"accessToken": self.token} if self.token else {}
        request = urllib.request.Request(self.base + path, headers=headers,
                data=urllib.parse.urlencode(form).encode() if form is not None else None)
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.load(response)
        if result.get("code", 0) not in (0, 200):
            raise RuntimeError("Nacos rejected operation, code=" + str(result.get("code")))
        return result.get("data", result)

    def login(self):
        result = self.request("/v3/auth/user/login", {
            "username": self.cfg.get("NACOS_USERNAME", "nacos"), "password": self.cfg["NACOS_PASSWORD"]})
        self.token = result["accessToken"]

    def fields(self, data_id):
        return {"namespaceId": self.namespace, "groupName": self.group, "dataId": data_id}

    def read(self, data_id):
        result = self.request("/v3/admin/cs/config?" + urllib.parse.urlencode(self.fields(data_id)))
        return result["content"]

    def publish(self, data_id, content):
        result = self.request("/v3/admin/cs/config", {
            **self.fields(data_id), "type": "yaml", "content": content})
        if result is not True:
            raise RuntimeError("Nacos publish not acknowledged")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("init", "list"))
    parser.add_argument("--force", action="store_true", help="Replace existing configurations with examples")
    args = parser.parse_args()
    admin = ConfigAdmin()
    admin.login()
    for profile in PROFILES:
        for service in SERVICES:
            data_id = service + "-" + profile + ".yaml"
            if args.command == "init":
                exists = True
                try:
                    admin.read(data_id)
                except urllib.error.HTTPError as error:
                    if error.code != 404:
                        raise
                    exists = False
                except RuntimeError as error:
                    # Nacos v3 uses CONFIG_NOT_FOUND code 30004 in a JSON response.
                    if "30004" not in str(error):
                        raise
                    exists = False
                if not exists or args.force:
                    content = (ROOT / "config/nacos" / profile / data_id).read_text(encoding="utf-8")
                    admin.publish(data_id, content)
                print(("PUBLISHED" if not exists or args.force else "PRESERVED") +
                      f" {data_id} / {admin.group} / {admin.namespace}")
            else:
                admin.read(data_id)
                print(f"FOUND {data_id} / {admin.group} / {admin.namespace}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Never dump Nacos response payloads, request forms or local environment.
        print("FAIL config administration: " + type(error).__name__ + ": " + str(error), file=sys.stderr)
        sys.exit(1)
