import asyncio
import os
import unittest
from unittest.mock import AsyncMock, patch


class BriefingSpeedTests(unittest.IsolatedAsyncioTestCase):
    # ----- run selected event analysis tasks concurrently -----
    async def test_selected_events_are_analyzed_in_parallel(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "unit-test-key"}):
            import briefing_service

        cache_key = ("singapore", 1, 5)
        briefing_service.CACHE.pop(cache_key, None)
        events = [
            {"event": f"Event {index}", "articles": []}
            for index in range(5)
        ]
        active_tasks = 0
        peak_tasks = 0

        # ----- record overlapping analysis tasks in this event loop -----
        async def analyze(event, region):
            nonlocal active_tasks, peak_tasks
            active_tasks += 1
            peak_tasks = max(peak_tasks, active_tasks)
            await asyncio.sleep(0.02)
            active_tasks -= 1
            return {
                "headline": event["event"],
                "news": "News",
                "observed_reactions": [],
                "outlook": [],
                "sources": [],
            }

        with (
            patch.object(briefing_service, "fetch_news", return_value=[{}]),
            patch.object(
                briefing_service,
                "group_events",
                new=AsyncMock(return_value=events),
            ),
            patch.object(
                briefing_service,
                "rank_events",
                new=AsyncMock(return_value=events),
            ),
            patch.object(briefing_service, "analyze_event", side_effect=analyze),
            patch.object(
                briefing_service,
                "format_briefing",
                return_value=["ready"],
            ),
        ):
            result = await briefing_service.generate_briefing(
                region="singapore",
                days=1,
                limit=5,
            )

        self.assertEqual(result, ["ready"])
        self.assertEqual(peak_tasks, 5)


if __name__ == "__main__":
    unittest.main()
