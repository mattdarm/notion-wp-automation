"""
wordpress_client.py
All interactions with the WordPress REST API.
"""

import logging
import mimetypes
import os
from typing import Any

import requests
from requests.auth import HTTPBasicAuth

from utils.config import WP_URL, WP_USER, WP_APP_PASSWORD, DEFAULT_POST_TIME

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

def _auth() -> HTTPBasicAuth:
    return HTTPBasicAuth(WP_USER, WP_APP_PASSWORD)


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

def get_categories() -> dict[str, int]:
    """Fetch all WordPress categories. Returns {lowercase_name: id}."""
    url = f"{WP_URL}/wp-json/wp/v2/categories"
    params: dict = {"per_page": 100}
    categories: list[dict] = []

    response = requests.get(url, params=params, auth=_auth(), timeout=30)
    response.raise_for_status()
    categories.extend(response.json())

    total_pages = int(response.headers.get("X-WP-TotalPages", 1))
    for page in range(2, total_pages + 1):
        params["page"] = page
        resp = requests.get(url, params=params, auth=_auth(), timeout=30)
        resp.raise_for_status()
        categories.extend(resp.json())

    return {cat["name"].lower(): cat["id"] for cat in categories}


def get_or_create_category(
    category_name: str, existing_categories: dict[str, int]
) -> int | None:
    """Return the WordPress category ID for *category_name*.

    Creates the category if it doesn't already exist, and updates
    *existing_categories* in-place so subsequent look-ups are fast.
    """
    key = category_name.lower()
    if key in existing_categories:
        return existing_categories[key]

    # Partial match (e.g. "AI" matches "ai")
    for wp_name, wp_id in existing_categories.items():
        if key in wp_name or wp_name in key:
            logger.info(
                f"Category partial match: '{category_name}' -> '{wp_name}' (ID: {wp_id})"
            )
            return wp_id

    # Create the category
    logger.info(f"Category '{category_name}' not found in WordPress — creating it.")
    resp = requests.post(
        f"{WP_URL}/wp-json/wp/v2/categories",
        json={"name": category_name},
        auth=_auth(),
        timeout=30,
    )
    if resp.status_code == 201:
        data = resp.json()
        existing_categories[key] = data["id"]
        logger.info(f"Created category '{category_name}' with ID {data['id']}.")
        return data["id"]

    logger.warning(f"Could not create category '{category_name}': {resp.text}")
    return None


# ---------------------------------------------------------------------------
# SEO plugin detection
# ---------------------------------------------------------------------------

def detect_seo_plugin() -> str:
    """Detect the active SEO plugin by inspecting the WP REST API namespace list.

    Returns one of: "yoast", "rankmath", "unknown".
    """
    try:
        resp = requests.get(f"{WP_URL}/wp-json", auth=_auth(), timeout=30)
        resp.raise_for_status()
        namespaces: list[str] = resp.json().get("namespaces", [])

        if any("yoast" in ns.lower() for ns in namespaces):
            logger.info("SEO plugin detected: Yoast SEO")
            return "yoast"
        if any("rankmath" in ns.lower() or "rank-math" in ns.lower() for ns in namespaces):
            logger.info("SEO plugin detected: RankMath")
            return "rankmath"

        logger.warning(
            "Could not detect SEO plugin from namespaces. "
            "Will attempt to set meta keys for both Yoast and RankMath."
        )
        return "unknown"
    except Exception as exc:
        logger.warning(f"SEO plugin detection failed: {exc}")
        return "unknown"


def build_seo_meta(
    seo_plugin: str, meta_title: str, meta_description: str
) -> dict[str, str]:
    """Return a meta dict for inclusion in the WP post payload.

    Includes keys for Yoast, RankMath, or both depending on *seo_plugin*.
    """
    meta: dict[str, str] = {}
    if not meta_title and not meta_description:
        return meta

    if seo_plugin in ("yoast", "unknown"):
        if meta_title:
            meta["_yoast_wpseo_title"] = meta_title
        if meta_description:
            meta["_yoast_wpseo_metadesc"] = meta_description

    if seo_plugin in ("rankmath", "unknown"):
        if meta_title:
            meta["rank_math_title"] = meta_title
        if meta_description:
            meta["rank_math_description"] = meta_description

    return meta


# ---------------------------------------------------------------------------
# Date formatting
# ---------------------------------------------------------------------------

def format_date_for_wp(date_str: str | None) -> str | None:
    """Convert a Notion date string to the format WordPress expects.

    WordPress interprets the `date` field as the site's local timezone,
    so no timezone conversion is needed — just strip timezone offset/ms.

    Notion can return:
      "2026-02-24"                       -> "2026-02-24T09:00:00"
      "2026-02-24T09:00:00.000+00:00"   -> "2026-02-24T09:00:00"
    """
    if not date_str:
        return None

    if "T" in date_str:
        # Strip timezone offset and milliseconds
        dt = date_str.split("+")[0].split("Z")[0]
        if "." in dt:
            dt = dt.split(".")[0]
        return dt

    # Date only — append default publish time
    return f"{date_str}T{DEFAULT_POST_TIME}"


# ---------------------------------------------------------------------------
# Posts
# ---------------------------------------------------------------------------

def create_post(
    title: str,
    content: str,
    status: str = "draft",
    excerpt: str = "",
    date: str | None = None,
    category_ids: list[int] | None = None,
    meta: dict | None = None,
) -> dict:
    """Create a WordPress post and return the API response."""
    payload: dict[str, Any] = {
        "title": title,
        "content": content,
        "status": status,
        "excerpt": excerpt,
    }
    if date:
        payload["date"] = date
    if category_ids:
        payload["categories"] = category_ids
    if meta:
        payload["meta"] = meta

    resp = requests.post(
        f"{WP_URL}/wp-json/wp/v2/posts",
        json=payload,
        auth=_auth(),
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()


def update_post(post_id: int, data: dict) -> dict:
    """Partially update a WordPress post."""
    resp = requests.post(
        f"{WP_URL}/wp-json/wp/v2/posts/{post_id}",
        json=data,
        auth=_auth(),
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def get_post(post_id: int) -> dict:
    """Fetch a single WordPress post by ID."""
    resp = requests.get(
        f"{WP_URL}/wp-json/wp/v2/posts/{post_id}",
        auth=_auth(),
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# Media
# ---------------------------------------------------------------------------

def upload_media(image_url: str, filename: str | None = None) -> dict:
    """Download an image from *image_url* and upload it to the WP Media Library.

    Returns the media item API response (contains 'id', 'source_url', etc.).
    """
    # Download
    img_resp = requests.get(image_url, stream=True, timeout=60)
    img_resp.raise_for_status()

    content_type = img_resp.headers.get("Content-Type", "image/jpeg").split(";")[0].strip()

    if not filename:
        # Derive filename from the URL path (ignore query string)
        url_path = image_url.split("?")[0]
        filename = os.path.basename(url_path) or "image"
        if not os.path.splitext(filename)[1]:
            ext = mimetypes.guess_extension(content_type) or ".jpg"
            filename += ext

    # Upload to WordPress
    resp = requests.post(
        f"{WP_URL}/wp-json/wp/v2/media",
        data=img_resp.content,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Type": content_type,
        },
        auth=_auth(),
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()


def set_featured_image(post_id: int, media_id: int) -> dict:
    """Attach a media item as the featured image on a post."""
    return update_post(post_id, {"featured_media": media_id})
