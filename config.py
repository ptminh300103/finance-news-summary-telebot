
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parent / ".env")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# ----- configure the web search model -----
SEARCH_MODEL = os.getenv(
    "OPENAI_SEARCH_MODEL",
    "gpt-4.1-mini",
)

TIMEZONE = ZoneInfo("Asia/Singapore")
BRIEFING_HOUR = 8
BRIEFING_MINUTE = 0

MAX_CANDIDATES = 120
MAX_EVENTS = 10
DEFAULT_STORIES = 5

REGIONS = {
    "global": {
        "label": "Global",
        "queries": [
            '"Federal Reserve" OR ECB OR "Bank of Japan" OR "central bank"',
            'inflation OR CPI OR GDP OR employment OR "jobs report"',
            '"Treasury yields" OR "government bonds" OR currencies OR forex',
            'oil OR OPEC OR gold OR commodities OR energy',
            'tariffs OR trade OR geopolitics OR "financial stability"',
        ],
        "locale": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
    },
    "singapore": {
        "label": "Singapore",
        "queries": [
            'Singapore AND (MAS OR inflation OR GDP OR economy)',
            '(Singapore dollar OR SGD OR "Straits Times Index")',
            'Singapore AND (trade OR exports OR banking OR property)',
        ],
        "locale": {"hl": "en-SG", "gl": "SG", "ceid": "SG:en"},
    },
    "china": {
        "label": "China",
        "queries": [
            'China AND (PBOC OR inflation OR GDP OR stimulus)',
            '(Chinese yuan OR renminbi OR "Chinese stocks")',
            'China AND (property OR exports OR trade OR tariffs)',
        ],
        "locale": {"hl": "en-US", "gl": "CN", "ceid": "CN:en"},
    },
    "japan": {
        "label": "Japan",
        "queries": [
            '("Bank of Japan" OR BOJ) AND (rates OR policy OR bonds)',
            '(Japanese yen OR JGB OR Nikkei OR "Japanese stocks")',
            'Japan AND (inflation OR GDP OR wages OR trade)',
        ],
        "locale": {"hl": "en-US", "gl": "JP", "ceid": "JP:en"},
    },
    "taiwan": {
        "label": "Taiwan",
        "queries": [
            'Taiwan AND (economy OR exports OR inflation OR "central bank")',
            '(Taiwan dollar OR TWD OR "Taiwan stocks")',
            '(TSMC OR Taiwan) AND (semiconductors OR technology OR exports)',
        ],
        "locale": {"hl": "en-US", "gl": "TW", "ceid": "TW:en"},
    },
    "us": {
        "label": "United States",
        "queries": [
            '("Federal Reserve" OR Fed) AND (rates OR policy OR Treasury)',
            '(US CPI OR US inflation OR payrolls OR "US GDP" OR jobs)',
            '("US Treasury yields" OR dollar OR "S&P 500" OR Nasdaq)',
        ],
        "locale": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
    },
    "europe": {
        "label": "Europe",
        "queries": [
            '("European Central Bank" OR ECB) AND (rates OR policy)',
            '(eurozone OR Europe) AND (inflation OR GDP OR PMI)',
            '(euro OR "European stocks" OR "Bund yields" OR "European bonds")',
        ],
        "locale": {"hl": "en-GB", "gl": "GB", "ceid": "GB:en"},
    },
}

