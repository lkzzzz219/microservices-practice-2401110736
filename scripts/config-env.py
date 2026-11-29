"""Prepare private Week10 values for a NEW deployment; preserve existing values."""
import base64
import importlib.util
from pathlib import Path
import re
import secrets

ROOT = Path(__file__).resolve().parents[1]


def main():
    path = ROOT / ".env"
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    values = {}
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    defaults = {"NACOS_AUTH_TOKEN": base64.b64encode(secrets.token_bytes(48)).decode(),
        "NACOS_AUTH_IDENTITY_KEY": "campustrade-identity",
        "NACOS_AUTH_IDENTITY_VALUE": secrets.token_hex(24),
        "NACOS_USERNAME": "nacos", "NACOS_PASSWORD": secrets.token_urlsafe(24),
        "NACOS_GROUP": "PERSONAL_GROUP", "NACOS_CONFIG_GROUP": "PERSONAL_CONFIG",
        "NACOS_NAMESPACE": "", "NACOS_CONSOLE_PORT": "18080",
        "NACOS_SERVER_PORT": "18849", "NACOS_GRPC_PORT": "19849",
        "GATEWAY_PORT": "8080", "APP_PROFILE": "dev"}
    for prefix in ("USERS", "PRODUCTS", "ORDERS"):
        for suffix in ("DB_PASSWORD", "ROOT_PASSWORD"):
            defaults[prefix + "_" + suffix] = secrets.token_urlsafe(24)
    for key, value in defaults.items():
        if key not in values:
            text += "\n" + key + "=" + value
        elif "REPLACE_" in values[key] or "choose-a-" in values[key]:
            text = re.sub(r"(?m)^" + re.escape(key) + r"\s*=.*$", key + "=" + value, text)
    path.write_text(text.rstrip() + "\n", encoding="utf-8", newline="\n")
    spec = importlib.util.spec_from_file_location("auth_env", ROOT / "scripts/auth-env.py")
    auth = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(auth)
    auth.main()
    print("PASS private configuration prepared in ignored .env; existing valid values preserved.")


if __name__ == "__main__":
    main()
