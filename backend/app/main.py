from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime
from typing import Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .india_data import IST, NSE_UNIVERSE, calculate_indian_charges, get_india_market_status, normalize_symbol
from .market_service import fetch_chart_df, fetch_india_vix, fetch_indian_indices, fetch_quotes_batch, search_indian_stocks
from .news_service import fetch_news
from .portfolio_engine import (
    analyze_full_portfolio,
    compute_investment_comparison,
    delete_holding,
    execute_paper_trade,
    get_account_state,
    get_api_keys,
    init_db,
    replace_portfolio_from_upload,
    reset_account,
    save_settings,
    upsert_holding_direct,
)
from .profile_ctx import CURRENT_PROFILE_ID, get_active_profile_id, sanitize_profile_id
from .quant_engine import analyze_stock
from .profile_ctx import CURRENT_PROFILE_ID, get_active_profile_id, sanitize_profile_id
from .options_engine import (
    OPTION_UNDERLYINGS,
    close_option_position,
    evaluate_custom_option,
    execute_option_paper_order,
    fetch_option_chain,
    generate_option_picks,
    get_options_portfolio,
    init_options_db,
    reset_options_account,
    scan_top_option_picks,
)
from .screener_service import advise_stock, get_top_picks
from .screenshot_service import analyze_uploaded_holdings, scan_portfolio_screenshot
from .universe_service import load_full_nse_universe, query_nse_universe

load_dotenv()

app = FastAPI(title="BazaarSense — India Paper Trading & Portfolio Intelligence API", version="1.0.0")

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def profile_and_embed_middleware(request: Request, call_next):
    raw_pid = request.headers.get("X-Profile-Id") or request.query_params.get("profile_id") or "default"
    token = CURRENT_PROFILE_ID.set(sanitize_profile_id(raw_pid))
    try:
        response = await call_next(request)
        # Allow embedding seamlessly inside Google Sites / Notion / iframes
        response.headers["Content-Security-Policy"] = "frame-ancestors *"
        if "X-Frame-Options" in response.headers:
            del response.headers["X-Frame-Options"]
        response.headers["X-Active-Profile"] = get_active_profile_id()
        if request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response
    finally:
        CURRENT_PROFILE_ID.reset(token)


@app.on_event("startup")
def on_startup():
    init_db()
    init_options_db()


# --- Request Models ---

class TradeRequest(BaseModel):
    symbol: str
    side: str = "BUY"
    quantity: float
    price: Optional[float] = None
    product: str = "CNC"
    stop_loss: Optional[float] = None
    target_price: Optional[float] = None
    strategy: str = "Combined Trend+S/R+RSI+SMA"
    entry_reason: str = ""
    plan_followed: bool = True
    mistake_tag: str = ""
    key_learning: str = ""


class ImportHoldingRequest(BaseModel):
    symbol: str
    quantity: float
    avg_price: float
    stop_loss: Optional[float] = None
    target_price: Optional[float] = None
    strategy: str = "Manual Import"


class ResetRequest(BaseModel):
    initial_capital: float = 100000.0
    load_demo: bool = True


class SettingsRequest(BaseModel):
    newsapi: Optional[str] = None
    gnews: Optional[str] = None
    finnhub: Optional[str] = None
    include_charges: Optional[bool] = None


class AnalyzeHoldingsRequest(BaseModel):
    holdings: List[Dict]


class SetActivePortfolioRequest(BaseModel):
    holdings: List[Dict]
    source_name: str = "Uploaded Portfolio"
    source_type: str = "csv"


class OptionOrderRequest(BaseModel):
    legs: List[Dict]
    strategy_tag: str = "Manual Option Trade"


class OptionResetRequest(BaseModel):
    initial_margin: float = 200000.0


class OptionEvaluateRequest(BaseModel):
    symbol: str
    strike: float
    opt_type: str = "CE"
    action: str = "BUY"
    lots: int = 1
    expiry: Optional[str] = None
    entry_price: Optional[float] = None


# --- Endpoints ---

@app.get("/api/health")
def health():
    return {"status": "ok", "profileId": get_active_profile_id(), "market": get_india_market_status()}


