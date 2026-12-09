"""Haystack component that reads Google search results through the ScrapeUnblocker API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import requests
from haystack import Document, component, default_from_dict, default_to_dict
from haystack.utils import Secret, deserialize_secrets_inplace

DEFAULT_BASE_URL = "https://api.scrapeunblocker.com"
DEFAULT_TIMEOUT = 180


@component
class ScrapeUnblockerWebSearch:
    """
    Searches Google through the ScrapeUnblocker API and returns the organic results.

    Each result becomes a Document whose content is the snippet (the title when
    Google shows none), with the title, link, position, displayed URL, domain,
    site name, date, sitelinks, star rating and facts line in the metadata.

    ### Usage example

    ```python
    from scrapeunblocker_haystack import ScrapeUnblockerWebSearch

    search = ScrapeUnblockerWebSearch()
    result = search.run(query="best web scraping api")
    for doc in result["documents"]:
        print(doc.meta["title"], doc.meta["link"])
    ```
    """

    def __init__(
        self,
        api_key: Secret = Secret.from_env_var("SCRAPEUNBLOCKER_API_KEY"),
        pages_to_check: int = 1,
        proxy_country: Optional[str] = None,
        top_k: Optional[int] = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
        full_urls: bool = False,
        language: Optional[str] = None,
    ) -> None:
        """
        :param api_key: ScrapeUnblocker API key. Read from `SCRAPEUNBLOCKER_API_KEY` by default.
        :param pages_to_check: How many result pages to scrape.
        :param proxy_country: Two-letter country code for country-specific results.
        :param top_k: Keep at most this many results. `None` keeps all of them.
        :param base_url: API base URL. Override to target a different environment.
        :param timeout: HTTP timeout in seconds.
        :param full_urls: Wait until Google gives out every result's real URL. Google releases a
            results page's links a few at a time, the last ones up to about 40 seconds after the
            search. Without this flag the call returns sooner, and a result whose link has not come
            yet has the site's home page as its `link` (or a Google redirect link when Google shows
            no site). With it, the call takes up to about 40 seconds longer. Billed the same.
        :param language: Language of the Google interface, as a language code: `de`, `fr`,
            `pt-BR`, `zh-TW` (Google's `hl`). `None` means English. Google ranks by it too, so
            `language="de"` with `proxy_country="de"` returns what a German user sees. A value
            that is not a language code makes the API answer 422.
        """
        self.api_key = api_key
        self.pages_to_check = pages_to_check
        self.proxy_country = proxy_country
        self.top_k = top_k
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.full_urls = full_urls
        self.language = language

    def to_dict(self) -> Dict[str, Any]:
        """Serialize this component to a dictionary."""
        return default_to_dict(
            self,
            api_key=self.api_key.to_dict(),
            pages_to_check=self.pages_to_check,
            proxy_country=self.proxy_country,
            top_k=self.top_k,
            base_url=self.base_url,
            timeout=self.timeout,
            full_urls=self.full_urls,
            language=self.language,
        )

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ScrapeUnblockerWebSearch":
        """Deserialize this component from a dictionary."""
        deserialize_secrets_inplace(data["init_parameters"], keys=["api_key"])
        return default_from_dict(cls, data)

    @component.output_types(documents=List[Document])
    def run(self, query: str) -> Dict[str, List[Document]]:
        """
        Search Google for `query` and return the organic results as Documents.

        :param query: The search term.
        :returns: A dictionary with a `documents` key holding the organic results.
        """
        params: Dict[str, Any] = {"keyword": query, "pages_to_check": self.pages_to_check}
        if self.proxy_country:
            params["proxy_country"] = self.proxy_country
        if self.full_urls:
            params["full_urls"] = "true"
        if self.language:
            params["language"] = self.language

        response = requests.post(
            f"{self.base_url}/serpApi",
            params=params,
            headers={"X-ScrapeUnblocker-Key": self.api_key.resolve_value()},
            timeout=self.timeout,
        )
        response.raise_for_status()

        payload = response.json()
        organic = payload.get("organic") if isinstance(payload, dict) else None
        results = organic if isinstance(organic, list) else []
        if self.top_k is not None:
            results = results[: self.top_k]

        documents = [
            Document(
                content=result.get("description") or result.get("title") or "",
                meta={
                    "title": result.get("title"),
                    "link": result.get("url"),
                    "position": result.get("position"),
                    "displayed_url": result.get("displayedUrl"),
                    "domain": result.get("domain"),
                    "source": result.get("source"),
                    "date": result.get("date"),
                    "sitelinks": result.get("sitelinks") or [],
                    "rating": result.get("rating"),
                    "rich_snippet": result.get("richSnippet"),
                    "query": query,
                },
            )
            for result in results
        ]

        return {"documents": documents}
