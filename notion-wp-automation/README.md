# Notion → WordPress Automation

Publishes blog posts from a Notion database to WordPress, and syncs WordPress post status back to Notion.

---

## Scripts

| Script | Purpose |
|--------|---------|
| `notion_to_wordpress.py` | Reads posts with status **"Send to WP"** from Notion, creates WordPress drafts, uploads images, sets SEO meta, and updates Notion with the WP post ID, URL, and new status **"WP Draft"** |
| `wp_status_sync.py` | Checks posts with status **"WP Draft"** or **"WP Scheduled"** in Notion against their actual WordPress status, and updates Notion to **"WP Scheduled"** or **"WP Published"** accordingly |

---

## Requirements

- Python 3.10+
- WordPress REST API enabled (it is by default)
- A WordPress Application Password
- A Notion integration with access to your database

---

## Installation

```bash
cd notion-wp-automation

# Create a virtual environment (recommended)
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

---

## Configuration

```bash
cp .env.example .env
```

Edit `.env` and fill in your credentials:

```
NOTION_TOKEN=secret_...
NOTION_DATABASE_ID=...
WP_URL=https://mattdarm.com
WP_USER=your_wp_username
WP_APP_PASSWORD=xxxx xxxx xxxx xxxx xxxx xxxx
```

### Finding your Notion Database ID

Open your **Content Planner 2026** database in Notion. The URL looks like:

```
https://www.notion.so/<workspace>/<DATABASE_ID>?v=<view_id>
```

The `DATABASE_ID` is the 32-character string between the last `/` and `?v=`.

### Creating a WordPress Application Password

1. Log into WordPress Admin
2. Go to **Users → Profile**
3. Scroll to **Application Passwords**
4. Enter a name (e.g. `Notion Automation`) and click **Add New Application Password**
5. Copy the generated password into `.env`

### Setting up the Notion Integration

1. Go to [https://www.notion.so/my-integrations](https://www.notion.so/my-integrations)
2. Click **+ New integration**
3. Name it (e.g. `WP Publisher`), select your workspace, click **Submit**
4. Copy the **Internal Integration Token** into `.env` as `NOTION_TOKEN`
5. In Notion, open your **Content Planner 2026** database
6. Click **...** (top right) → **Add connections** → select your integration

---

## Usage

### Flags

| Flag | Effect |
|------|--------|
| *(none)* | Process all matching posts |
| `--dry-run` | Print what would happen — no API writes |
| `--single` | Process only the first post found |

### Recommended first-run order

```bash
# 1. Verify Notion connection and see what posts are queued
python notion_to_wordpress.py --dry-run

# 2. Push a single post to WordPress to verify everything works end-to-end
python notion_to_wordpress.py --single

# 3. Check the draft appeared in WordPress and Notion updated correctly

# 4. Process all queued posts
python notion_to_wordpress.py

# 5. Later, sync WP status changes back to Notion
python wp_status_sync.py
```

---

## Status Workflow

```
New → Send to WP → WP Draft → WP Scheduled → WP Published → Send to Social → Social Scheduled → Social Published
                  ↑                        ↑
         notion_to_wordpress.py     wp_status_sync.py
```

`notion_to_wordpress.py` handles the `Send to WP → WP Draft` transition.
`wp_status_sync.py` handles `WP Draft → WP Scheduled` and `WP Scheduled → WP Published`.

---

## SEO Meta (Yoast / RankMath)

The script auto-detects your SEO plugin by inspecting the WordPress REST API namespaces. It then includes the appropriate meta keys when creating the post:

| Plugin | Keys set |
|--------|----------|
| Yoast SEO | `_yoast_wpseo_title`, `_yoast_wpseo_metadesc` |
| RankMath | `rank_math_title`, `rank_math_description` |

If the SEO fields are not saving, the meta keys may not be exposed via the REST API in your plugin version. Add this snippet to your theme's `functions.php` (or a small plugin) to register them:

```php
// For Yoast SEO
add_action('init', function () {
    foreach (['_yoast_wpseo_title', '_yoast_wpseo_metadesc'] as $key) {
        register_meta('post', $key, [
            'show_in_rest' => true,
            'single'       => true,
            'type'         => 'string',
        ]);
    }
});

// For RankMath
add_action('init', function () {
    foreach (['rank_math_title', 'rank_math_description'] as $key) {
        register_meta('post', $key, [
            'show_in_rest' => true,
            'single'       => true,
            'type'         => 'string',
        ]);
    }
});
```

---

## Scheduling (Cron Job)

To run automatically, add cron entries on your machine or server.

```bash
crontab -e
```

Example — run `notion_to_wordpress.py` every day at 08:00, and `wp_status_sync.py` every hour:

```cron
0 8 * * * /path/to/.venv/bin/python /path/to/notion-wp-automation/notion_to_wordpress.py >> /path/to/logs/notion_wp.log 2>&1
0 * * * * /path/to/.venv/bin/python /path/to/notion-wp-automation/wp_status_sync.py >> /path/to/logs/wp_sync.log 2>&1
```

Replace `/path/to/` with your actual paths. You can find the Python path with `which python3` (or `which python` inside your venv).

---

## Troubleshooting

### 403 Errors from WordPress

Pressidium (and some other managed hosts) may block REST API requests from external IPs, or require authentication to access the REST API.

**Options:**

1. **Whitelist your IP** — Contact Pressidium support and ask them to whitelist your IP address for REST API access (`/wp-json/`).
2. **Check REST API is enabled** — In WordPress Admin, go to **Settings → Permalinks** and save (this resets rewrite rules). The REST API should be at `https://mattdarm.com/wp-json/`.
3. **Test manually** — `curl -u "username:app_password" https://mattdarm.com/wp-json/wp/v2/posts` should return JSON.

### Notion file URLs expire

Notion's internal file URLs (for images stored in Notion) are signed and expire after ~1 hour. Run the script shortly after marking a post "Send to WP" to avoid expired image URLs.

### Blog content is truncated

Notion's rich_text property holds up to 50,000 characters (25 blocks × 2,000 chars). If your posts are longer, consider storing content in the Notion page body and fetching it via the Blocks API instead.

### Categories not mapping

If a category exists in WordPress with a slightly different name (e.g. `"Web Dev"` vs `"Web Development & UX"`), the script will try a partial match and fall back to creating a new category. Check your WordPress category list and align names if needed.

---

## Project Structure

```
notion-wp-automation/
├── .env                    # Your credentials (gitignored)
├── .env.example            # Template — copy to .env
├── .gitignore
├── requirements.txt
├── README.md
├── notion_to_wordpress.py  # Script 1: Notion -> WordPress
├── wp_status_sync.py       # Script 2: WordPress status -> Notion
└── utils/
    ├── __init__.py
    ├── config.py           # Load .env, validate credentials
    ├── notion_client.py    # Notion API helpers
    └── wordpress_client.py # WordPress API helpers
```

---

## Adding Script 3 (Social Media)

The codebase is structured so Script 3 (`notion_to_social.py`) can be added easily:

1. Create `notion_to_social.py` following the same pattern as `notion_to_wordpress.py`
2. Query Notion for status `"Send to Social"`
3. Read `linkedin_caption`, `facebook_caption`, `google_caption`, `social_image_urls` from `extract_post_properties()`
4. Push to GoHighLevel / Meta API
5. Call `update_page_status(page_id, "Social Scheduled")`

All Notion properties are already extracted in `extract_post_properties()` — nothing in the utils layer needs changing.
