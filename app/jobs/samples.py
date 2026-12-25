from datetime import date, datetime

from app.domain.analysis import Market, StockReport

SAMPLES: dict[Market, StockReport] = {
    "US": StockReport(
        workflow_node="stock_analysis",
        market="US",
        symbol="AAPL",
        trading_date=date(2025, 1, 3),
        timezone="America/New_York",
        currency="USD",
        data_as_of=datetime.fromisoformat("2025-01-03T16:00:00-05:00"),
        summary="미국 시장 기준일의 고정 샘플 보고서입니다.",
    ),
    "KR": StockReport(
        workflow_node="stock_analysis",
        market="KR",
        symbol="005930",
        trading_date=date(2025, 1, 3),
        timezone="Asia/Seoul",
        currency="KRW",
        data_as_of=datetime.fromisoformat("2025-01-03T15:30:00+09:00"),
        summary="한국 시장 기준일의 고정 샘플 보고서입니다.",
    ),
}
