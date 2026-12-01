import calendar
import concurrent.futures
from collections import Counter, defaultdict, deque
from functools import partial
import html
import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from xml.etree import ElementTree

import requests

from config import (
    GLOBAL_COVERAGE_ORDER,
    GLOBAL_NEWS_EDITIONS,
    GDELT_QUERIES,
    MAX_CANDIDATES,
    OFFICIAL_RSS_FEEDS,
    OFFICIAL_RSS_REGIONS,
    REGIONS,
)


logger = logging.getLogger(__name__)

GOOGLE_NEWS_RSS_URL = "https://news.google.com/rss/search"
GDELT_DOC_API_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
REQUEST_TIMEOUT = (3, 8)
GDELT_MAX_ATTEMPTS = 3
GDELT_MIN_REQUEST_INTERVAL = 5
MAX_GOOGLE_REDIRECTS = 8
GOOGLE_QUERY_CONCURRENCY = 8
OFFICIAL_FEED_CONCURRENCY = 4
GOOGLE_REDIRECT_CACHE = {}
TRACKING_PARAMS = {"fbclid", "gclid", "oc", "ved", "usg"}
GDELT_REQUEST_LOCK = threading.Lock()
LAST_GDELT_REQUEST = 0.0


# ----- parse a provider timestamp and normalize it to utc -----
def parse_timestamp(value):
    if isinstance(value, datetime):
        timestamp = value
    elif hasattr(value, "tm_year"):
        timestamp = datetime.fromtimestamp(
            calendar.timegm(value),
            tz=timezone.utc,
        )
    elif isinstance(value, str):
        try:
            timestamp = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )
        except ValueError:
            try:
                timestamp = parsedate_to_datetime(value)
            except (TypeError, ValueError, OverflowError):
                try:
                    timestamp = datetime.strptime(
                        value,
                        "%Y%m%dT%H%M%SZ",
                    ).replace(tzinfo=timezone.utc)
                except ValueError:
                    return None
    else:
        return None

    if timestamp.tzinfo is None:
        return None

    return timestamp.astimezone(timezone.utc)


# ----- remove markup from provider summaries -----
def clean_text(value):
    if not value:
        return ""

    without_tags = re.sub(r"<[^>]*>", " ", str(value))
    return re.sub(r"\s+", " ", html.unescape(without_tags)).strip()


# ----- parse rss or atom xml into a common entry structure -----
def parse_rss_entries(content):
    root = ElementTree.fromstring(content)

    # ----- extract namespace-independent xml element names -----
    def local_name(tag):
        return tag.rsplit("}", 1)[-1].split(":")[-1].lower()

    entries = []
    for element in root.iter():
        if local_name(element.tag) not in {"item", "entry"}:
            continue

        values = {}
        link = ""
        alternate_link = ""
        source = ""
        for child in element:
            name = local_name(child.tag)
            text_value = clean_text("".join(child.itertext()))
            if name == "link":
                candidate_link = child.attrib.get("href", text_value)
                if child.attrib.get("rel", "alternate") == "alternate":
                    alternate_link = candidate_link or alternate_link
                elif not link:
                    link = candidate_link or link
            elif name == "source":
                source = text_value or child.attrib.get("title", "")
            elif name not in values:
                values[name] = text_value

        published_key = next(
            (
                key
                for key in ("published", "pubdate", "date", "updated")
                if values.get(key)
            ),
            "",
        )
        entries.append({
            "title": values.get("title", ""),
            "summary": (
                values.get("description")
                or values.get("summary")
                or values.get("encoded", "")
            ),
            "link": alternate_link or link,
            "source": source,
            "published": values.get(published_key, ""),
            "timestamp_type": (
                "updated" if published_key == "updated" else "published"
            ),
        })

    return entries


# ----- normalize one article while enforcing the requested time window -----
def normalize_article(
    title,
    description,
    content,
    url,
    source,
    timestamp_value,
    start,
    end,
    provider,
    source_type="news",
    timestamp_type="published",
):
    timestamp = parse_timestamp(timestamp_value)

    if timestamp is None:
        return None, "invalid_timestamp"

    if not start <= timestamp <= end:
        return None, "out_of_window"

    title = clean_text(title)
    parsed_url = urlparse(str(url or ""))

    if not title or parsed_url.scheme not in {"http", "https"}:
        return None, "invalid_article"

    return {
        "title": title,
        "description": clean_text(description),
        "content": clean_text(content),
        "url": str(url),
        "source": clean_text(source) or provider,
        "published_at": timestamp.isoformat(),
        "provider": provider,
        "source_type": source_type,
        "timestamp_type": timestamp_type,
    }, None