@app.get("/api/profile/me")
def profile_me():
    keys = get_api_keys()
    return {
        "profileId": get_active_profile_id(),
        "label": keys.get("profile_label") or get_active_profile_id(),
        "activeSource": keys.get("active_portfolio_source") or "Demo Portfolio",
    }


_OV_CACHE: tuple = (0.0, None)


@app.get("/api/market/overview")
def market_overview():
    global _OV_CACHE
    now = time.time()
    status = get_india_market_status()
    ov_ttl = 5 if status.get("is_open") else 30
    if _OV_CACHE[1] is not None and (now - _OV_CACHE[0]) < ov_ttl:
        return _OV_CACHE[1]
    indices = fetch_indian_indices()
    ref_syms = ["TCS.NS", "INFY.NS", "ICICIBANK.NS", "NESTLEIND.NS", "RELIANCE.NS", "HDFCBANK.NS", "SBIN.NS", "ITC.NS"]
    qmap = fetch_quotes_batch(ref_syms)
    movers = [qmap[s] for s in ref_syms if s in qmap]
    uni_count = len(load_full_nse_universe())
    from .universe_service import load_nifty500_universe
    n500_count = len(load_nifty500_universe())
    res = {
        "status": status,
        "indices": indices,
        "watchlist": movers,
        "universeCount": uni_count,
        "nifty500Count": n500_count,
    }
    _OV_CACHE = (now, res)
    return res


