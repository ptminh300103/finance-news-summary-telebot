import os
import unittest
from unittest.mock import AsyncMock, patch

from briefing_formatter import (
    format_event,
    format_observed,
    format_outlook,
)


class CrossAssetOutlookTests(unittest.TestCase):
    # ----- render directional arrows and mixed causal explanations -----
    def test_outlook_uses_directional_arrows_and_mechanisms(self):
        lines = format_outlook([
            {
                "asset_class": "Rates",
                "asset": "US 2Y yield",
                "direction": "up",
                "reason": (
                    "New policy path → expected short rates ↑ → "
                    "yield reprices higher."
                ),
            },
            {
                "asset_class": "FX",
                "asset": "USD",
                "direction": "mixed",
                "reason": (
                    "Yield support → demand ↑; risk aversion → "
                    "funding demand shifts elsewhere."
                ),
            },
            {
                "asset_class": "Rates",
                "asset": "Long bond price",
                "direction": "down",
                "reason": "Term premium ↑ → bond price ↓.",
            },
        ])

        self.assertIn("US 2Y yield ↑", lines[0])
        self.assertIn("New policy path →", lines[0])
        self.assertIn("USD ↔ Mixed", lines[1])
        self.assertIn("risk aversion", lines[1])
        self.assertIn("Long bond price ↓", lines[2])

    # ----- retain evidence-gated observed reaction formatting -----
    def test_observed_reactions_remain_separate_and_unchanged(self):
        lines = format_observed([{
            "asset_class": "Rates",
            "asset": "US 2Y yield",
            "direction": "up",
            "movement": "+4 basis points",
            "observed_at": "2026-12-01 09:00 UTC",
            "evidence": "Source reported the move",
        }])

        self.assertIn("US 2Y yield ↑ +4 basis points", lines[0])
        self.assertIn("2026-12-01 09:00 UTC", lines[0])

    # ----- keep complete event messages within telegram size limits -----
    def test_long_event_is_bounded_and_preserves_section_headings(self):
        event = {
            "headline": "H" * 1000,
            "news": "N" * 2000,
            "expectations": "E" * 1000,
            "observed_reactions": [{
                "asset_class": "Rates",
                "asset": "Treasury yield",
                "direction": "up",
                "movement": "M" * 500,
                "observed_at": "T" * 500,
                "evidence": "Source",
            } for _ in range(5)],
            "outlook": [{
                "asset_class": "Markets",
                "asset": f"Instrument {index}",
                "direction": "mixed",
                "reason": "Mechanism → " + "R" * 500,
            } for index in range(5)],
            "uncertainty": "U" * 1000,
            "sources": [{
                "source": "Publisher",
                "url": "https://example.com/story",
            }],
        }

        message = format_event(event, 1)

        self.assertLessEqual(len(message), 4096)
        self.assertIn("Market reaction so far", message)
        self.assertIn("Cross-Asset Outlook", message)
        self.assertIn("Source: Publisher", message)


class AnalysisPromptTests(unittest.IsolatedAsyncioTestCase):
    # ----- check one general prompt across varied macro scenarios -----
    async def test_prompt_derives_mechanisms_across_diverse_events(self):
        scenarios = [
            "Unexpected disruption to global LNG supply",
            "China announces support for property financing",
            "A European sovereign receives a credit downgrade",
            "A regional bank reports deposit outflows",
            "Taiwan intervenes in foreign exchange markets",
        ]

        with patch.dict(os.environ, {"OPENAI_API_KEY": "unit-test-key"}):
            from market_analyzer import build_analysis_prompt

        for event_name in scenarios:
            prompt = build_analysis_prompt(
                {"event": event_name},
                "global",
                [{"title": "Reporting"}],
                "Research notes",
            )
            self.assertIn(event_name, prompt)
            self.assertIn("expectations already reflected", prompt)
            self.assertIn("specific instruments", prompt)
            self.assertIn("15-30 words", prompt)
            self.assertIn("2-5 causal steps", prompt)
            self.assertIn("direction \"mixed\"", prompt)
            self.assertIn("bond measure is its price or", prompt)
            self.assertIn("fixed mapping", prompt)
            self.assertNotIn("Hawkish Fed → USD up", prompt)

    # ----- preserve verified market reactions through analysis output -----
    async def test_analysis_keeps_observed_reactions_evidence_gated(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "unit-test-key"}):
            import market_analyzer

        event = {
            "event": "Unexpected policy decision",
            "articles": [{
                "title": "Policy decision",
                "description": "Decision summary",
                "source": "Example source",
                "published_at": "2026-12-01T01:00:00+00:00",
                "url": "https://example.com/policy",
            }],
        }
        response = type("Response", (), {
            "choices": [type("Choice", (), {
                "message": type("Message", (), {
                    "content": (
                        '{"headline":"Policy decision",'
                        '"news":"A policy decision was announced.",'
                        '"observed_reactions":[{"asset_class":"Rates",'
                        '"asset":"US 2Y yield","direction":"up",'
                        '"movement":"+4 basis points",'
                        '"observed_at":"2026-12-01 01:30 UTC",'
                        '"evidence":"Cited reporting"}],'
                        '"outlook":[],"uncertainty":""}'
                    )
                })()
            })()]
        })()

        with (
            patch.object(
                market_analyzer,
                "research_event",
                new=AsyncMock(return_value={
                    "text": "Verified market report",
                    "sources": [],
                }),
            ),
            patch.object(
                market_analyzer.client.chat.completions,
                "create",
                new=AsyncMock(return_value=response),
            ),
        ):
            result = await market_analyzer.analyze_event(event)

        self.assertEqual(len(result["observed_reactions"]), 1)
        self.assertEqual(
            result["observed_reactions"][0]["movement"],
            "+4 basis points",
        )
        self.assertEqual(
            market_analyzer.normalize_observed(
                [{"asset": "Yield", "movement": "up"}],
                research_available=False,
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
