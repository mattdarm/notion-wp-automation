#!/usr/bin/env python3
"""
wp_status_sync.py

Script 2: Sync WordPress post status back into Notion.

Finds Notion posts with status "WP Draft" or "WP Scheduled", checks their
actual status in WordPress, and updates Notion accordingly:

  WordPress status  ->  Notion status
  ────────────────────────────────────
  future            ->  WP Scheduled
  publish           ->  WP Published
  draft             ->  (no change)

Usage:
    python wp_status_sync.py              # Sync all relevant posts
    python wp_status_sync.py --dry-run    # Preview without making changes
    python wp_status_sync.py --single     # Process only the first post found
"""

import argparse
import logging
import sys
import traceback

from utils.config import validate_config
from utils.notion_client import (
    get_posts_by_statuses,
    extract_post_properties,
    update_page_status,
)
from utils.wordpress_client import get_post

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

# WordPress status value -> desired Notion status
WP_TO_NOTION: dict[str, str] = {
    "future": "WP Scheduled",
    "publish": "WP Published",
}


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync WordPress post status back to Notion"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would happen without making any changes",
    )
    parser.add_argument(
        "--single",
        action="store_true",
        help="Process only the first post found (for testing)",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Core processing
# ---------------------------------------------------------------------------

def _sync_post(props: dict, dry_run: bool) -> None:
    """Check one post's WordPress status and update Notion if needed."""
    title = props["name"]
    page_id = props["page_id"]
    wp_post_id_str = props["wp_post_id"]
    current_notion_status = props["status"]

    logger.info(f"  Title            : {title!r}")
    logger.info(f"  Notion status    : {current_notion_status}")
    logger.info(f"  WP post ID       : {wp_post_id_str or '(not set)'}")

    if not wp_post_id_str:
        logger.warning("  SKIP — wp_post_id is not set on this Notion page.")
        return

    # Fetch post from WordPress
    try:
        wp_post_id = int(wp_post_id_str)
    except ValueError:
        logger.error(f"  SKIP — wp_post_id '{wp_post_id_str}' is not a valid integer.")
        return

    try:
        wp_post = get_post(wp_post_id)
    except Exception as exc:
        logger.error(f"  Could not fetch WP post {wp_post_id}: {exc}")
        return

    wp_status = wp_post.get("status", "unknown")
    logger.info(f"  WordPress status : {wp_status}")

    new_notion_status = WP_TO_NOTION.get(wp_status)

    if not new_notion_status:
        logger.info(
            f"  No Notion update needed for WordPress status '{wp_status}'. Skipping."
        )
        return

    if new_notion_status == current_notion_status:
        logger.info(f"  Notion already shows '{current_notion_status}'. No change.")
        return

    if dry_run:
        logger.info(
            f"  [DRY RUN] Would update Notion: "
            f"'{current_notion_status}' -> '{new_notion_status}'"
        )
        return

    update_page_status(page_id, new_notion_status)
    logger.info(f"  Notion updated: '{current_notion_status}' -> '{new_notion_status}'")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    args = _parse_args()

    if args.dry_run:
        logger.info("=" * 60)
        logger.info("DRY RUN — no changes will be made")
        logger.info("=" * 60)

    try:
        validate_config()
    except ValueError as exc:
        logger.error(f"Config error: {exc}")
        sys.exit(1)

    statuses_to_check = ["WP Draft", "WP Scheduled"]
    logger.info(
        f"\nQuerying Notion for posts with status {statuses_to_check}..."
    )

    try:
        posts = get_posts_by_statuses(statuses_to_check)
    except Exception as exc:
        logger.error(f"Notion query failed: {exc}")
        sys.exit(1)

    if not posts:
        logger.info("No posts found. Nothing to sync.")
        return

    logger.info(f"Found {len(posts)} post(s) to check.")

    if args.single:
        posts = posts[:1]
        logger.info("--single: processing only the first post.")

    for idx, post in enumerate(posts, start=1):
        logger.info(f"\n{'=' * 60}")
        logger.info(f"Post {idx}/{len(posts)}")
        logger.info("=" * 60)
        try:
            props = extract_post_properties(post)
            _sync_post(props, dry_run=args.dry_run)
        except Exception as exc:
            logger.error(f"Unhandled error: {exc}")
            logger.debug(traceback.format_exc())

    logger.info(f"\n{'=' * 60}")
    logger.info(
        "Sync complete."
        + ("  (DRY RUN — no changes made)" if args.dry_run else "")
    )
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
