#!/usr/bin/env python3
"""
notion_to_wordpress.py

Script 1: Publish Notion blog posts to WordPress.

Queries the Notion Content Planner database for posts with status "Send to WP",
creates WordPress drafts, uploads featured images, sets SEO meta, and updates
Notion with the WordPress post ID, URL, and new status "WP Draft".

Usage:
    python notion_to_wordpress.py              # Process all "Send to WP" posts
    python notion_to_wordpress.py --dry-run    # Preview without making changes
    python notion_to_wordpress.py --single     # Process only the first post (testing)
    python notion_to_wordpress.py --single --dry-run
"""

import argparse
import logging
import sys
import traceback

from utils.config import validate_config
from utils.notion_client import (
    get_posts_by_status,
    extract_post_properties,
    update_page_after_wp_publish,
)
from utils.wordpress_client import (
    get_categories,
    get_or_create_category,
    detect_seo_plugin,
    build_seo_meta,
    format_date_for_wp,
    create_post,
    upload_media,
    set_featured_image,
)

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


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Publish Notion posts to WordPress"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would happen without writing anything",
    )
    parser.add_argument(
        "--single",
        action="store_true",
        help="Process only the first post found (useful for testing)",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Core processing
# ---------------------------------------------------------------------------

def _process_post(
    post: dict,
    wp_categories: dict[str, int],
    seo_plugin: str,
    dry_run: bool,
) -> bool:
    """Process one Notion page -> WordPress post.

    Returns True on success, False on failure.
    """
    props = extract_post_properties(post)
    page_id = props["page_id"]
    title = props["name"]

    logger.info(f"  Title         : {title!r}")
    logger.info(f"  Notion page   : {page_id}")
    logger.info(f"  Category      : {props['category'] or '(none)'}")
    logger.info(f"  Pub date      : {props['publication_date'] or '(none)'}")
    logger.info(f"  Excerpt       : {(props['excerpt'] or '(none)')[:80]}")
    logger.info(f"  Meta title    : {props['meta_title'] or '(none)'}")
    logger.info(f"  Meta desc     : {(props['meta_description'] or '(none)')[:80]}")
    content_len = len(props["blog_content"])
    logger.info(f"  Content length: {content_len:,} chars")
    feat_img = props["featured_image_urls"][0] if props["featured_image_urls"] else None
    logger.info(f"  Featured image: {'yes' if feat_img else 'none'}")

    if not title:
        logger.error("  SKIP — post has no title.")
        return False

    if content_len == 0:
        logger.warning("  WARNING — blog_content is empty. Post will have no content.")

    # Resolve category
    category_ids: list[int] = []
    if props["category"]:
        cat_id = get_or_create_category(props["category"], wp_categories)
        if cat_id:
            category_ids = [cat_id]

    # Format date
    wp_date = format_date_for_wp(props["publication_date"])

    # Build SEO meta
    seo_meta = build_seo_meta(
        seo_plugin, props["meta_title"], props["meta_description"]
    )

    if dry_run:
        logger.info(
            f"  [DRY RUN] Would create WP draft — "
            f"date={wp_date}, category_ids={category_ids}, "
            f"seo_meta_keys={list(seo_meta.keys())}"
        )
        logger.info("  [DRY RUN] Would update Notion: status='WP Draft', wp_post_id, wp_post_url")
        return True

    # -----------------------------------------------------------------------
    # Create WordPress post
    # -----------------------------------------------------------------------
    logger.info("  Creating WordPress draft...")
    wp_post = create_post(
        title=title,
        content=props["blog_content"],
        status="draft",
        excerpt=props["excerpt"],
        date=wp_date,
        category_ids=category_ids if category_ids else None,
        meta=seo_meta if seo_meta else None,
    )
    wp_post_id: int = wp_post["id"]
    wp_post_url: str = wp_post.get("link") or wp_post.get("guid", {}).get("rendered", "")
    logger.info(f"  WP post created  — ID: {wp_post_id}")
    logger.info(f"  WP post URL      — {wp_post_url}")

    if seo_meta:
        logger.info(f"  SEO meta sent    — keys: {list(seo_meta.keys())}")
    else:
        logger.info("  SEO meta         — skipped (no meta_title or meta_description)")

    # -----------------------------------------------------------------------
    # Upload featured image
    # -----------------------------------------------------------------------
    if feat_img:
        logger.info(f"  Uploading featured image...")
        try:
            media = upload_media(feat_img)
            media_id: int = media["id"]
            logger.info(f"  Media uploaded   — ID: {media_id}")
            set_featured_image(wp_post_id, media_id)
            logger.info("  Featured image set on post.")
        except Exception as exc:
            logger.warning(f"  Featured image upload failed (continuing): {exc}")

    # -----------------------------------------------------------------------
    # Update Notion
    # -----------------------------------------------------------------------
    logger.info("  Updating Notion status -> 'WP Draft'...")
    update_page_after_wp_publish(page_id, wp_post_id, wp_post_url)
    logger.info("  Notion updated.")

    return True


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    args = _parse_args()

    if args.dry_run:
        logger.info("=" * 60)
        logger.info("DRY RUN — no changes will be made")
        logger.info("=" * 60)

    # Validate env
    try:
        validate_config()
    except ValueError as exc:
        logger.error(f"Config error: {exc}")
        sys.exit(1)

    # Query Notion
    logger.info("\nQuerying Notion for posts with status 'Send to WP'...")
    try:
        posts = get_posts_by_status("Send to WP")
    except Exception as exc:
        logger.error(f"Notion query failed: {exc}")
        sys.exit(1)

    if not posts:
        logger.info("No posts found with status 'Send to WP'. Nothing to do.")
        return

    total = len(posts)
    logger.info(f"Found {total} post(s).")

    if args.single:
        posts = posts[:1]
        logger.info("--single: processing only the first post.")

    # Fetch WP categories (even in dry-run for display purposes)
    logger.info("\nFetching WordPress categories...")
    try:
        wp_categories = get_categories()
        logger.info(
            f"Found {len(wp_categories)} categories: {list(wp_categories.keys())}"
        )
    except Exception as exc:
        if args.dry_run:
            logger.warning(f"Could not fetch WP categories (dry-run, continuing): {exc}")
            wp_categories = {}
        else:
            logger.error(f"Failed to fetch WP categories: {exc}")
            sys.exit(1)

    # Detect SEO plugin
    logger.info("\nDetecting SEO plugin...")
    seo_plugin = detect_seo_plugin() if not args.dry_run else "unknown"

    # Process each post
    success_count = 0
    error_count = 0

    for idx, post in enumerate(posts, start=1):
        logger.info(f"\n{'=' * 60}")
        logger.info(f"Post {idx}/{len(posts)}")
        logger.info("=" * 60)
        try:
            ok = _process_post(post, wp_categories, seo_plugin, dry_run=args.dry_run)
            if ok:
                success_count += 1
            else:
                error_count += 1
        except Exception as exc:
            logger.error(f"Unhandled error processing post: {exc}")
            logger.debug(traceback.format_exc())
            error_count += 1

    logger.info(f"\n{'=' * 60}")
    logger.info(
        f"Done.  Succeeded: {success_count}  |  Failed: {error_count}"
        + ("  |  (DRY RUN — no changes made)" if args.dry_run else "")
    )
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