@app.get("/api/stocks/universe")
def stocks_universe(
    q: str = Query("", description="Search across all 2,600+ NSE listed stocks"),
    series: str = Query("EQ", description="EQ, BE, ALL"),
    sector: str = Query("ALL"),
    cap: str = Query("ALL", description="Large Cap, Mid Cap, Small Cap, ALL"),
    nifty500: bool = Query(False, description="Restrict to official NIFTY 500 constituents"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    refresh: bool = False,
):
    return query_nse_universe(q=q, series=series, sector=sector, limit=limit, offset=offset, refresh=refresh, nifty500=nifty500, cap=cap)


@app.get("/api/picks/top5")
def picks_top5(top_n: int = Query(6, ge=3, le=20), refresh: bool = False):
    try:
        api_keys = get_api_keys()
        return get_top_picks(top_n=top_n, refresh=refresh, api_keys=api_keys)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/picks/nifty500")
def picks_nifty500(
    refresh: bool = False,
    category: str = Query("overall", description="overall, largeCap, midCap, smallCap, momentum, pullback, swing, intraday, intradayLongs, intradayShorts, longTerm, defensive, avoid"),
    cap: str = Query("ALL"),
    sector: str = Query("ALL"),
    q: str = Query(""),
    limit: int = Query(500, ge=1, le=500),
):
    try:
        from .nifty500_scanner import scan_nifty500_all_categories
        scan = scan_nifty500_all_categories(force_refresh=refresh)
        rows = scan.get("allScanned", [])
        if cap and cap.upper() != "ALL":
            rows = [r for r in rows if (r.get("capCategory") or "").lower() == cap.strip().lower()]
        if sector and sector.upper() != "ALL":
            rows = [r for r in rows if sector.strip().lower() in (r.get("sector") or "").lower()]
        if q.strip():
            ql = q.strip().upper()
            rows = [r for r in rows if ql in r["short"] or ql in r["name"].upper() or ql in r.get("sector", "").upper()]
        return {
            "updatedAt": scan["updatedAt"],
            "updatedAtShort": scan.get("updatedAtShort"),
            "updatedAtEpoch": scan.get("updatedAtEpoch"),
            "latestPriceTimeIst": scan.get("latestPriceTimeIst"),
            "latestPriceTimeEpoch": scan.get("latestPriceTimeEpoch"),
            "scanSeq": scan.get("scanSeq"),
            "scanIntervalSec": scan.get("scanIntervalSec"),
            "nextScanEpoch": scan.get("nextScanEpoch"),
            "marketIsOpen": scan.get("marketIsOpen"),
            "pricesChangedCount": scan.get("pricesChangedCount", 0),
            "lastPriceChangeAt": scan.get("lastPriceChangeAt"),
            "lastPriceChangeEpoch": scan.get("lastPriceChangeEpoch"),
            "scanDurationSec": scan.get("scanDurationSec"),
            "indiaVix": scan["indiaVix"],
            "universeSource": scan.get("universeSource"),
            "totalUniverse": scan.get("totalUniverse", 500),
            "scannedCount": scan["scannedCount"],
            "signalCounts": scan.get("signalCounts", {}),
            "marketTrend": scan.get("marketTrend"),
            "breadth": scan.get("breadth"),
            "capBreadth": scan.get("capBreadth", []),
            "sectorSummary": scan.get("sectorSummary", []),
            "selectedCategory": category,
            "categoryPicks": scan["categories"].get(category, scan["categories"]["overall"]),
            "categories": scan["categories"],
            "bySector": scan.get("bySector", {}),
            "matched": len(rows),
            "allScanned": rows[:limit],
            "methodology": scan["methodology"],
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/advisor/check/{symbol}")
def advisor_check(
    symbol: str,
    capital: float = Query(100000.0, gt=0),
    risk_pct: float = Query(1.5, ge=0.5, le=5.0),
):
    try:
        api_keys = get_api_keys()
        return advise_stock(symbol=symbol, capital=capital, risk_pct=risk_pct, api_keys=api_keys)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/screenshot/scan")
async def screenshot_scan(file: UploadFile = File(...)):
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Empty file uploaded")
        fname = file.filename or "screenshot.png"
        result = scan_portfolio_screenshot(content, filename=fname)
        # Automatically save the uploaded Screenshot, CSV, OR Excel as THIS DEVICE's own fixed profile portfolio!
        if result.get("detected"):
            saved = replace_portfolio_from_upload(
                holdings=result["detected"],
                source_name=fname,
                source_type=result.get("fileType") or "image",
            )
            result["setAsDefaultPortfolio"] = True
            result["activeSource"] = saved["activeSource"]
            result["profileId"] = get_active_profile_id()
            _invalidate_pf_cache(get_active_profile_id())
        else:
            result["setAsDefaultPortfolio"] = False
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/portfolio/set-active")
def set_active_portfolio(req: SetActivePortfolioRequest):
    try:
        res = replace_portfolio_from_upload(
            holdings=req.holdings,
            source_name=req.source_name,
            source_type=req.source_type,
        )
        _invalidate_pf_cache(get_active_profile_id())
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/screenshot/analyze-holdings")
def screenshot_analyze(req: AnalyzeHoldingsRequest):
    try:
        api_keys = get_api_keys()
        return analyze_uploaded_holdings(req.holdings, api_keys=api_keys)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/backtest/backtrader/{symbol}")
def backtrader_endpoint(symbol: str, range: str = Query("2y"), cash: float = Query(100000.0, gt=0)):
    try:
        from .backtester_service import run_backtrader_comparison
        return run_backtrader_comparison(symbol=symbol, range_str=range, cash=cash)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/ml/summary")
def ml_summary():
    try:
        from .ml_engine import get_ml_summary
        return get_ml_summary()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/ml/predict/{symbol}")
def ml_predict(symbol: str):
    try:
        from .ml_engine import predict_ml_20d
        return predict_ml_20d(symbol)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/favorable-scripts")
def favorable_scripts(refresh: bool = False):
    try:
        from .intraday_swing_service import get_favorable_scripts
        return get_favorable_scripts(refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/technical/{symbol}")
def technical_analysis(symbol: str, mode: str = Query("swing", description="swing or intraday")):
    try:
        from .intraday_swing_service import get_full_technical_analysis
        return get_full_technical_analysis(symbol=symbol, mode=mode)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/india-edge/pulse")
def india_edge_pulse(refresh: bool = False):
    try:
        from .india_edge_service import get_india_edge_pulse
        return get_india_edge_pulse(refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/india-edge/tax-report")
def india_edge_tax_report():
    try:
        from .india_edge_service import get_portfolio_tax_and_risk_audit
        from .portfolio_engine import analyze_full_portfolio
        pf = analyze_full_portfolio(horizon_days=30)
        return get_portfolio_tax_and_risk_audit(pf)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/india-edge/position-sizer")
def india_edge_position_sizer(payload: dict):
    try:
        from .india_edge_service import calculate_position_plan
        return calculate_position_plan(
            capital=float(payload.get("capital", 100000)),
            risk_pct=float(payload.get("risk_pct", 1.5)),
            entry=float(payload.get("entry", 1000)),
            stop_loss=float(payload.get("stop_loss", 970)),
            target=float(payload.get("target", 1070)),
            product=str(payload.get("product", "CNC")),
            lot_size=int(payload.get("lot_size", 1)),
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/help/chart-guide")
def help_chart_guide():
    """Serves the plain-English CHART_GUIDE.md help document for reading all charts & graphs."""
    from fastapi.responses import PlainTextResponse
    candidates = [
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "CHART_GUIDE.md"),
        "/app/CHART_GUIDE.md",
    ]
    for p in candidates:
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                return PlainTextResponse(f.read(), media_type="text/markdown; charset=utf-8")
    raise HTTPException(status_code=404, detail="CHART_GUIDE.md not found")


@app.get("/api/system/engines")
def system_engines():
    return {
        "engines": [
            {"name": "NSE Official EQUITY_L.csv + FinanceDatabase", "role": "2,657 NSE stocks enriched with sector/industry/market cap metadata", "status": "active"},
            {"name": "Backtrader 1.9.78", "role": "Event-driven historical backtester with Indian delivery charges", "status": "active"},
            {"name": "ta (Pure-Python Technical Analysis)", "role": "Indicator library powering RSI, MACD, ADX, BB & ATR verification", "status": "active"},
            {"name": "Apple Vision Neural OCR", "role": "Local offline portfolio screenshot scanner (Groww/Zerodha/Upstox/Angel One)", "status": "active"},
            {"name": "TradingView Lightweight Charts v5", "role": "Interactive candlesticks, S/R, SMA/EMA/BB & pattern markers", "status": "active"},
            {"name": "Live Indian News RSS + Sentiment", "role": "Economic Times, Moneycontrol & Google News India (zero-key)", "status": "active"},
        ],
        "skipped": [
            "OpenBB Platform (heavy Python 3.10+ dependency tree)",
            "Ghostfolio (separate NestJS + Postgres + Redis Docker stack)",
            "VectorBT / Zipline-Reloaded / NautilusTrader (heavy C++/Numba/Rust builds not needed here)",
        ],
    }


@app.get("/api/market/search")
def market_search(q: str = Query("", description="Search Indian NSE/BSE stock")):
    return {"results": search_indian_stocks(q)}


@app.get("/api/market/charges")
def market_charges(price: float, quantity: float, side: str = "BUY", product: str = "CNC"):
    return calculate_indian_charges(price, quantity, side, product, True)


@app.get("/api/stock/{symbol}/analysis")
def stock_analysis(symbol: str, range: str = Query("2y", description="1y, 2y, 5y"), interval: str = Query("1d")):
    try:
        sym = normalize_symbol(symbol)
        df, meta = fetch_chart_df(sym, range_str=range, interval=interval)
        api_keys = get_api_keys()
        news = fetch_news(symbol=sym, api_keys=api_keys)
        india_vix = fetch_india_vix()
        result = analyze_stock(sym, df, meta, news, india_vix)
        result["news"] = news
        return result
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/news")
def news_endpoint(symbol: Optional[str] = None, q: Optional[str] = None, refresh: bool = False):
    api_keys = get_api_keys()
    return fetch_news(symbol=symbol, query=q, api_keys=api_keys, force_refresh=refresh)


# --- Fast in-memory TTL cache for heavy endpoints (portfolio, options picks) ---
_PF_CACHE: Dict[str, tuple] = {}
_OPT_PICKS_CACHE: tuple = (0.0, None)


def _invalidate_pf_cache(pid: str | None = None) -> None:
    if pid is None:
        _PF_CACHE.clear()
        return
    keys = [k for k in list(_PF_CACHE.keys()) if k.startswith(f"{pid}|")]
    for k in keys:
        _PF_CACHE.pop(k, None)


@app.get("/api/portfolio/analysis")
def portfolio_analysis(horizon: int = Query(30, ge=15, le=90), refresh: bool = False):
    try:
        pid = get_active_profile_id()
        ck = f"{pid}|{horizon}"
        now = time.time()
        pf_ttl = 15 if get_india_market_status().get("is_open") else 60
        if not refresh and ck in _PF_CACHE and (now - _PF_CACHE[ck][0]) < pf_ttl:
            return _PF_CACHE[ck][1]
        res = analyze_full_portfolio(horizon_days=horizon)
        _PF_CACHE[ck] = (now, res)
        return res
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/portfolio/trade")
def post_trade(req: TradeRequest):
    try:
        res_t = execute_paper_trade(
            symbol=req.symbol,
            side=req.side,
            quantity=req.quantity,
            price=req.price,
            product=req.product,
            stop_loss=req.stop_loss,
            target_price=req.target_price,
            strategy=req.strategy,
            entry_reason=req.entry_reason,
            plan_followed=req.plan_followed,
            mistake_tag=req.mistake_tag,
            key_learning=req.key_learning,
        )
        _invalidate_pf_cache(get_active_profile_id())
        return res_t
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/portfolio/import")
def import_holding(req: ImportHoldingRequest):
    try:
        return upsert_holding_direct(
            symbol=req.symbol,
            quantity=req.quantity,
            avg_price=req.avg_price,
            stop_loss=req.stop_loss,
            target_price=req.target_price,
            strategy=req.strategy,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/portfolio/holding/{symbol}")
def remove_holding(symbol: str):
    _invalidate_pf_cache(get_active_profile_id())
    return delete_holding(symbol)


@app.post("/api/portfolio/capital")
def portfolio_update_capital(payload: dict):
    try:
        from .portfolio_engine import update_demo_capital
        _invalidate_pf_cache(get_active_profile_id())
        return update_demo_capital(
            amount=float(payload.get("amount", 100000)),
            mode=str(payload.get("mode", "set_cash")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/portfolio/trade/{trade_id}")
def portfolio_delete_trade(trade_id: int):
    try:
        from .portfolio_engine import delete_trade
        _invalidate_pf_cache(get_active_profile_id())
        return delete_trade(trade_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/portfolio/square-off/{symbol}")
def portfolio_square_off(symbol: str, payload: Optional[dict] = None):
    try:
        from .portfolio_engine import square_off_holding
        _invalidate_pf_cache(get_active_profile_id())
        exit_px = (payload or {}).get("exit_price")
        return square_off_holding(symbol, exit_price=float(exit_px) if exit_px else None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/pnl/daily")
def daily_pnl(segment: str = Query("ALL", description="ALL, CNC, MIS, or FO"), days: int = Query(90, ge=30, le=180)):
    try:
        from .pnl_service import get_daily_pnl_report
        return get_daily_pnl_report(segment=segment, days=days)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/portfolio/reset")
def post_reset(req: ResetRequest):
    _invalidate_pf_cache(get_active_profile_id())
    return reset_account(initial_capital=req.initial_capital, load_demo=req.load_demo)


@app.get("/api/comparison")
def comparison(amount: float = Query(100000.0, gt=0), symbols: Optional[str] = None):
    sym_list = [s.strip() for s in symbols.split(",") if s.strip()] if symbols else None
    return compute_investment_comparison(amount=amount, symbols=sym_list)


@app.get("/api/settings")
def get_settings():
    keys = get_api_keys()
    state = get_account_state()
    return {
        "hasNewsApi": bool(keys.get("newsapi") or os.getenv("NEWSAPI_KEY")),
        "hasGNews": bool(keys.get("gnews") or os.getenv("GNEWS_KEY")),
        "hasFinnhub": bool(keys.get("finnhub") or os.getenv("FINNHUB_KEY")),
        "includeCharges": bool(state["account"]["include_charges"]),
    }


@app.post("/api/settings")
def post_settings(req: SettingsRequest):
    updates = {}
    if req.newsapi is not None:
        updates["newsapi"] = req.newsapi
    if req.gnews is not None:
        updates["gnews"] = req.gnews
    if req.finnhub is not None:
        updates["finnhub"] = req.finnhub
    save_settings(updates, include_charges=req.include_charges)
    return get_settings()


# --- Separate India NSE F&O Options Trading Endpoints ---

@app.get("/api/options/underlyings")
def options_underlyings():
    return {"underlyings": OPTION_UNDERLYINGS}


@app.get("/api/options/expiries/{symbol}")
def options_expiries(symbol: str):
    """Returns live available NSE expiry dates + lot size + strike step for any F&O underlying."""
    from .options_engine import _get_nse_opener, _nse_oc_allowed, get_underlying_info
    import json, urllib.parse
    info = get_underlying_info(symbol)
    try:
        if not _nse_oc_allowed():
            raise RuntimeError("Skip NSE direct on cloud IP")
        op = _get_nse_opener()
        url = f"https://www.nseindia.com/api/option-chain-contract-info?symbol={urllib.parse.quote(info['symbol'])}"
        d = json.loads(op.open(url, timeout=3).read().decode("utf-8"))
        exps = d.get("expiryDates") or []
        return {"symbol": info["symbol"], "lotSize": info["lotSize"], "step": info["step"], "expiries": exps[:8]}
    except Exception:
        try:
            oc = fetch_option_chain(info["symbol"])
            return {"symbol": info["symbol"], "lotSize": info["lotSize"], "step": info["step"], "expiries": oc.get("expiries", [])}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/options/picks")
def options_picks(refresh: bool = False):
    global _OPT_PICKS_CACHE
    try:
        now = time.time()
        opt_ttl = 45 if get_india_market_status().get("is_open") else 180
        if not refresh and _OPT_PICKS_CACHE[1] is not None and (now - _OPT_PICKS_CACHE[0]) < opt_ttl:
            return _OPT_PICKS_CACHE[1]
        res = scan_top_option_picks()
        _OPT_PICKS_CACHE = (now, res)
        return res
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/options/chain/{symbol}")
def options_chain(symbol: str, expiry: Optional[str] = None, refresh: bool = False):
    try:
        return generate_option_picks(symbol=symbol, expiry=expiry) if not refresh else (fetch_option_chain(symbol, expiry, True) and generate_option_picks(symbol, expiry))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/options/portfolio")
def options_portfolio():
    try:
        return get_options_portfolio()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/options/trade")
def options_trade(req: OptionOrderRequest):
    try:
        return execute_option_paper_order(req.legs, strategy_tag=req.strategy_tag)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/options/close/{pos_id}")
def options_close(pos_id: int):
    try:
        return close_option_position(pos_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/options/evaluate")
def options_evaluate(req: OptionEvaluateRequest):
    try:
        return evaluate_custom_option(
            symbol=req.symbol,
            strike=req.strike,
            opt_type=req.opt_type,
            action=req.action,
            lots=req.lots,
            expiry=req.expiry,
            entry_price=req.entry_price,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/options/reset")
def options_reset(req: OptionResetRequest):
    return reset_options_account(initial_margin=req.initial_margin)


@app.post("/api/options/capital")
def options_update_capital(payload: dict):
    try:
        from .options_engine import update_options_capital
        return update_options_capital(
            amount=float(payload.get("amount", 200000)),
            mode=str(payload.get("mode", "set_cash")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/options/position/{pos_id}")
def options_delete_pos(pos_id: int):
    try:
        from .options_engine import delete_option_position
        return delete_option_position(pos_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


# --- ICICI Direct Breeze Trading API (Live Price Updates) ---

class BreezeConnectRequest(BaseModel):
    api_key: Optional[str] = None
    api_secret: Optional[str] = None
    session_token: Optional[str] = None
    save_credentials: bool = True
    subscribe_symbols: Optional[List[str]] = None


class BreezeSubscribeRequest(BaseModel):
    symbols: List[str]


@app.get("/api/breeze/status")
def breeze_status():
    from .breeze_service import get_breeze_status
    return get_breeze_status()


@app.post("/api/breeze/connect")
def breeze_connect(req: BreezeConnectRequest):
    from .breeze_service import connect_breeze
    # Also auto-include active portfolio holdings so holdings update live via WebSocket!
    extra = list(req.subscribe_symbols or [])
    try:
        st = get_account_state()
        extra.extend([h["symbol"] for h in (st.get("positions") or []) if h.get("symbol")])
    except Exception:
        pass
    status = connect_breeze(
        api_key=req.api_key,
        api_secret=req.api_secret,
        session_token=req.session_token,
        save_credentials=req.save_credentials,
        subscribe_symbols=extra,
    )
    if status.get("connected"):
        try:
            _LIVE_STATE["indices"] = fetch_indian_indices()
            _LIVE_STATE["feedSource"] = "Breeze Live"
            _LIVE_STATE["seq"] += 1
        except Exception:
            pass
    return status


@app.post("/api/breeze/disconnect")
def breeze_disconnect():
    from .breeze_service import disconnect_breeze
    st = disconnect_breeze()
    _LIVE_STATE["feedSource"] = "NSE/Yahoo"
    return st


@app.post("/api/breeze/subscribe")
def breeze_subscribe(req: BreezeSubscribeRequest):
    from .breeze_service import subscribe_symbols
    return subscribe_symbols(req.symbols)


# --- Live WebSocket Stream (1s ticks from Breeze Live when connected; fresh 5s NSE/Yahoo during market hours) ---
_LIVE_STATE: Dict = {
    "seq": 0,
    "indices": [],
    "lastPrices": {},
    "lastChangedMap": {},
    "lastPriceChangeAt": None,
    "lastPriceChangeEpoch": 0.0,
    "lastPriceChangeSummary": None,
    "lastFetchAt": None,
    "market": None,
    "lastUpstreamTs": 0.0,
    "upstreamIntervalSec": 5.0,
    "feedSource": "NSE/Yahoo",
}
_POLLER_STARTED = False


async def _upstream_market_poller():
    """Streams Breeze Live ticks every 1s when connected, or fresh NSE/Yahoo every 5s during market hours."""
    from .breeze_service import is_breeze_live
    while True:
        try:
            status = get_india_market_status()
            is_open = bool(status.get("is_open"))
            breeze_on = is_breeze_live()
            indices = await asyncio.to_thread(fetch_indian_indices, is_open and not breeze_on)
            now_epoch = time.time()
            now_ist_short = datetime.now(IST).strftime("%H:%M:%S IST")

            prev_prices: Dict[str, float] = _LIVE_STATE["lastPrices"]
            last_chg_map: Dict[str, str] = _LIVE_STATE["lastChangedMap"]
            changed_notes: List[str] = []
            enriched: List[dict] = []
            for idx in indices:
                sym = idx.get("symbol", "")
                px = float(idx.get("price") or 0.0)
                old_px = prev_prices.get(sym)
                if px > 0 and (old_px is None or abs(px - old_px) > 1e-6):
                    if old_px is not None:
                        direction = "up" if px > old_px else "down"
                        delta = round(px - old_px, 2)
                        changed_notes.append(f"{idx.get('name', sym)}: {old_px:,.2f} → {px:,.2f} ({delta:+,.2f})")
                    else:
                        direction = "flat"
                        delta = 0.0
                    prev_prices[sym] = px
                    last_chg_map[sym] = idx.get("lastChangedAt") or idx.get("marketTimeIst") or now_ist_short
                else:
                    direction = "flat"
                    delta = 0.0
                enriched.append({
                    **idx,
                    "lastChangedAt": idx.get("lastChangedAt") or last_chg_map.get(sym) or idx.get("marketTimeIst"),
                    "tickDir": direction,
                    "tickDelta": delta,
                })

            if changed_notes or (_LIVE_STATE["lastPriceChangeAt"] is None and any(float(x.get("price") or 0) > 0 for x in enriched)):
                _LIVE_STATE["lastPriceChangeAt"] = now_ist_short
                _LIVE_STATE["lastPriceChangeEpoch"] = now_epoch
                if changed_notes:
                    _LIVE_STATE["lastPriceChangeSummary"] = " · ".join(changed_notes[:2])
                elif enriched:
                    _LIVE_STATE["lastPriceChangeSummary"] = "Initial snapshot loaded"

            _LIVE_STATE["indices"] = enriched
            _LIVE_STATE["market"] = status
            _LIVE_STATE["feedSource"] = "Breeze Live" if breeze_on else "NSE/Yahoo"
            _LIVE_STATE["lastFetchAt"] = now_ist_short
            _LIVE_STATE["seq"] += 1
            _LIVE_STATE["lastUpstreamTs"] = now_epoch
            if breeze_on and is_open:
                interval = 1.0
            elif breeze_on:
                interval = 5.0
            else:
                interval = 5.0 if is_open else 60.0
            _LIVE_STATE["upstreamIntervalSec"] = interval
        except Exception:
            interval = 15.0
        await asyncio.sleep(interval)


async def _nifty500_auto_scanner():
    """Continuously rescans all 500 NIFTY 500 stocks every 60s during live NSE trading hours (15m when closed)."""
    from .nifty500_scanner import SNAPSHOT_TTL_CLOSED_SECONDS, SNAPSHOT_TTL_OPEN_SECONDS, scan_nifty500_all_categories
    await asyncio.sleep(3.0)
    while True:
        try:
            status = get_india_market_status()
            is_open = bool(status.get("is_open"))
            await asyncio.to_thread(scan_nifty500_all_categories, is_open)
            sleep_sec = float(SNAPSHOT_TTL_OPEN_SECONDS if is_open else SNAPSHOT_TTL_CLOSED_SECONDS)
        except Exception:
            sleep_sec = 30.0
        await asyncio.sleep(sleep_sec)


@app.on_event("startup")
async def start_live_poller():
    global _POLLER_STARTED
    if not _POLLER_STARTED:
        _POLLER_STARTED = True
        from .breeze_service import auto_connect_from_env
        asyncio.create_task(asyncio.to_thread(auto_connect_from_env))
        asyncio.create_task(_upstream_market_poller())
        asyncio.create_task(_nifty500_auto_scanner())


@app.get("/api/market/live-snapshot")
def live_snapshot():
    from .nifty500_scanner import get_scan_meta
    now_ist = datetime.now(IST)
    return {
        "seq": _LIVE_STATE["seq"],
        "serverTimeIst": now_ist.strftime("%H:%M:%S.") + f"{int(now_ist.microsecond / 100000)} IST",
        "market": _LIVE_STATE["market"] or get_india_market_status(),
        "indices": _LIVE_STATE["indices"],
        "upstreamIntervalSec": _LIVE_STATE["upstreamIntervalSec"],
        "feedSource": _LIVE_STATE.get("feedSource", "NSE/Yahoo"),
        "lastFetchAt": _LIVE_STATE.get("lastFetchAt"),
        "lastPriceChangeAt": _LIVE_STATE.get("lastPriceChangeAt"),
        "lastPriceChangeEpoch": _LIVE_STATE.get("lastPriceChangeEpoch", 0.0),
        "lastPriceChangeSummary": _LIVE_STATE.get("lastPriceChangeSummary"),
        "nifty500": get_scan_meta(),
    }


@app.websocket("/api/ws/live")
async def ws_live(websocket: WebSocket, interval_ms: int = 100):
    from .nifty500_scanner import get_scan_meta
    await websocket.accept()
    sleep_sec = max(0.1, min(10.0, float(interval_ms) / 1000.0))
    try:
        while True:
            now_ist = datetime.now(IST)
            payload = {
                "seq": _LIVE_STATE["seq"],
                "serverTimeIst": now_ist.strftime("%H:%M:%S.") + f"{int(now_ist.microsecond / 100000)} IST",
                "market": _LIVE_STATE["market"] or get_india_market_status(),
                "indices": _LIVE_STATE["indices"],
                "intervalMs": int(sleep_sec * 1000),
                "upstreamIntervalSec": _LIVE_STATE["upstreamIntervalSec"],
                "feedSource": _LIVE_STATE.get("feedSource", "NSE/Yahoo"),
                "lastFetchAt": _LIVE_STATE.get("lastFetchAt"),
                "lastPriceChangeAt": _LIVE_STATE.get("lastPriceChangeAt"),
                "lastPriceChangeEpoch": _LIVE_STATE.get("lastPriceChangeEpoch", 0.0),
                "lastPriceChangeSummary": _LIVE_STATE.get("lastPriceChangeSummary"),
                "nifty500": get_scan_meta(),
            }
            await websocket.send_json(payload)
            await asyncio.sleep(sleep_sec)
    except WebSocketDisconnect:
        return
    except Exception:
        return


# --- Serve compiled React frontend (single-origin for cross-device & tunnel sharing) ---
_FRONTEND_DIST = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"))
if os.path.isdir(_FRONTEND_DIST):
    _ASSETS_DIR = os.path.join(_FRONTEND_DIST, "assets")
    if os.path.isdir(_ASSETS_DIR):
        app.mount("/assets", StaticFiles(directory=_ASSETS_DIR), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = os.path.join(_FRONTEND_DIST, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(_FRONTEND_DIST, "index.html"))
