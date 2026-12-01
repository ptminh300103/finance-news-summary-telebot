import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch


class NewsRankerTests(unittest.IsolatedAsyncioTestCase):
    # ----- rank global events without using article counts as impact -----
    async def test_ranking_accepts_cross_region_events_and_global_scores(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "unit-test-key"}):
            from news_ranker import rank_events, client

        events = [
            {
                "event": "US market update",
                "articles": [
                    {
                        "title": f"US report {index}",
                        "description": "",
                        "source": "US source",
                        "published_at": "2026-12-01T00:00:00+00:00",
                        "discovery_regions": ["North America"],
                    }
                    for index in range(5)
                ],
            },
            {
                "event": "Japan policy surprise",
                "articles": [{
                    "title": "Japan policy surprise",
                    "description": "",
                    "source": "Japan source",
                    "published_at": "2026-12-01T00:00:00+00:00",
                    "discovery_regions": ["East Asia"],
                }],
            },
        ]
        response = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content=json.dumps({
                    "rankings": [
                        {"id": 0, "impact": 40, "breadth": 40,
                         "surprise": 40, "timeliness": 80,
                         "reliability": 80},
                        {"id": 1, "impact": 95, "breadth": 90,
                         "surprise": 90, "timeliness": 90,
                         "reliability": 80},
                    ]
                }))
            )]
        )

        with patch.object(
            client.chat.completions,
            "create",
            new=AsyncMock(return_value=response),
        ) as create:
            ranked = await rank_events(events, region="global", limit=5)

        self.assertEqual(ranked[0]["event"], "Japan policy surprise")
        self.assertEqual(len(ranked), 2)
        prompt = create.await_args.kwargs["messages"][0]["content"]
        self.assertIn("Do not use article volume", prompt)
        submitted = json.loads(
            create.await_args.kwargs["messages"][1]["content"]
        )
        self.assertEqual(submitted["region"], "global")
        self.assertEqual(
            submitted["events"][1]["articles"][0]["discovery_regions"],
            ["East Asia"],
        )


if __name__ == "__main__":
    unittest.main()
