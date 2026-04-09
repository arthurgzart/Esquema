"""
JARVIS Browser Module — Web search and content extraction via Playwright
"""

import re
import logging
import asyncio
from typing import Optional
from dataclasses import dataclass, field
from urllib.parse import quote_plus

logger = logging.getLogger("jarvis.browser")

try:
    from playwright.async_api import async_playwright, Browser, Page
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False
    logger.warning("Playwright not installed — web browsing disabled")


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


@dataclass
class PageContent:
    url: str
    title: str
    text: str


@dataclass
class ResearchResult:
    topic: str
    sources: list[SearchResult] = field(default_factory=list)
    content: list[PageContent] = field(default_factory=list)
    summary: str = ""


class WebBrowser:
    """Playwright-based browser for search and content extraction."""

    def __init__(self):
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._user_agent = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

    async def _ensure_browser(self):
        if not HAS_PLAYWRIGHT:
            raise RuntimeError("Playwright not installed")
        if self._browser is None:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-blink-features=AutomationControlled"]
            )

    async def search(self, query: str) -> list[SearchResult]:
        """Search DuckDuckGo and return top results."""
        await self._ensure_browser()
        page = await self._browser.new_page(user_agent=self._user_agent)
        results = []
        try:
            url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
            await page.goto(url, wait_until="domcontentloaded", timeout=15000)

            items = await page.query_selector_all(".result")
            for item in items[:5]:
                title_el = await item.query_selector(".result__a")
                snippet_el = await item.query_selector(".result__snippet")
                if title_el:
                    title = await title_el.inner_text()
                    href = await title_el.get_attribute("href") or ""
                    snippet = await snippet_el.inner_text() if snippet_el else ""
                    if href and title:
                        results.append(SearchResult(title=title, url=href, snippet=snippet))
        except Exception as e:
            logger.error(f"Search failed: {e}")
        finally:
            await page.close()
        return results

    async def visit(self, url: str) -> PageContent:
        """Visit a URL and extract main text content."""
        await self._ensure_browser()
        page = await self._browser.new_page(user_agent=self._user_agent)
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)
            title = await page.title()

            # Extract text from main content area
            text = await page.evaluate("""() => {
                const selectors = ['main', 'article', '[role="main"]', '.content', '#content', 'body'];
                for (const sel of selectors) {
                    const el = document.querySelector(sel);
                    if (el) {
                        // Remove noise
                        el.querySelectorAll('nav, footer, header, script, style, .ad, .ads, .sidebar, .menu').forEach(e => e.remove());
                        return el.innerText;
                    }
                }
                return document.body.innerText;
            }""")

            text = text[:5000] if text else ""
            return PageContent(url=url, title=title, text=text)
        except Exception as e:
            logger.error(f"Visit failed: {e}")
            return PageContent(url=url, title="Error", text=str(e))
        finally:
            await page.close()

    async def screenshot(self, url: str, path: str = None) -> str:
        """Take a full-page screenshot."""
        await self._ensure_browser()
        page = await self._browser.new_page(user_agent=self._user_agent)
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)
            save_path = path or f"data/screenshot_{hash(url) % 10000}.png"
            await page.screenshot(path=save_path, full_page=True)
            return save_path
        finally:
            await page.close()

    async def research(self, topic: str) -> ResearchResult:
        """Deep research: search + visit top 3 + compile."""
        result = ResearchResult(topic=topic)
        result.sources = await self.search(topic)

        for source in result.sources[:3]:
            try:
                content = await self.visit(source.url)
                result.content.append(content)
            except Exception as e:
                logger.warning(f"Could not visit {source.url}: {e}")

        # Build summary
        parts = [f"Research on: {topic}\n"]
        for i, content in enumerate(result.content):
            parts.append(f"\n--- Source {i+1}: {content.title} ---")
            parts.append(content.text[:1500])
        result.summary = "\n".join(parts)

        return result

    async def close(self):
        if self._browser:
            await self._browser.close()
            self._browser = None
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None


# Singleton
browser = WebBrowser()
