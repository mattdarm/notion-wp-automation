"""
config.py
Loads credentials and configuration from .env file.
"""

import os
from dotenv import load_dotenv

load_dotenv()

NOTION_TOKEN: str = os.getenv("NOTION_TOKEN", "")
NOTION_DATABASE_ID: str = os.getenv("NOTION_DATABASE_ID", "")
WP_URL: str = os.getenv("WP_URL", "").rstrip("/")
WP_USER: str = os.getenv("WP_USER", "")
WP_APP_PASSWORD: str = os.getenv("WP_APP_PASSWORD", "")

NOTION_API_VERSION = "2022-06-28"
NOTION_API_BASE = "https://api.notion.com/v1"

# Default publish time when Notion only has a date (no time component).
# WordPress interprets the `date` field as the site's configured local timezone.
DEFAULT_POST_TIME = "09:00:00"


def validate_config() -> None:
    """Raise ValueError if any required environment variable is missing."""
    required = {
        "NOTION_TOKEN": NOTION_TOKEN,
        "NOTION_DATABASE_ID": NOTION_DATABASE_ID,
        "WP_URL": WP_URL,
        "WP_USER": WP_USER,
        "WP_APP_PASSWORD": WP_APP_PASSWORD,
    }
    missing = [k for k, v in required.items() if not v]
    if missing:
        raise ValueError(
            f"Missing required environment variables: {', '.join(missing)}\n"
            "Copy .env.example to .env and fill in your credentials."
        )
