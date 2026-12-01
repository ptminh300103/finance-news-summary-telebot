
import json
from openai import AsyncOpenAI

from config import MODEL


client = AsyncOpenAI()


# ----- group articles by underlying market event -----
async def group_events(articles):
    if not articles:
        return []

    article_data = [
        {
            "id": index,
            "title": article["title"],
            "description": article["description"][:500],
            "source": article["source"],
            "published_at": article["published_at"],
            "timestamp_type": article.get(
                "timestamp_type",
                "published",
            ),
            "source_type": article.get("source_type", "news"),
            "discovery_regions": article.get("discovery_regions", []),
        }
        for index, article in enumerate(articles)
    ]

    response = await client.chat.completions.create(
        model=MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": """
Group news articles covering the same underlying event.

Rules:
- Group only articles about the same factual development.
- Different events affecting the same market remain separate.
- Do not invent events or facts.
- A timestamp marked indexed_at is when GDELT saw an article,
  not a verified publisher publication time.
- A timestamp marked updated is not necessarily first publication.
- Every group must reference valid article IDs.
- Do not include an article in multiple groups.
- Include all relevant articles.
- Return JSON only.

Format:
{
  "groups": [
    {
      "event": "Concise factual event title",
      "article_ids": [0, 2, 5]
    }
  ]
}
""",
            },
            {
                "role": "user",
                "content": json.dumps(article_data),
            },
        ],
    )

    result = json.loads(
        response.choices[0].message.content
    )

    groups = []
    used = set()

    for group in result.get("groups", []):
        ids = group.get("article_ids", [])

        valid_ids = []

        for article_id in ids:
            if not isinstance(article_id, int):
                continue

            if not 0 <= article_id < len(articles):
                continue

            if article_id in used:
                continue

            valid_ids.append(article_id)
            used.add(article_id)

        if not valid_ids:
            continue

        groups.append({
            "event": str(group.get("event", "")).strip(),
            "articles": [articles[i] for i in valid_ids],
        })

    # Preserve articles omitted by the model
    for index, article in enumerate(articles):
        if index not in used:
            groups.append({
                "event": article["title"],
                "articles": [article],
            })

    return groups