# ----- canonicalize article links for cross-provider deduplication -----
def canonical_url(value):
    parsed = urlparse(value)
    query = [
        (key, item)
        for key, item in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() not in TRACKING_PARAMS
        and not key.lower().startswith("utm_")
    ]
    return urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path.rstrip("/"),
        "",
        urlencode(query),
        "",
    ))


# ----- resolve a small batch of google news redirect links -----
def resolve_google_news_links(articles):
    pending = []

    for article in articles:
        url = article["url"]
        hostname = (urlparse(url).hostname or "").lower()

        if hostname.endswith("news.google.com"):
            pending.append(article)

        if len(pending) >= MAX_GOOGLE_REDIRECTS:
            break

    if not pending:
        return 0

    # ----- follow a google rss link without fetching article content -----
    def resolve_one(article):
        url = article["url"]
        if url in GOOGLE_REDIRECT_CACHE:
            return url, GOOGLE_REDIRECT_CACHE[url]

        try:
            response = requests.get(
                url,
                headers={"User-Agent": "FinanceNewsBot/1.0"},
                allow_redirects=True,
                stream=True,
                timeout=(3, 5),
            )
            resolved = response.url
            response.close()

            hostname = (urlparse(resolved).hostname or "").lower()
            if (
                urlparse(resolved).scheme in {"http", "https"}
                and not hostname.endswith("news.google.com")
            ):
                return url, resolved
        except requests.RequestException:
            logger.debug("Google News redirect resolution failed")

        return url, url

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        resolved_links = list(executor.map(resolve_one, pending))

    resolved_count = 0
    for article, (original, resolved) in zip(pending, resolved_links):
        GOOGLE_REDIRECT_CACHE[original] = resolved
        if resolved != original:
            article["url"] = resolved
            resolved_count += 1

    return resolved_count


