from pydantic import BaseModel, Field, field_validator

MAX_MINUTES = 525_600

DATE_FORMAT = "%d-%m-%Y %H:%M:%S"


class UrlRequest(BaseModel):
    url: str = Field(
        description="URL original a ser encurtada",
        examples=["https://www.example.com"],
        json_schema_extra={"maxLength": 2048},
    )
    minutes: int | None = Field(
        default=None,
        description="Tempo de expiração em minutos. Opcional: sem ele vale o padrão "
        "(DEFAULT_EXPIRATION_MINUTES, 7 dias se não configurado).",
        examples=[60],
        json_schema_extra={"minimum": 1, "maximum": MAX_MINUTES},
    )

    @field_validator("url")
    @classmethod
    def _url_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("The original URL is required")
        if len(value) > 2048:
            raise ValueError("The URL must have at most 2048 characters")
        return value

    @field_validator("minutes")
    @classmethod
    def _minutes_range(cls, value: int | None) -> int | None:
        if value is None:
            return None
        if value < 1:
            raise ValueError("The expiration time must be at least 1 minute")
        if value > MAX_MINUTES:
            raise ValueError(f"The expiration time must be at most {MAX_MINUTES} minutes")
        return value


class UrlResponse(BaseModel):
    shortUrl: str
    expiresAt: str = Field(description="Formato dd-MM-yyyy HH:mm:ss (horário de São Paulo)")
    minutes: int


class ShortenResponse(UrlResponse):
    shortCode: str
    statsKey: str


class CountItem(BaseModel):
    name: str
    clicks: int
    percent: float


class DayCount(BaseModel):
    date: str = Field(description="AAAA-MM-DD")
    clicks: int
    visitors: int = Field(description="Pessoas diferentes nesse dia")


class HourCount(BaseModel):
    hour: int
    clicks: int


class StatsResponse(BaseModel):
    shortUrl: str
    originalUrl: str
    createdAt: str
    expiresAt: str
    expired: bool
    totalClicks: int = Field(description="Cliques de pessoas (sem robôs)")
    uniqueVisitors: int = Field(
        description="Pessoas diferentes (estimativa): visitantes distintos por dia, somados no período"
    )
    botClicks: int = Field(description="Acessos de robôs e pré-visualizações (WhatsApp, Slack...)")
    firstClickAt: str | None
    lastClickAt: str | None
    averagePerDay: float
    peakHour: int | None
    clicksByDay: list[DayCount]
    clicksByHour: list[HourCount]
    devices: list[CountItem]
    browsers: list[CountItem]
    operatingSystems: list[CountItem]
    referrers: list[CountItem]
