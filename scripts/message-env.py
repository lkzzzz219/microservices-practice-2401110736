"""Generate missing RabbitMQ credentials in a local dotenv file."""
import argparse
from pathlib import Path
import re
import secrets

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", default=".env", choices=(".env", ".env.test"))
    args = parser.parse_args()
    path = ROOT / args.env_file
    original = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    text = original
    defaults = {
        "RABBITMQ_USERNAME": "campustrade_mq",
        "RABBITMQ_PASSWORD": secrets.token_urlsafe(24),
        "RABBITMQ_MANAGEMENT_PORT": "15674" if args.env_file == ".env.test" else "15673",
    }
    for key, default in defaults.items():
        pattern = re.compile(r"(?m)^" + re.escape(key) + r"\s*=[^\r\n]*$")
        matches = list(pattern.finditer(text))
        if len(matches) > 1:
            parser.error(f"{args.env_file} defines {key} more than once")
        if not matches:
            text = text.rstrip("\r\n") + f"\n{key}={default}\n"
            continue
        current = matches[0].group().split("=", 1)[1].strip().strip('"').strip("'")
        if not current or current.startswith("REPLACE_"):
            text = pattern.sub(lambda _: f"{key}={default}", text)
    if text != original:
        path.write_text(text.lstrip("\n"), encoding="utf-8", newline="\n")
    print(f"RabbitMQ variables ready in {args.env_file}.")


if __name__ == "__main__":
    main()
