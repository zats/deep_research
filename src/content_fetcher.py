import re
from typing import Optional, Tuple

import httpx
from bs4 import BeautifulSoup
import trafilatura
from readability import Document
import lxml.html
from playwright.sync_api import sync_playwright


DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def fetch_html_http(url: str, timeout: float = 20.0) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Fetch raw HTML via HTTP client.

    Returns (html, final_url, content_type). Values may be None on failure.
    """
    headers = {
        "User-Agent": DEFAULT_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }

    try:
        with httpx.Client(follow_redirects=True, headers=headers, timeout=timeout) as c:
            resp = c.get(url)
            ctype = resp.headers.get("content-type", "")
            if resp.status_code >= 400:
                return None, str(resp.url), ctype
            return resp.text, str(resp.url), ctype
    except Exception:
        return None, None, None


def fetch_html_js(url: str, timeout: float = 30.0) -> Optional[str]:
    """Render the page with Playwright and return HTML."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                context = browser.new_context(user_agent=DEFAULT_UA)
                page = context.new_page()
                page.set_default_timeout(int(timeout * 1000))
                page.goto(url, wait_until="domcontentloaded")
                try:
                    page.wait_for_load_state("networkidle", timeout=int(timeout * 500))
                except Exception:
                    pass
                html = page.content()
                return html
            finally:
                browser.close()
    except Exception:
        return None


def _is_probably_js_required(html: Optional[str]) -> bool:
    if not html:
        return True
    text = html.lower()
    if len(text) < 800:
        return True
    patterns = [
        "enable javascript",
        "please enable javascript",
        "your browser does not support javascript",
        "noscript",
        "js-required",
    ]
    return any(p in text for p in patterns)


def extract_main_text(html: Optional[str], url: Optional[str] = None) -> str:
    """Extract readable main text from HTML using trafilatura → readability → bs4."""
    if not html:
        return ""

    try:
        text = trafilatura.extract(
            html,
            url=url,
            include_comments=False,
            favor_recall=True,
            output_format="txt",
        )
        if text and text.strip():
            return text.strip()
    except Exception:
        pass

    try:
        doc = Document(html)
        summary_html = doc.summary(html_partial=True)
        root = lxml.html.fromstring(summary_html)
        text = root.text_content() or ""
        text = re.sub(r"\n{3,}", "\n\n", text)
        if text.strip():
            return text.strip()
    except Exception:
        pass

    try:
        soup = BeautifulSoup(html, "lxml")
        text = soup.get_text(separator="\n")
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()
    except Exception:
        pass

    return ""


def download_and_extract(url: str, timeout: float = 25.0, try_js: bool = True) -> str:
    """Fetch a URL and return a readable text extraction.

    - First tries a plain HTTP fetch and extraction.
    - If content looks JS-gated or too sparse and try_js=True, uses Playwright rendering.
    """
    html, final_url, ctype = fetch_html_http(url, timeout=timeout)

    if ctype and "html" not in ctype.lower():
        return ""

    text = extract_main_text(html, url=final_url or url)
    if text.strip():
        return text

    if try_js and _is_probably_js_required(html):
        rendered_html = fetch_html_js(url, timeout=timeout)
        text2 = extract_main_text(rendered_html, url=url)
        if text2.strip():
            return text2

    return ""
