from datetime import date
from decimal import Decimal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)


class Bar(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    symbol: str
    bar_date: date = Field(alias="t")
    open: Decimal = Field(alias="o", gt=0)
    high: Decimal = Field(alias="h", gt=0)
    low: Decimal = Field(alias="l", gt=0)
    close: Decimal = Field(alias="c", gt=0)
    volume: int = Field(alias="v", ge=0)

    @field_validator("bar_date", mode="before")
    @classmethod
    def date_part_only(cls, value):
        # Alpaca sends midnight New York time as UTC, e.g. 2024-01-02T05:00:00Z
        return value[:10] if isinstance(value, str) else value

    @model_validator(mode="after")
    def check_price_ranges(self):
        if self.high < self.low:
            raise ValueError("high is below low")
        if self.high < max(self.open, self.close):
            raise ValueError("high is below open or close")
        if self.low > min(self.open, self.close):
            raise ValueError("low is above open or close")
        return self


def _reason(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or 'record'}: {e['msg']}"
        for e in exc.errors()
    )


def validate_bars(symbol: str, raw_bars: list[dict]) -> tuple[list[Bar], list[dict]]:
    valid: list[Bar] = []
    rejected: list[dict] = []
    seen: set[date] = set()

    for raw in raw_bars:
        try:
            bar = Bar.model_validate({**raw, "symbol": symbol})
        except ValidationError as exc:
            rejected.append({"symbol": symbol, "record": raw, "reason": _reason(exc)})
            continue
        if bar.bar_date in seen:
            rejected.append(
                {"symbol": symbol, "record": raw, "reason": "duplicate (symbol, date)"}
            )
            continue
        seen.add(bar.bar_date)
        valid.append(bar)

    return valid, rejected
