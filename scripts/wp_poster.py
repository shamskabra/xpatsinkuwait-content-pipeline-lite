"""
wp_poster.py
Posts articles and classified ads to WordPress via the REST API.
Uses Application Passwords for authentication.
"""

import logging
import requests
from difflib import SequenceMatcher
from requests.auth import HTTPBasicAuth

logger = logging.getLogger(__name__)


class WordPressClient:
    def __init__(self, url: str, username: str, app_password: str):
        self.base_url = url.rstrip("/")
        self.api_url = f"{self.base_url}/wp-json/wp/v2"
        self.auth = HTTPBasicAuth(username, app_password)
        self.session = requests.Session()
        self.session.auth = self.auth
        self.session.headers.update({
            "Content-Type": "application/json",
            "Accept": "application/json",
        })

    def test_connection(self) -> bool:
        """Verify credentials and connectivity."""
        try:
            resp = self.session.get(f"{self.api_url}/users/me", timeout=10)
            if resp.status_code == 200:
                user = resp.json()
                logger.info(f"WordPress connection OK — logged in as: {user.get('name', 'unknown')}")
                return True
            else:
                logger.error(f"WordPress auth failed: {resp.status_code} {resp.text[:200]}")
                return False
        except Exception as e:
            logger.error(f"Cannot reach WordPress: {e}")
            return False

    def get_or_create_category(self, name: str) -> int:
        """Get category ID by name, creating it if it doesn't exist."""
        # First try to find existing
        resp = self.session.get(
            f"{self.api_url}/categories",
            params={"search": name, "per_page": 10},
            timeout=10
        )
        if resp.status_code == 200:
            cats = resp.json()
            for cat in cats:
                if cat["name"].lower() == name.lower():
                    return cat["id"]

        # Create new category
        resp = self.session.post(
            f"{self.api_url}/categories",
            json={"name": name},
            timeout=10
        )
        if resp.status_code in (200, 201):
            return resp.json()["id"]

        logger.warning(f"Could not create category '{name}', using uncategorized")
        return 1  # WordPress default uncategorized ID

    def get_recent_post_titles(self, count: int = 100) -> list[str]:
        """Get titles of recent posts for duplicate detection."""
        try:
            resp = self.session.get(
                f"{self.api_url}/posts",
                params={"per_page": count, "orderby": "date", "order": "desc", "_fields": "title"},
                timeout=15
            )
            if resp.status_code == 200:
                return [p["title"]["rendered"] for p in resp.json()]
        except Exception as e:
            logger.warning(f"Could not fetch recent posts: {e}")
        return []

    def has_yoast_seo(self) -> bool:
        """Check if Yoast SEO plugin is active on the WordPress site."""
        try:
            resp = self.session.get(f"{self.base_url}/wp-json/yoast/v1/", timeout=10)
            if resp.status_code == 200:
                logger.info("Yoast SEO detected on WordPress site")
                return True
        except Exception:
            pass
        logger.info("Yoast SEO not detected — SEO meta fields will be skipped")
        return False

    def is_duplicate(self, title: str, existing_titles: list[str], threshold: float = 0.85) -> bool:
        """Check if a title is similar to any existing post title."""
        title_lower = title.lower()
        for existing in existing_titles:
            ratio = SequenceMatcher(None, title_lower, existing.lower()).ratio()
            if ratio >= threshold:
                logger.info(f"  Duplicate detected (similarity {ratio:.2f}): '{title[:60]}'")
                return True
        return False

    def post_article(self, article: dict, category_id: int, dry_run: bool = False) -> dict:
        """
        Post a news article to WordPress.
        Returns {'success': bool, 'post_id': int, 'url': str}
        """
        title = article.get("wp_title") or article.get("title", "")
        content = article.get("content", "")

        if not content:
            logger.warning(f"Skipping '{title}' — no content")
            return {"success": False, "reason": "no_content"}

        # Build HTML content
        html_content = content.replace("\n\n", "</p><p>").replace("\n", "<br>")
        html_content = f"<p>{html_content}</p>"

        # Add source attribution
        source = article.get("source", "")
        source_url = article.get("url", "")
        if source and source_url:
            html_content += f'<p><em>Source: <a href="{source_url}" target="_blank" rel="noopener">{source}</a></em></p>'

        meta_description = article.get("meta_description", "")
        focus_keyphrase = article.get("focus_keyphrase", "")

        payload = {
            "title": title,
            "content": html_content,
            "status": "publish",
            "categories": [category_id],
        }

        if meta_description:
            payload["excerpt"] = meta_description
            payload["meta"] = {
                "_yoast_wpseo_metadesc": meta_description,
            }
            if focus_keyphrase:
                payload.setdefault("meta", {})["_yoast_wpseo_focuskw"] = focus_keyphrase

        if dry_run:
            logger.info(f"  [DRY RUN] Would post article: '{title}' → category ID {category_id}")
            if meta_description:
                logger.info(f"  [DRY RUN]   META: {meta_description[:80]}...")
            if focus_keyphrase:
                logger.info(f"  [DRY RUN]   KEYPHRASE: {focus_keyphrase}")
            return {"success": True, "post_id": 0, "url": "", "dry_run": True}

        try:
            resp = self.session.post(f"{self.api_url}/posts", json=payload, timeout=30)
            if resp.status_code in (200, 201):
                post = resp.json()
                post_id = post["id"]
                post_url = post.get("link", "")
                logger.info(f"  ✅ Published: '{title}' → Post #{post_id} ({post_url})")
                return {"success": True, "post_id": post_id, "url": post_url}
            else:
                logger.error(f"  ❌ Failed to post '{title}': {resp.status_code} {resp.text[:200]}")
                return {"success": False, "reason": resp.text[:200]}
        except Exception as e:
            logger.error(f"  ❌ Exception posting '{title}': {e}")
            return {"success": False, "reason": str(e)}

    def post_ad(self, ad: dict, category_id: int, dry_run: bool = False) -> dict:
        """
        Post a classified ad to WordPress.
        Returns {'success': bool, 'post_id': int, 'url': str}
        """
        title = ad.get("rewritten_title") or ad.get("title", "")
        description = ad.get("rewritten_description") or ad.get("description", "")
        price = ad.get("price", "")
        phone = ad.get("phone", "")
        category_name = ad.get("category", "General")

        # Build HTML
        content_parts = []
        if description:
            content_parts.append(f"<p>{description}</p>")
        if price:
            content_parts.append(f"<p><strong>Price:</strong> {price}</p>")
        if phone:
            content_parts.append(f"<p><strong>Contact:</strong> {phone}</p>")
        content_parts.append(f"<p><em>Category: {category_name}</em></p>")

        source_url = ad.get("url", "")
        if source_url:
            source_name = ad.get("source", "Original listing")
            content_parts.append(f'<p><em>Source: <a href="{source_url}" target="_blank" rel="noopener">{source_name}</a></em></p>')

        html_content = "\n".join(content_parts)

        meta_description = ad.get("meta_description", "")
        focus_keyphrase = ad.get("focus_keyphrase", "")

        payload = {
            "title": title,
            "content": html_content,
            "status": "publish",
            "categories": [category_id],
        }

        if meta_description:
            payload["excerpt"] = meta_description
            payload["meta"] = {
                "_yoast_wpseo_metadesc": meta_description,
            }
            if focus_keyphrase:
                payload.setdefault("meta", {})["_yoast_wpseo_focuskw"] = focus_keyphrase

        if dry_run:
            logger.info(f"  [DRY RUN] Would post ad: '{title}'")
            return {"success": True, "post_id": 0, "url": "", "dry_run": True}

        try:
            resp = self.session.post(f"{self.api_url}/posts", json=payload, timeout=30)
            if resp.status_code in (200, 201):
                post = resp.json()
                post_id = post["id"]
                post_url = post.get("link", "")
                logger.info(f"  ✅ Published ad: '{title}' → Post #{post_id}")
                return {"success": True, "post_id": post_id, "url": post_url}
            else:
                logger.error(f"  ❌ Failed to post ad '{title}': {resp.status_code} {resp.text[:200]}")
                return {"success": False, "reason": resp.text[:200]}
        except Exception as e:
            logger.error(f"  ❌ Exception posting ad '{title}': {e}")
            return {"success": False, "reason": str(e)}