GLOBAL_NEWS_EDITIONS = [
    {
        "name": "United States",
        "coverage_region": "North America",
        "locale": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
        "queries": REGIONS["global"]["queries"],
    },
    {
        "name": "Canada",
        "coverage_region": "North America",
        "locale": {"hl": "en-CA", "gl": "CA", "ceid": "CA:en"},
        "queries": [
            '"Bank of Canada" OR Canada inflation OR GDP OR CAD OR bonds',
            'Canada OR Canadian markets OR energy OR trade OR commodities',
        ],
    },
    {
        "name": "United Kingdom",
        "coverage_region": "Europe",
        "locale": {"hl": "en-GB", "gl": "GB", "ceid": "GB:en"},
        "queries": [
            'ECB OR eurozone OR Germany OR France OR European inflation OR bonds',
            '"Bank of England" OR UK inflation OR gilt yields OR sterling OR PMI',
        ],
    },
    {
        "name": "Germany",
        "coverage_region": "Europe",
        "locale": {"hl": "de-DE", "gl": "DE", "ceid": "DE:de"},
        "queries": [
            'EZB OR Inflation OR Konjunktur OR Anleihen OR DAX OR Energiepreise',
        ],
    },
    {
        "name": "France",
        "coverage_region": "Europe",
        "locale": {"hl": "fr-FR", "gl": "FR", "ceid": "FR:fr"},
        "queries": [
            'BCE OR inflation OR économie OR obligations OR CAC 40 OR énergie',
        ],
    },
    {
        "name": "Japan",
        "coverage_region": "East Asia",
        "locale": {"hl": "ja-JP", "gl": "JP", "ceid": "JP:ja"},
        "queries": [
            '日銀 OR 日本銀行 OR 経済 OR 物価 OR 円 OR 国債 OR 株価',
            '日本 OR 貿易 OR 賃金 OR GDP OR 半導体 OR 市場',
        ],
    },
    {
        "name": "China",
        "coverage_region": "East Asia",
        "locale": {"hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"},
        "queries": [
            '中国 OR 人民银行 OR 经济 OR 通胀 OR 房地产 OR 人民币 OR 股市',
            '中国 OR 贸易 OR 出口 OR 债券 OR 利率 OR 能源 OR 市场',
        ],
    },
    {
        "name": "Taiwan",
        "coverage_region": "East Asia",
        "locale": {"hl": "zh-TW", "gl": "TW", "ceid": "TW:zh-Hant"},
        "queries": [
            '台灣 OR 台灣經濟 OR 台灣央行 OR 通膨 OR 台幣 OR 股市 OR 債券',
            '台灣 OR 半導體 OR 台積電 OR 出口 OR 貿易 OR 市場',
        ],
    },
    {
        "name": "South Korea",
        "coverage_region": "East Asia",
        "locale": {"hl": "ko-KR", "gl": "KR", "ceid": "KR:ko"},
        "queries": [
            '한국은행 OR 경제 OR 물가 OR 환율 OR 주식 OR 채권 OR 금리',
            '한국 OR 무역 OR 수출 OR 반도체 OR 에너지 OR 시장',
        ],
    },
    {
        "name": "Singapore",
        "coverage_region": "Southeast Asia",
        "locale": {"hl": "en-SG", "gl": "SG", "ceid": "SG:en"},
        "queries": REGIONS["singapore"]["queries"],
    },
]

GLOBAL_COVERAGE_ORDER = [
    "North America",
    "Europe",
    "East Asia",
    "Southeast Asia",
    "Global",
]

OFFICIAL_RSS_REGIONS = {
    "Federal Reserve": "North America",
    "European Central Bank": "Europe",
    "Bank of Japan": "East Asia",
    "Bank of England": "Europe",
}

OFFICIAL_RSS_FEEDS = {
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
    "European Central Bank": "https://www.ecb.europa.eu/rss/press.html",
    "Bank of Japan": "https://www.boj.or.jp/en/rss/whatsnew.xml",
    "Bank of England": "https://www.bankofengland.co.uk/rss/news",
}

GDELT_QUERIES = {
    "global": [
        '("central bank" OR inflation OR GDP OR employment OR "interest rate")',
        '(markets OR bonds OR currencies OR oil OR trade OR tariffs)',
    ],
    "singapore": [
        '(Singapore OR MAS OR SGD OR "Straits Times Index")',
        '("central bank" OR inflation OR bonds OR oil OR trade OR markets)',
    ],
    "china": [
        '(China OR PBOC OR yuan OR renminbi OR "Chinese stocks")',
        '("central bank" OR inflation OR bonds OR oil OR tariffs OR markets)',
    ],
    "japan": [
        '(Japan OR BOJ OR yen OR Nikkei OR JGB)',
        '("central bank" OR inflation OR bonds OR oil OR trade OR markets)',
    ],
    "taiwan": [
        '(Taiwan OR TSMC OR TWD OR semiconductors)',
        '("central bank" OR inflation OR bonds OR oil OR trade OR markets)',
    ],
    "us": [
        '("United States" OR "Federal Reserve" OR Treasury OR dollar)',
        '("central bank" OR inflation OR bonds OR oil OR tariffs OR markets)',
    ],
    "europe": [
        '(Europe OR eurozone OR ECB OR euro OR Bund)',
        '("central bank" OR inflation OR bonds OR oil OR trade OR markets)',
    ],
}


# ----- validate required credentials -----
def validate_config():
    missing = [
        name for name, value in {
            "OPENAI_API_KEY": OPENAI_API_KEY,
            "TELEGRAM_TOKEN": TELEGRAM_TOKEN,
        }.items()
        if not value
    ]

    if missing:
        raise ValueError(
            "Missing environment variables: " + ", ".join(missing)
        )
