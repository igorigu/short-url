from datetime import datetime, timedelta
from urllib.parse import urlsplit

import numpy as np
import pandas as pd

from app.schemas import DATE_FORMAT

MAX_DAYS_IN_CHART = 90

_BOT_PATTERN = (
    r"bot|crawl|spider|slurp|preview|facebookexternalhit|whatsapp|telegram|discord|skype"
    r"|curl|wget|python-requests|httpx|aiohttp|go-http|okhttp|java/|headless|lighthouse"
)

COLUMNS = ["clicked_at", "referrer", "user_agent", "visitor_hash", "via"]


def empty_clicks() -> pd.DataFrame:
    return pd.DataFrame(columns=COLUMNS)


def _classify(ua: pd.Series, rules: list[tuple[str, str]], default: str) -> pd.Series:
    conditions = [ua.str.contains(pattern, regex=True) for pattern, _ in rules]
    labels = [label for _, label in rules]
    return pd.Series(np.select(conditions, labels, default=default), index=ua.index)


def _referrer_domain(referrer: str) -> str:
    if not referrer:
        return "Direto"
    host = (urlsplit(referrer).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host or "Direto"


def _counts(series: pd.Series, total: int) -> list[dict]:
    if total == 0:
        return []
    counts = series.value_counts()
    return [
        {"name": str(name), "clicks": int(n), "percent": round(n * 100 / total, 1)}
        for name, n in counts.items()
    ]


def enrich(clicks: pd.DataFrame) -> pd.DataFrame:
    df = clicks.copy()
    if "visitor_hash" not in df:
        df["visitor_hash"] = None
    if "via" not in df:
        df["via"] = None
    df["clicked_at"] = pd.to_datetime(df["clicked_at"])
    df["day"] = df["clicked_at"].dt.normalize()
    ua = df["user_agent"].fillna("").astype(str).str.lower()

    df["is_bot"] = ua.str.contains(_BOT_PATTERN, regex=True) | (ua == "")
    df["device"] = _classify(
        ua,
        [(r"ipad|tablet|android(?!.*mobile)", "Tablet"), (r"mobi|iphone|ipod|android", "Celular")],
        "Computador",
    )
    df["browser"] = _classify(
        ua,
        [
            (r"edg/|edga/|edgios/", "Edge"),
            (r"opr/|opera", "Opera"),
            (r"samsungbrowser", "Samsung Internet"),
            (r"firefox|fxios", "Firefox"),
            (r"chrome|crios|chromium", "Chrome"),
            (r"safari", "Safari"),
        ],
        "Outro",
    )
    df["os"] = _classify(
        ua,
        [
            (r"windows", "Windows"),
            (r"android", "Android"),
            (r"iphone|ipad|ipod", "iOS"),
            (r"cros", "ChromeOS"),
            (r"mac os x|macintosh", "macOS"),
            (r"linux", "Linux"),
        ],
        "Outro",
    )
    df["source"] = df["referrer"].fillna("").astype(str).map(_referrer_domain)
    df.loc[df["via"].astype("object").eq("qr"), "source"] = "QR Code"

    hashes = df["visitor_hash"].astype("object")
    missing = hashes.isna()
    hashes[missing] = [f"sem-codigo-{i}" for i in df.index[missing]]
    df["visitor"] = df["day"].dt.strftime("%Y-%m-%d") + ":" + hashes.astype(str)
    return df


def humans_only(df: pd.DataFrame) -> pd.DataFrame:
    return df[~df["is_bot"].astype(bool)] if len(df) else df


def build_stats(
    clicks: pd.DataFrame, created_at: datetime, expires_at: datetime, now: datetime
) -> dict:
    df = enrich(clicks) if len(clicks) else pd.DataFrame(columns=COLUMNS + ["is_bot"])
    humans = humans_only(df)
    total = len(humans)
    bots = len(df) - total
    visitors = int(humans["visitor"].nunique()) if total else 0

    end_day = min(now, expires_at).date()
    start_day = max(created_at.date(), end_day - timedelta(days=MAX_DAYS_IN_CHART - 1))
    all_days = pd.date_range(start_day, end_day, freq="D")
    if total:
        per_day = humans.groupby("day").agg(clicks=("visitor", "size"), visitors=("visitor", "nunique"))
    else:
        per_day = pd.DataFrame(columns=["clicks", "visitors"], dtype="int64")
    per_day = per_day.reindex(all_days, fill_value=0)

    per_hour = (
        humans.groupby(humans["clicked_at"].dt.hour).size() if total else pd.Series(dtype="int64")
    ).reindex(range(24), fill_value=0)

    active_days = max(1, len(pd.date_range(created_at.date(), end_day, freq="D")))

    return {
        "totalClicks": total,
        "uniqueVisitors": visitors,
        "botClicks": bots,
        "firstClickAt": humans["clicked_at"].min().strftime(DATE_FORMAT) if total else None,
        "lastClickAt": humans["clicked_at"].max().strftime(DATE_FORMAT) if total else None,
        "averagePerDay": round(total / active_days, 2),
        "peakHour": int(per_hour.idxmax()) if total else None,
        "clicksByDay": [
            {"date": day.strftime("%Y-%m-%d"), "clicks": int(row.clicks), "visitors": int(row.visitors)}
            for day, row in per_day.iterrows()
        ],
        "clicksByHour": [{"hour": int(h), "clicks": int(n)} for h, n in per_hour.items()],
        "devices": _counts(humans["device"], total) if total else [],
        "browsers": _counts(humans["browser"], total) if total else [],
        "operatingSystems": _counts(humans["os"], total) if total else [],
        "referrers": _counts(humans["source"], total) if total else [],
    }