# ----- retrieve and normalize one google news rss search -----
def fetch_google_news(
    region,
    query,
    start,
    end,
    locale_override=None,
    coverage_region=None,
    edition_name=None,
):
    params = {
        **(locale_override or REGIONS[region]["locale"]),
        "q": query,
    }
    response = requests.get(
        GOOGLE_NEWS_RSS_URL,
        params=params,
        headers={"User-Agent": "FinanceNewsBot/1.0"},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()

    entries = parse_rss_entries(response.content)
    articles = []
    rejected = {"invalid_timestamp": 0, "out_of_window": 0}

    for entry in entries[:40]:
        source_name = entry.get("source") or "Google News"
        title = entry.get("title", "")
        suffix = f" - {source_name}"
        if source_name and title.endswith(suffix):
            title = title[:-len(suffix)]

        article, rejection = normalize_article(
            title=title,
            description=entry.get("summary", ""),
            content="",
            url=entry.get("link", ""),
            source=source_name,
            timestamp_value=entry.get("published", ""),
            start=start,
            end=end,
            provider="google_news_rss",
            timestamp_type=entry.get("timestamp_type", "published"),
        )
        if article:
            article["discovery_regions"] = [
                coverage_region
                or (
                    "Global"
                    if region == "global"
                    else REGIONS[region]["label"]
                )
            ]
            article["google_editions"] = [
                edition_name or REGIONS[region]["label"]
            ]
            article["providers"] = [article["provider"]]
            articles.append(article)
        elif rejection in rejected:
            rejected[rejection] += 1

    logger.info(
        "News provider=google_news_rss region=%s edition=%s query=%s HTTP=%d "
        "feed_entries=%d qualifying=%d invalid_timestamps=%d "
        "out_of_window=%d",
        region,
        edition_name or REGIONS[region]["label"],
        query,
        response.status_code,
        len(entries),
        len(articles),
        rejected["invalid_timestamp"],
        rejected["out_of_window"],
    )
    return articles


# ----- retrieve and normalize one official institutional rss feed -----
def fetch_official_feed(name, url, start, end):
    response = requests.get(
        url,
        headers={"User-Agent": "FinanceNewsBot/1.0"},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()

    entries = parse_rss_entries(response.content)
    articles = []
    rejected = {"invalid_timestamp": 0, "out_of_window": 0}

    for entry in entries[:60]:
        article, rejection = normalize_article(
            title=entry.get("title", ""),
            description=entry.get("summary", ""),
            content="",
            url=entry.get("link", ""),
            source=name,
            timestamp_value=entry.get("published", ""),
            start=start,
            end=end,
            provider="official_rss",
            source_type="official",
            timestamp_type=entry.get("timestamp_type", "published"),
        )
        if article:
            article["discovery_regions"] = [
                OFFICIAL_RSS_REGIONS.get(name, "Global")
            ]
            article["providers"] = [article["provider"]]
            articles.append(article)
        elif rejection in rejected:
            rejected[rejection] += 1

    logger.info(
        "News provider=official_rss source=%s HTTP=%d "
        "feed_entries=%d qualifying=%d invalid_timestamps=%d "
        "out_of_window=%d",
        name,
        response.status_code,
        len(entries),
        len(articles),
        rejected["invalid_timestamp"],
        rejected["out_of_window"],
    )
    return articles


# ----- request gdelt with bounded retries and backoff -----
def request_gdelt(query, start, end):
    params = {
        "query": query,
        "mode": "ArtList",
        "format": "json",
        "sort": "DateDesc",
        "maxrecords": 50,
        "startdatetime": start.strftime("%Y%m%d%H%M%S"),
        "enddatetime": end.strftime("%Y%m%d%H%M%S"),
    }

    for attempt in range(GDELT_MAX_ATTEMPTS):
        try:
            response = request_gdelt_once(params)

            if response.status_code == 429 or response.status_code >= 500:
                if attempt + 1 < GDELT_MAX_ATTEMPTS:
                    time.sleep(min(0.5 * (2 ** attempt), 2))
                    continue

            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError("GDELT returned a non-object response")

            if "error" in payload or "articles" not in payload:
                raise ValueError("GDELT returned an error or invalid response")

            articles = payload["articles"]
            if not isinstance(articles, list):
                raise ValueError("GDELT response has no valid articles list")

            logger.info(
                "News provider=gdelt endpoint=doc query=%s HTTP=%d "
                "returned=%d",
                query,
                response.status_code,
                len(articles),
            )
            return articles

        except requests.HTTPError as error:
            status_code = (
                error.response.status_code
                if error.response is not None
                else 0
            )
            if status_code and status_code != 429 and status_code < 500:
                raise
            if attempt + 1 >= GDELT_MAX_ATTEMPTS:
                raise
            time.sleep(min(0.5 * (2 ** attempt), 2))
        except (requests.RequestException, ValueError):
            if attempt + 1 >= GDELT_MAX_ATTEMPTS:
                raise
            time.sleep(min(0.5 * (2 ** attempt), 2))

    return []


# ----- enforce gdelt's public request interval -----
def request_gdelt_once(params):
    global LAST_GDELT_REQUEST

    with GDELT_REQUEST_LOCK:
        elapsed = time.monotonic() - LAST_GDELT_REQUEST
        wait = GDELT_MIN_REQUEST_INTERVAL - elapsed
        if wait > 0:
            time.sleep(wait)

        LAST_GDELT_REQUEST = time.monotonic()
        return requests.get(
            GDELT_DOC_API_URL,
            params=params,
            headers={"User-Agent": "FinanceNewsBot/1.0"},
            timeout=REQUEST_TIMEOUT,
        )


# ----- normalize recent gdelt article records -----
def normalize_gdelt_articles(
    records,
    start,
    end,
    discovery_region="Global",
):
    articles = []
    rejected = {"invalid_timestamp": 0, "out_of_window": 0}

    for record in records:
        if not isinstance(record, dict):
            continue

        article, rejection = normalize_article(
            title=record.get("title", ""),
            description="",
            content="",
            url=record.get("url", ""),
            source=record.get("domain", "GDELT"),
            timestamp_value=record.get("seendate", ""),
            start=start,
            end=end,
            provider="gdelt",
            source_type="aggregator",
            timestamp_type="indexed_at",
        )
        if article:
            article["discovery_regions"] = [discovery_region]
            article["providers"] = [article["provider"]]
            articles.append(article)
        elif rejection in rejected:
            rejected[rejection] += 1

    logger.info(
        "GDELT timestamp filtering candidates=%d qualifying=%d "
        "invalid_timestamps=%d out_of_window=%d",
        len(records),
        len(articles),
        rejected["invalid_timestamp"],
        rejected["out_of_window"],
    )
    return articles


# ----- run bounded provider tasks without blocking on each timeout -----
def fetch_provider_tasks(provider, tasks, max_workers=4):
    started_at = time.monotonic()
    articles = []
    successes = 0
    failures = 0

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=max_workers
    ) as executor:
        futures = {
            executor.submit(fetcher): label
            for label, fetcher in tasks
        }

        for future in concurrent.futures.as_completed(futures):
            label = futures[future]
            try:
                articles.extend(future.result())
                successes += 1
            except Exception:
                failures += 1
                logger.exception(
                    "News provider task failed provider=%s task=%s",
                    provider,
                    label,
                )

    logger.info(
        "News provider batch complete provider=%s tasks=%d "
        "successes=%d failures=%d elapsed_seconds=%.2f",
        provider,
        len(tasks),
        successes,
        failures,
        time.monotonic() - started_at,
    )
    return articles, successes, failures


# ----- retrieve and normalize the configured gdelt queries -----
def fetch_gdelt_articles(region, start, end):
    articles = []
    successes = 0
    failures = 0

    for query_index, query in enumerate(GDELT_QUERIES[region]):
        try:
            records = request_gdelt(query, start, end)
            discovery_region = (
                "Global"
                if region == "global" or query_index > 0
                else REGIONS[region]["label"]
            )
            articles.extend(
                normalize_gdelt_articles(
                    records,
                    start,
                    end,
                    discovery_region=discovery_region,
                )
            )
            successes += 1
        except (requests.RequestException, ValueError, KeyError):
            failures += 1
            logger.exception(
                "GDELT request failed region=%s query=%s",
                region,
                query,
            )

    logger.info(
        "News provider batch complete provider=gdelt queries=%d "
        "successes=%d failures=%d",
        len(GDELT_QUERIES[region]),
        successes,
        failures,
    )
    return articles, successes, failures


# ----- count unique candidates by discovery region and provider -----
def candidate_distribution(articles):
    counts = Counter()

    for article in articles:
        regions = article.get("discovery_regions", ["Global"])
        providers = article.get(
            "providers",
            [article.get("provider", "unknown")],
        )
        for region_name in set(regions):
            for provider in set(providers):
                counts[(region_name, provider)] += 1

    return dict(sorted(counts.items()))


# ----- retain geographic variety in the candidate pool -----
def select_candidate_pool(articles, limit):
    ordered = sorted(
        articles,
        key=lambda item: item["published_at"],
        reverse=True,
    )
    buckets = defaultdict(deque)

    for index, article in enumerate(ordered):
        regions = article.get("discovery_regions", ["Global"])
        for region_name in set(regions):
            buckets[region_name].append((index, article))

    region_order = [
        region_name
        for region_name in GLOBAL_COVERAGE_ORDER
        if region_name in buckets
    ]
    region_order.extend(
        sorted(set(buckets) - set(region_order))
    )

    selected = []
    selected_ids = set()
    while len(selected) < limit:
        found = False
        for region_name in region_order:
            while buckets[region_name]:
                index, article = buckets[region_name].popleft()
                if index in selected_ids:
                    continue
                selected_ids.add(index)
                selected.append(article)
                found = True
                break
            if len(selected) >= limit:
                break
        if not found:
            break

    return sorted(
        selected,
        key=lambda item: item["published_at"],
        reverse=True,
    )


# ----- merge discovery metadata for duplicate article records -----
def merge_article_metadata(existing, duplicate):
    for field in ("discovery_regions", "google_editions", "providers"):
        values = set(existing.get(field, []))
        values.update(duplicate.get(field, []))
        if values:
            existing[field] = sorted(values)

    source_types = set(existing.get("source_types", []))
    source_types.add(existing.get("source_type", "news"))
    source_types.add(duplicate.get("source_type", "news"))
    existing["source_types"] = sorted(source_types)
    if "official" in source_types:
        existing["source_type"] = "official"


# ----- retrieve recent financial articles across free providers -----
def fetch_news(region="global", days=1):
    if region not in REGIONS:
        raise ValueError(f"Unsupported region: {region}")

    if type(days) is not int or not 1 <= days <= 30:
        raise ValueError("Days must be between 1 and 30")

    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    provider_successes = {"google_news_rss": 0, "official_rss": 0, "gdelt": 0}
    provider_failures = 0
    articles = []

    # ----- search global editions while retaining local command behavior -----
    google_tasks = []
    if region == "global":
        for edition in GLOBAL_NEWS_EDITIONS:
            for query in edition["queries"]:
                task_label = f"{edition['name']}: {query}"
                google_tasks.append((
                    task_label,
                    partial(
                        fetch_google_news,
                        "global",
                        query,
                        start,
                        end,
                        locale_override=edition["locale"],
                        coverage_region=edition["coverage_region"],
                        edition_name=edition["name"],
                    ),
                ))
    else:
        local_region = REGIONS[region]["label"]
        google_tasks.extend(
            (
                query,
                partial(
                    fetch_google_news,
                    region,
                    query,
                    start,
                    end,
                    coverage_region=local_region,
                    edition_name=local_region,
                ),
            )
            for query in REGIONS[region]["queries"]
        )
        google_tasks.extend(
            (
                f"Global spillover: {query}",
                partial(
                    fetch_google_news,
                    region,
                    query,
                    start,
                    end,
                    coverage_region="Global",
                    edition_name=local_region,
                ),
            )
            for query in REGIONS["global"]["queries"][:2]
        )

    # ----- collect recent primary-source institutional announcements -----
    official_tasks = [
        (
            name,
            partial(fetch_official_feed, name, url, start, end),
        )
        for name, url in OFFICIAL_RSS_FEEDS.items()
    ]
    retrieval_started_at = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        google_future = executor.submit(
            fetch_provider_tasks,
            "google_news_rss",
            google_tasks,
            GOOGLE_QUERY_CONCURRENCY,
        )
        official_future = executor.submit(
            fetch_provider_tasks,
            "official_rss",
            official_tasks,
            OFFICIAL_FEED_CONCURRENCY,
        )
        gdelt_future = executor.submit(
            fetch_gdelt_articles,
            region,
            start,
            end,
        )

        google_articles, google_successes, google_failures = (
            google_future.result()
        )
        redirect_future = executor.submit(
            resolve_google_news_links,
            google_articles,
        )
        official_articles, official_successes, official_failures = (
            official_future.result()
        )
        gdelt_articles, gdelt_successes, gdelt_failures = (
            gdelt_future.result()
        )
        resolved = redirect_future.result()

    articles.extend(google_articles)
    articles.extend(official_articles)
    articles.extend(gdelt_articles)
    provider_successes["google_news_rss"] = google_successes
    provider_successes["official_rss"] = official_successes
    provider_successes["gdelt"] = gdelt_successes
    provider_failures += (
        google_failures + official_failures + gdelt_failures
    )

    if resolved:
        logger.info(
            "Google News redirect links resolved=%d",
            resolved,
        )

    logger.info(
        "News provider retrieval elapsed_seconds=%.2f",
        time.monotonic() - retrieval_started_at,
    )

    unique_articles = []
    articles_by_url = {}
    articles_by_title = {}

    # ----- deduplicate valid results across all discovery providers -----
    for article in articles:
        timestamp = parse_timestamp(article.get("published_at"))
        if timestamp is None:
            continue
        if not start <= timestamp <= end:
            continue

        article["published_at"] = timestamp.isoformat()
        normalized_url = canonical_url(article["url"])
        normalized_title = re.sub(
            r"\W+",
            " ",
            article["title"].casefold(),
        ).strip()
        title_key = (normalized_title, article["source"].casefold())

        duplicate = (
            articles_by_url.get(normalized_url)
            or articles_by_title.get(title_key)
        )
        if duplicate:
            merge_article_metadata(duplicate, article)
            continue

        unique_articles.append(article)
        articles_by_url[normalized_url] = article
        articles_by_title[title_key] = article

    pre_cap_distribution = candidate_distribution(unique_articles)
    selected_articles = select_candidate_pool(
        unique_articles,
        MAX_CANDIDATES,
    )
    selected_distribution = candidate_distribution(selected_articles)

    logger.info(
        "News retrieval complete region=%s window_start=%s window_end=%s "
        "candidates_before_cap=%d candidates_selected=%d "
        "candidate_distribution_before_cap=%s "
        "candidate_distribution_selected=%s provider_successes=%s "
        "provider_failures=%d",
        region,
        start.isoformat(),
        end.isoformat(),
        len(articles),
        len(selected_articles),
        pre_cap_distribution,
        selected_distribution,
        provider_successes,
        provider_failures,
    )

    for (region_name, provider), count in selected_distribution.items():
        logger.info(
            "News candidates selected region=%s provider=%s count=%d",
            region_name,
            provider,
            count,
        )

    if not any(provider_successes.values()):
        raise RuntimeError("All news discovery providers failed")

    return selected_articles
