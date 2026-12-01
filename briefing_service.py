
import asyncio
import logging
import time

from config import (
    DEFAULT_STORIES,
    MAX_EVENTS,
    REGIONS,
)

from news_fetcher import fetch_news
from event_grouper import group_events
from news_ranker import rank_events
from market_analyzer import analyze_event
from briefing_formatter import format_briefing


logger = logging.getLogger(__name__)

CACHE_SECONDS = 30 * 60
CACHE = {}

MAX_CONCURRENT_EVENT_ANALYSIS = 5


class NoRecentNewsError(RuntimeError):
    """Raised when retrieval succeeds without qualifying recent news."""


# ----- generate or retrieve a cached market briefing -----
async def generate_briefing(region="global", days=1, limit=None):
    briefing_started_at = time.monotonic()
    if region not in REGIONS:
        raise ValueError("Unsupported region")

    if type(days) is not int or not 1 <= days <= 30:
        raise ValueError("Days must be between 1 and 30")

    if limit is None:
        limit = DEFAULT_STORIES

    limit = max(1, min(limit, MAX_EVENTS))

    cache_key = (region, days, limit)
    cached = CACHE.get(cache_key)

    if cached:
        if time.monotonic() - cached["time"] < CACHE_SECONDS:
            logger.info(
                "Using cached briefing for %s",
                region,
            )
            return cached["messages"]

    # ----- retrieve recent articles from free discovery providers -----
    stage_started_at = time.monotonic()
    articles = await asyncio.to_thread(
        fetch_news,
        region,
        days,
    )
    logger.info(
        "Briefing stage complete stage=retrieval elapsed_seconds=%.2f",
        time.monotonic() - stage_started_at,
    )

    if not articles:
        raise NoRecentNewsError(
            "News discovery providers completed, but no articles met "
            "the requested recency and regional relevance filters."
        )

    logger.info(
        "Retrieved %d articles for %s",
        len(articles),
        region,
    )

    # ----- group related articles into distinct events -----
    stage_started_at = time.monotonic()
    events = await group_events(articles)
    logger.info(
        "Briefing stage complete stage=grouping elapsed_seconds=%.2f",
        time.monotonic() - stage_started_at,
    )

    if not events:
        raise RuntimeError(
            "No distinct market events were identified"
        )

    # ----- rank events by market significance -----
    stage_started_at = time.monotonic()
    ranked = await rank_events(
        events,
        region=region,
        limit=limit,
    )
    logger.info(
        "Briefing stage complete stage=ranking elapsed_seconds=%.2f",
        time.monotonic() - stage_started_at,
    )

    if not ranked:
        raise RuntimeError(
            "No market events qualified for the briefing"
        )

    logger.info(
        "Selected %d market-moving events",
        len(ranked),
    )

    # ----- research and analyze selected events -----
    semaphore = asyncio.Semaphore(
        MAX_CONCURRENT_EVENT_ANALYSIS
    )

    # ----- analyze one event with limited concurrency -----
    async def analyze_one(event):
        event_started_at = time.monotonic()
        async with semaphore:
            result = await analyze_event(
                event,
                region=region,
            )
            logger.info(
                "Event analysis complete elapsed_seconds=%.2f",
                time.monotonic() - event_started_at,
            )
            return result

    stage_started_at = time.monotonic()
    results = await asyncio.gather(
        *(
            analyze_one(event)
            for event in ranked
        ),
        return_exceptions=True,
    )
    logger.info(
        "Briefing stage complete stage=analysis elapsed_seconds=%.2f "
        "concurrency=%d events=%d",
        time.monotonic() - stage_started_at,
        MAX_CONCURRENT_EVENT_ANALYSIS,
        len(ranked),
    )

    analyses = []

    for result in results:
        if isinstance(result, BaseException):
            logger.error(
                "Event analysis failed: %s",
                result,
            )
            continue

        analyses.append(result)

    if not analyses:
        raise RuntimeError(
            "All cross-asset analyses failed"
        )

    # ----- format the telegram briefing -----
    messages = format_briefing(
        analyses,
        region_label=REGIONS[region]["label"],
        period=days,
    )

    # ----- cache the completed briefing -----
    CACHE[cache_key] = {
        "time": time.monotonic(),
        "messages": messages,
    }

    logger.info(
        "Briefing complete region=%s elapsed_seconds=%.2f",
        region,
        time.monotonic() - briefing_started_at,
    )

    return messages
