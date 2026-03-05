"""
notion_client.py
All interactions with the Notion API.
"""

import logging
import requests
from typing import Any

from utils.config import (
    NOTION_TOKEN,
    NOTION_DATABASE_ID,
    NOTION_API_VERSION,
    NOTION_API_BASE,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def _headers() -> dict:
    return {
        "Authorization": f"Bearer {NOTION_TOKEN}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_API_VERSION,
    }


# ---------------------------------------------------------------------------
# Database queries
# ---------------------------------------------------------------------------

def get_posts_by_status(status: str) -> list[dict]:
    """Return all pages in the database whose 'status' select equals *status*."""
    return _query_database(
        {
            "filter": {
                "property": "status",
                "select": {"equals": status},
            }
        }
    )


def get_posts_by_statuses(statuses: list[str]) -> list[dict]:
    """Return all pages whose 'status' select is one of *statuses*."""
    if len(statuses) == 1:
        return get_posts_by_status(statuses[0])

    return _query_database(
        {
            "filter": {
                "or": [
                    {"property": "status", "select": {"equals": s}}
                    for s in statuses
                ]
            }
        }
    )


def _query_database(payload: dict) -> list[dict]:
    """Paginate through all results for a database query."""
    url = f"{NOTION_API_BASE}/databases/{NOTION_DATABASE_ID}/query"
    results: list[dict] = []

    while True:
        response = requests.post(url, headers=_headers(), json=payload, timeout=30)
        response.raise_for_status()
        data = response.json()
        results.extend(data.get("results", []))

        if not data.get("has_more"):
            break
        payload["start_cursor"] = data["next_cursor"]

    return results


# ---------------------------------------------------------------------------
# Property extractors
# ---------------------------------------------------------------------------

def _rich_text(prop: dict | None) -> str:
    """Concatenate plain text from a rich_text property."""
    if not prop or not prop.get("rich_text"):
        return ""
    return "".join(rt["plain_text"] for rt in prop["rich_text"])


def _title(prop: dict | None) -> str:
    if not prop or not prop.get("title"):
        return ""
    return "".join(t["plain_text"] for t in prop["title"])


def _select(prop: dict | None) -> str | None:
    if not prop or not prop.get("select"):
        return None
    return prop["select"]["name"]


def _date(prop: dict | None) -> str | None:
    if not prop or not prop.get("date"):
        return None
    return prop["date"]["start"]


def _files(prop: dict | None) -> list[str]:
    """Return a list of file URLs from a files property.

    Notion files can be either hosted ('file' type with a signed temporary URL)
    or external ('external' type with a permanent URL).
    """
    if not prop or not prop.get("files"):
        return []
    urls = []
    for f in prop["files"]:
        if f["type"] == "file":
            urls.append(f["file"]["url"])
        elif f["type"] == "external":
            urls.append(f["external"]["url"])
    return urls


def _url(prop: dict | None) -> str | None:
    if not prop or not prop.get("url"):
        return None
    return prop["url"]


def extract_post_properties(page: dict) -> dict[str, Any]:
    """Extract all relevant properties from a raw Notion page object."""
    p = page["properties"]
    return {
        "page_id": page["id"],
        # Core
        "name": _title(p.get("name")),
        "status": _select(p.get("status")),
        "category": _select(p.get("category")),
        "publication_date": _date(p.get("publication_date")),
        "social_media_date": _date(p.get("social_media_date")),
        # Content
        "blog_content": _rich_text(p.get("blog_content")),
        "excerpt": _rich_text(p.get("excerpt")),
        # SEO
        "meta_title": _rich_text(p.get("meta_title")),
        "meta_description": _rich_text(p.get("meta_description")),
        # Images
        "featured_image_urls": _files(p.get("featured_image")),
        "blog_image_urls": _files(p.get("blog_image")),
        "social_image_urls": _files(p.get("social_image")),
        # Social captions (for future Script 3)
        "linkedin_caption": _rich_text(p.get("linkedin_caption")),
        "facebook_caption": _rich_text(p.get("facebook_caption")),
        "google_caption": _rich_text(p.get("google_caption")),
        # WordPress back-refs
        "wp_post_id": _rich_text(p.get("wp_post_id")),
        "wp_post_url": _url(p.get("wp_post_url")),
    }


# ---------------------------------------------------------------------------
# Page updates
# ---------------------------------------------------------------------------

def update_page_after_wp_publish(
    page_id: str, wp_post_id: int | str, wp_post_url: str
) -> dict:
    """Update Notion after a WordPress post is created.

    Sets:
      - status  -> "WP Draft"
      - wp_post_id -> the WordPress post ID (as text)
      - wp_post_url -> the WordPress post URL
    """
    payload = {
        "properties": {
            "status": {"select": {"name": "WP Draft"}},
            "wp_post_id": {
                "rich_text": [{"text": {"content": str(wp_post_id)}}]
            },
            "wp_post_url": {"url": wp_post_url},
        }
    }
    return _patch_page(page_id, payload)


def update_page_status(page_id: str, status: str) -> dict:
    """Update just the status select on a Notion page."""
    payload = {
        "properties": {
            "status": {"select": {"name": status}},
        }
    }
    return _patch_page(page_id, payload)


def _patch_page(page_id: str, payload: dict) -> dict:
    url = f"{NOTION_API_BASE}/pages/{page_id}"
    response = requests.patch(url, headers=_headers(), json=payload, timeout=30)
    response.raise_for_status()
    return response.json()
