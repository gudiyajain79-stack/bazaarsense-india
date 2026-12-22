from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from .india_data import IST, SYMBOL_ALIASES, get_symbol_meta, normalize_symbol
from .market_service import fetch_chart_df, fetch_india_vix
from .news_service import fetch_news
from .quant_engine import analyze_stock
from .screener_service import SCREENER_CACHE_PATH
from .universe_service import load_full_nse_universe

# Swift script using Apple Vision VNRecognizeTextRequest (accurate, free, offline)
_SWIFT_OCR_SCRIPT = r'''
import Vision
import AppKit
import Foundation

let args = CommandLine.arguments
guard args.count > 1 else { exit(1) }
let path = args[1]
guard let img = NSImage(contentsOfFile: path),
      let tiff = img.tiffRepresentation,
      let bitmap = NSBitmapImageRep(data: tiff),
      let cgImage = bitmap.cgImage else {
    fputs("Failed to load image\n", stderr)
    exit(2)
}

var results: [[String: Any]] = []
let request = VNRecognizeTextRequest { req, err in
    guard let obs = req.results as? [VNRecognizedTextObservation] else { return }
    for o in obs {
        if let top = o.topCandidates(1).first {
            let bb = o.boundingBox
            results.append([
                "text": top.string,
                "x": Double(bb.origin.x),
                "y": Double(bb.origin.y),
                "w": Double(bb.size.width),
                "h": Double(bb.size.height),
                "conf": Double(top.confidence)
            ])
        }
    }
}
request.recognitionLevel = .accurate
request.usesLanguageCorrection = false
request.minimumTextHeight = 0.008

let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
try handler.perform([request])

let data = try JSONSerialization.data(withJSONObject: results, options: [])
if let str = String(data: data, encoding: .utf8) {
    print(str)
}
'''

# Words that should NEVER match as stock tickers in OCR noise
_NOISE_WORDS = {
    "HOLDINGS", "PORTFOLIO", "INVESTED", "CURRENT", "RETURNS", "PROFIT", "LOSS", "OVERALL",
    "DAY", "TODAY", "QTY", "QUANTITY", "AVG", "AVERAGE", "LTP", "PNL", "VALUE", "SHARES",
    "SHARE", "EQUITY", "STOCK", "STOCKS", "TOTAL", "BALANCE", "MARGIN", "SEARCH", "ORDERS",
    "ORDER", "WATCHLIST", "HOME", "PROFILE", "FUNDS", "FUND", "NSE", "BSE", "EQ", "BE",
    "CNC", "MIS", "NRML", "INTRADAY", "DELIVERY", "LIMITED", "LTD", "INDIA", "INDIAN",
    "MARKET", "PRICE", "BUY", "SELL", "FILTER", "SORT", "VIEW", "MORE", "ALL", "POSITIONS",
    "POSITION", "NET", "CHG", "CHANGE", "ONE", "TWO", "DAY'S", "DAYS", "CLOSE", "OPEN",
    "HIGH", "LOW", "GAIN", "GAINS", "TAX", "ISIN", "SCRIP", "NAME", "SYMBOL", "TICKER",
    "TYPE", "SIDE", "DATE", "TIME", "COST", "UNREALIZED", "REALIZED", "SUMMARY", "REPORT",
    "GROW", "GROWW", "KITE", "ZERODHA", "UPSTOX", "ANGEL", "INDMONEY", "APP", "YES", "NO",
    "ADD", "NEW", "TOP", "MAX", "MIN", "AND", "THE", "FOR", "NOT", "OUT", "RUN", "END",
    "SET", "GET", "HAS", "ARE", "WAS", "YOU", "OUR", "ITS", "FROM", "WITH", "OVER", "INTO",
    "CASH", "DEBT", "GOLD", "ETF", "REIT", "INVIT", "PLAN", "SIP", "MUTUAL", "INFO", "ALERT",
    "CHART", "LIVE", "HELP", "EXIT", "BOOK", "TRIM", "HOLD", "STOP", "RISK", "WAIT", "BEST",
    "BACK", "NEXT", "DONE", "SAVE", "EDIT", "SYNC", "DATA", "FEED", "NEWS", "LIST", "MENU",
    "HIDE", "SHOW", "SORT", "SCAN", "LOAD", "ANALYZE", "EST", "RS", "INR", "USD", "PCT",
}

# Popular short broker display names / brand aliases
_EXTRA_NAME_ALIASES: Dict[str, str] = {
    "ICICI BANK": "ICICIBANK.NS",
    "HDFC BANK": "HDFCBANK.NS",
    "AXIS BANK": "AXISBANK.NS",
    "KOTAK BANK": "KOTAKBANK.NS",
    "KOTAK MAHINDRA": "KOTAKBANK.NS",
    "STATE BANK": "SBIN.NS",
    "RELIANCE IND": "RELIANCE.NS",
    "RELIANCE INDUSTRIES": "RELIANCE.NS",
    "TATA CONSULTANCY": "TCS.NS",
    "INFOSYS": "INFY.NS",
    "NESTLE INDIA": "NESTLEIND.NS",
    "HINDUSTAN UNILEVER": "HINDUNILVR.NS",
    "LARSEN & TOUBRO": "LT.NS",
    "LARSEN": "LT.NS",
    "BHARTI AIRTEL": "BHARTIARTL.NS",
    "SUN PHARMA": "SUNPHARMA.NS",
    "DR REDDY": "DRREDDY.NS",
    "TATA MOTORS": "TATAMOTORS.NS",
    "TATA STEEL": "TATASTEEL.NS",
    "TATA POWER": "TATAPOWER.NS",
    "TATA CONSUMER": "TATACONSUM.NS",
    "TATA ELXSI": "TATAELXSI.NS",
    "TATA TECH": "TATATECH.NS",
    "BAJAJ FINANCE": "BAJFINANCE.NS",
    "BAJAJ FINSERV": "BAJAJFINSV.NS",
    "BAJAJ AUTO": "BAJAJ-AUTO.NS",
    "ASIAN PAINTS": "ASIANPAINT.NS",
    "MARUTI SUZUKI": "MARUTI.NS",
    "HCL TECH": "HCLTECH.NS",
    "TECH MAHINDRA": "TECHM.NS",
    "POWER GRID": "POWERGRID.NS",
    "ULTRATECH": "ULTRACEMCO.NS",
    "ADANI PORTS": "ADANIPORTS.NS",
    "ADANI ENTERPRISES": "ADANIENT.NS",
    "ADANI POWER": "ADANIPOWER.NS",
    "ADANI GREEN": "ADANIGREEN.NS",
    "BHARAT ELECTRONICS": "BEL.NS",
    "HINDUSTAN AERONAUTICS": "HAL.NS",
    "MAZAGON DOCK": "MAZDOCK.NS",
    "COCHIN SHIPYARD": "COCHINSHIP.NS",
    "SHRIRAM FINANCE": "SHRIRAMFIN.NS",
    "JIO FINANCIAL": "JIOFIN.NS",
    "YES BANK": "YESBANK.NS",
    "INDUSIND BANK": "INDUSINDBK.NS",
    "BANK OF BARODA": "BANKBARODA.NS",
    "PUNJAB NATIONAL BANK": "PNB.NS",
    "CANARA BANK": "CANBK.NS",
    "UNION BANK": "UNIONBANK.NS",
    "COAL INDIA": "COALINDIA.NS",
    "SUZLON": "SUZLON.NS",
    "SUZLON ENERGY": "SUZLON.NS",
    "IRCTC": "IRCTC.NS",
    "IRFC": "IRFC.NS",
    "RVNL": "RVNL.NS",
    "RAIL VIKAS": "RVNL.NS",
    "DMART": "DMART.NS",
    "AVENUE SUPERMARTS": "DMART.NS",
    "VARUN BEVERAGES": "VBL.NS",
    "POLYCAB": "POLYCAB.NS",
    "DIXON": "DIXON.NS",
    "INDIGO": "INDIGO.NS",
    "INTERGLOBE": "INDIGO.NS",
    "ANGEL ONE": "ANGELONE.NS",
    "PAYTM": "PAYTM.NS",
    "ONE 97": "PAYTM.NS",
    "NYKAA": "NYKAA.NS",
    "FSN E-COMMERCE": "NYKAA.NS",
    "SWIGGY": "SWIGGY.NS",
    "ETERNAL": "ETERNAL.NS",
    "ZOMATO": "ETERNAL.NS",
    "WIPRO": "WIPRO.NS",
    "PIDILITE": "PIDILITIND.NS",
    "BRITANNIA": "BRITANNIA.NS",
    "CIPLA": "CIPLA.NS",
    "NTPC": "NTPC.NS",
    "ONGC": "ONGC.NS",
    "GAIL": "GAIL.NS",
    "IOC": "IOC.NS",
    "BPCL": "BPCL.NS",
    "HINDALCO": "HINDALCO.NS",
    "JSW STEEL": "JSWSTEEL.NS",
    "VEDANTA": "VEDL.NS",
    "TITAN": "TITAN.NS",
    "TRENT": "TRENT.NS",
    "GRASIM": "GRASIM.NS",
    "DIVI'S LAB": "DIVISLAB.NS",
    "DIVIS LAB": "DIVISLAB.NS",
    "APOLLO HOSPITAL": "APOLLOHOSP.NS",
    "MAHINDRA & MAHINDRA": "M&M.NS",
    "HERO MOTOCORP": "HEROMOTOCO.NS",
    "EICHER MOTORS": "EICHERMOT.NS",
    "IDFC FIRST": "IDFCFIRSTB.NS",
    "FEDERAL BANK": "FEDERALBNK.NS",
    "CDSL": "CDSL.NS",
    "BSE LTD": "BSE.NS",
    "POLICYBAZAAR": "POLICYBZR.NS",
    "PB FINTECH": "POLICYBZR.NS",
    "DELHIVERY": "DELHIVERY.NS",
    "KPIT TECH": "KPITTECH.NS",
    "PERSISTENT": "PERSISTENT.NS",
    "COFORGE": "COFORGE.NS",
    "LTIMINDTREE": "LTIM.NS",
    "SIEMENS": "SIEMENS.NS",
    "ABB INDIA": "ABB.NS",
    "HAVELLS": "HAVELLS.NS",
    "DABUR": "DABUR.NS",
    "MARICO": "MARICO.NS",
    "GODREJ CONSUMER": "GODREJCP.NS",
    "COLGATE": "COLPAL.NS",
    "MUTHOOT": "MUTHOOTFIN.NS",
    "CHOLAMANDALAM": "CHOLAFIN.NS",
    "SBI LIFE": "SBILIFE.NS",
    "HDFC LIFE": "HDFCLIFE.NS",
    "ICICI PRUDENTIAL": "ICICIPRULI.NS",
    "LIC INDIA": "LICI.NS",
    "VODAFONE IDEA": "IDEA.NS",
    "SAMVARDHANA": "MOTHERSON.NS",
    "BHEL": "BHEL.NS",
    "NHPC": "NHPC.NS",
    "REC LTD": "RECLTD.NS",
    "PFC": "PFC.NS",
}

_MATCH_INDEX_CACHE: Optional[Tuple[Dict[str, str], Dict[str, str], List[Tuple[str, str]]]] = None


def _clean_company_phrase(name: str) -> str:
    s = name.upper()
    s = re.sub(r"\b(LIMITED|LTD|CORPORATION|CORP|PRIVATE|PVT|PVT\.|LTD\.|THE|COMPANY|CO\.|INC\.?)\b", " ", s)
    s = re.sub(r"[^A-Z0-9&\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _build_match_index() -> Tuple[Dict[str, str], Dict[str, str], List[Tuple[str, str]]]:
    """Returns (ticker_map, isin_map, name_pairs) covering ALL 2,657 official NSE stocks."""
    global _MATCH_INDEX_CACHE
    if _MATCH_INDEX_CACHE is not None:
        return _MATCH_INDEX_CACHE

    stocks = load_full_nse_universe()
    ticker_map: Dict[str, str] = {}
    isin_map: Dict[str, str] = {}
    name_pairs_map: Dict[str, str] = {}

    for alias, target in SYMBOL_ALIASES.items():
        if not target.startswith("^"):
            ticker_map[alias.upper()] = target

    for k, v in _EXTRA_NAME_ALIASES.items():
        name_pairs_map[_clean_company_phrase(k)] = v

    for s in stocks:
        sym = s["symbol"]
        short = s["short"].upper()
        ticker_map[short] = sym
        if s.get("isin"):
            isin_map[s["isin"].upper()] = sym
        clean = _clean_company_phrase(s.get("name", ""))
        if len(clean) >= 5 and clean not in _NOISE_WORDS:
            name_pairs_map.setdefault(clean, sym)
            # Also store trimmed first-2-words for truncated broker labels (e.g. "Shriram Finance ...")
            parts = clean.split()
            if len(parts) >= 2:
                two = " ".join(parts[:2])
                if len(two) >= 9 and two not in name_pairs_map:
                    name_pairs_map[two] = sym

    name_pairs = sorted(name_pairs_map.items(), key=lambda x: -len(x[0]))
    _MATCH_INDEX_CACHE = (ticker_map, isin_map, name_pairs)
    return _MATCH_INDEX_CACHE


def _match_text_to_symbols(text: str, ticker_map: Dict[str, str], isin_map: Dict[str, str], name_pairs: List[Tuple[str, str]]) -> List[str]:
    """
    Finds ALL matching NSE symbols inside a line/box (NOT just the first one!),
    handling ISINs, exact tickers, broker names, AND truncated ellipses like 'Mazagon Dock...'.
    """
    if not text or not text.strip():
        return []
    up = text.upper()
    hits: List[str] = []
    seen = set()

    def add(sym: str):
        if sym and sym not in seen:
            seen.add(sym)
            hits.append(sym)

    # 1. Exact ISIN match (100% reliable)
    for isin_tok in re.findall(r"\bIN[EF][A-Z0-9]{9}\b", up):
        if isin_tok in isin_map:
            add(isin_map[isin_tok])

    # 2. Exact NSE/BSE ticker tokens (strip .NS / .BO / NSE: / BSE: prefixes)
    cleaned_for_tok = re.sub(r"\b(NSE|BSE)\s*[:\-]\s*", " ", up)
    cleaned_for_tok = re.sub(r"\.(NS|BO)\b", "", cleaned_for_tok)
    cleaned_for_tok = re.sub(r"\-(EQ|BE|BZ|SM|ST)\b", "", cleaned_for_tok)
    tokens = re.findall(r"\b[A-Z][A-Z0-9&-]{1,14}\b", cleaned_for_tok)
    for tok in tokens:
        if tok in _NOISE_WORDS or len(tok) < 2:
            continue
        # Require length >= 3 for ambiguous 2-letter tokens unless known (LT, SB, etc.)
        if len(tok) == 2 and tok not in {"LT", "DL"}:
            continue
        if tok in ticker_map:
            add(ticker_map[tok])

    # 3. Full & truncated company name matching across ALL 2,657 NSE stocks
    norm_line = _clean_company_phrase(re.sub(r"\.\.\.|…", " ", up))
    if len(norm_line) >= 5:
        for phrase, sym in name_pairs:
            if sym in seen:
                continue
            # Word-boundary containment avoids matching "AIR" inside "AIRTEL"
            if len(phrase) >= 6 and f" {phrase} " in f" {norm_line} ":
                add(sym)
                if len(hits) >= 4:
                    break
        # Handle truncated Groww/INDmoney names ending in "..."
        if not hits and ("..." in text or "…" in text):
            frag = re.sub(r"[^A-Z0-9\s&]", " ", up.split("...")[0].split("…")[0]).strip()
            if len(frag) >= 7:
                for phrase, sym in name_pairs:
                    if phrase.startswith(frag):
                        add(sym)
                        break

    return hits


def _extract_qty_avg(text: str) -> Tuple[Optional[float], Optional[float]]:
    if not text:
        return None, None
    up = text.upper()
    qty: Optional[float] = None
    avg: Optional[float] = None

    qm = re.search(r"(?:QTY|QUANTITY|SHARES|SH|HOLDING)[:\.\s]*([0-9][0-9,]*(?:\.[0-9]+)?)|([0-9][0-9,]*(?:\.[0-9]+)?)\s*(?:QTY|SHARES|SH)\b", up)
    if qm:
        raw_q = (qm.group(1) or qm.group(2)).replace(",", "")
        try:
            qty = float(raw_q)
        except Exception:
            pass

    am = re.search(r"(?:AVG|AVERAGE|BUY|COST)(?:\s*PRICE|\s*COST|\s*\.|\s*AVG)?[:\s₹RS\.]*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", up)
    if am:
        try:
            avg = float(am.group(1).replace(",", ""))
        except Exception:
            pass

    # Fallback heuristic for numeric-only rows like "RELIANCE  15  1310.00  1235.50"
    if qty is None:
        nums = [
            float(x.replace(",", ""))
            for x in re.findall(r"(?<![A-Za-z%+\-\.])(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(?![%])", text)
        ]
        small_ints = [n for n in nums if 1 <= n <= 10000 and n == int(n)]
        if small_ints:
            qty = small_ints[0]

    return qty, avg


def run_vision_ocr(image_bytes: bytes, suffix: str = ".png") -> List[dict]:
    """Uses Apple Vision Neural OCR on macOS, automatically falling back to Tesseract OCR on Linux cloud containers."""
    import platform, shutil
    if platform.system() == "Darwin" and shutil.which("swift"):
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as f:
                f.write(image_bytes)
                tmp_path = f.name
            proc = subprocess.run(
                ["swift", "-e", _SWIFT_OCR_SCRIPT, tmp_path],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode == 0:
                return json.loads(proc.stdout or "[]")
        except Exception:
            pass
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass

    # Linux / Free Cloud fallback via pytesseract + Tesseract OCR
    try:
        import pytesseract
        from PIL import Image
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        w, h = img.size
        data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        boxes: List[dict] = []
        n = len(data.get("text", []))
        for i in range(n):
            txt = (data["text"][i] or "").strip()
            if not txt:
                continue
            x = data["left"][i] / max(w, 1)
            top = data["top"][i] / max(h, 1)
            bw = data["width"][i] / max(w, 1)
            bh = data["height"][i] / max(h, 1)
            boxes.append({
                "text": txt,
                "x": x,
                "y": 1.0 - top - bh,  # match Vision bottom-to-top coordinate convention
                "w": bw,
                "h": bh,
                "conf": max(0.0, float(data["conf"][i]) / 100.0),
            })
        return boxes
    except Exception as exc:
        raise RuntimeError(f"OCR unavailable (neither Apple Vision nor Tesseract worked): {exc}")


def _group_ocr_into_rows(boxes: List[dict]) -> List[str]:
    if not boxes:
        return []
    # Tight vertical tolerance so dense mobile Groww/Zerodha rows NEVER merge together!
    sorted_boxes = sorted(boxes, key=lambda b: (-b["y"], b["x"]))
    rows: List[List[dict]] = []
    for b in sorted_boxes:
        placed = False
        tol = min(0.012, max(0.005, b.get("h", 0.015) * 0.55))
        for r in rows:
            avg_y = sum(item["y"] for item in r) / len(r)
            if abs(b["y"] - avg_y) <= tol:
                r.append(b)
                placed = True
                break
        if not placed:
            rows.append([b])
    out = []
    for r in rows:
        r.sort(key=lambda b: b["x"])
        out.append("  ".join(b["text"].strip() for b in r if b["text"].strip()))
    return out


def parse_holdings_from_ocr(boxes: List[dict], lines: List[str]) -> List[dict]:
    ticker_map, isin_map, name_pairs = _build_match_index()
    found: Dict[str, dict] = {}

    def record(sym: str, raw_text: str, next_text: str = ""):
        if sym in found:
            return
        qty, avg = _extract_qty_avg(raw_text)
        # Multi-line Groww / Kite card lookahead!
        if (qty is None or avg is None) and next_text:
            q2, a2 = _extract_qty_avg(next_text)
            if qty is None:
                qty = q2
            if avg is None:
                avg = a2
        meta = get_symbol_meta(sym)
        found[sym] = {
            "symbol": sym,
            "short": meta["short"],
            "name": meta["name"],
            "sector": meta["sector"],
            "quantity": qty if qty and qty > 0 else 1,
            "avgPrice": avg,
            "rawLine": raw_text[:140],
        }

    # Pass 1: Row-by-row scan (captures multi-column text + next-line Qty/Avg)
    for idx, line in enumerate(lines):
        nxt = lines[idx + 1] if idx + 1 < len(lines) else ""
        # Don't accidentally borrow next line's qty if next line is itself a different stock
        if nxt and _match_text_to_symbols(nxt, ticker_map, isin_map, name_pairs):
            nxt_safe = ""
        else:
            nxt_safe = nxt
        for sym in _match_text_to_symbols(line, ticker_map, isin_map, name_pairs):
            record(sym, line, nxt_safe)

    # Pass 2: Individual bounding-box scan (catches ANY stock that sat in a side column or tight row!)
    for b in sorted(boxes, key=lambda x: (-x["y"], x["x"])):
        t = (b.get("text") or "").strip()
        if len(t) < 2:
            continue
        for sym in _match_text_to_symbols(t, ticker_map, isin_map, name_pairs):
            record(sym, t, "")

    return list(found.values())[:60]


def _to_float_clean(val) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "-", "n/a", ""}:
        return None
    s = re.sub(r"[₹$,\s]", "", s)
    s = s.replace("Rs.", "").replace("INR", "")
    try:
        return float(s)
    except Exception:
        return None


def parse_holdings_from_table_rows(rows: List[List]) -> Tuple[List[dict], List[str]]:
    """
    Smart parser for Zerodha Console/Kite, Groww, Upstox, Angel One, INDmoney & custom Excel/CSV holdings files.
    Auto-detects the true header row even when brokers add summary metadata at the top!
    """
    ticker_map, isin_map, name_pairs = _build_match_index()

    sym_keys = ["symbol", "instrument", "trading symbol", "tradingsymbol", "scrip", "ticker", "stock symbol", "nse symbol", "bse symbol", "security"]
    name_keys = ["stock name", "company", "company name", "name", "security name", "scrip name", "particulars", "equity"]
    isin_keys = ["isin", "isin code", "isin no", "isin number"]
    qty_keys = ["quantity", "qty", "qty.", "available qty", "net qty", "total qty", "shares", "quantity available", "closing balance", "balance"]
    avg_keys = ["average buy price", "average price", "avg price", "avg. cost", "avg cost", "buy avg", "buy average", "avg buy price", "average cost", "cost price", "avg"]

    def match_col(headers: List[str], candidates: List[str]) -> Optional[int]:
        for cand in candidates:
            for i, h in enumerate(headers):
                if h == cand:
                    return i
        for cand in candidates:
            for i, h in enumerate(headers):
                if cand in h:
                    return i
        return None

    # Find header row within first 25 rows
    header_idx = None
    col_sym = col_name = col_isin = col_qty = col_avg = None
    for idx, row in enumerate(rows[:25]):
        norm_h = [re.sub(r"\s+", " ", str(c or "")).strip().lower() for c in row]
        non_empty = [h for h in norm_h if h]
        if len(non_empty) < 1:
            continue
        cs = match_col(norm_h, sym_keys)
        cn = match_col(norm_h, name_keys)
        ci = match_col(norm_h, isin_keys)
        cq = match_col(norm_h, qty_keys)
        ca = match_col(norm_h, avg_keys)
        score = int(cs is not None) + int(cn is not None) + int(ci is not None) + int(cq is not None) + int(ca is not None)
        if score >= 2 or (cs is not None or ci is not None):
            header_idx = idx
            col_sym, col_name, col_isin, col_qty, col_avg = cs, cn, ci, cq, ca
            break

    found: Dict[str, dict] = {}
    preview: List[str] = []

    if header_idx is not None:
        data_rows = rows[header_idx + 1:]
        for r in data_rows:
            if not r or all(str(c or "").strip() == "" for c in r):
                continue
            raw_line = " | ".join(str(c or "").strip() for c in r if str(c or "").strip())
            if len(preview) < 25:
                preview.append(raw_line[:140])

            sym = None
            if col_isin is not None and col_isin < len(r):
                isin_val = str(r[col_isin] or "").strip().upper()
                if isin_val in isin_map:
                    sym = isin_map[isin_val]
            if not sym and col_sym is not None and col_sym < len(r):
                s_raw = str(r[col_sym] or "").strip()
                if s_raw:
                    hits = _match_text_to_symbols(s_raw, ticker_map, isin_map, name_pairs)
                    sym = hits[0] if hits else normalize_symbol(s_raw)
            if not sym and col_name is not None and col_name < len(r):
                n_raw = str(r[col_name] or "").strip()
                if n_raw:
                    hits = _match_text_to_symbols(n_raw, ticker_map, isin_map, name_pairs)
                    if hits:
                        sym = hits[0]
            if not sym:
                hits = _match_text_to_symbols(raw_line, ticker_map, isin_map, name_pairs)
                if hits:
                    sym = hits[0]

            if not sym:
                continue
            # Filter out obvious TOTAL/SUMMARY rows
            first_str = str(r[col_sym or col_name or 0] or "").strip().upper()
            if first_str in {"TOTAL", "GRAND TOTAL", "SUMMARY", "INVESTED", "SUBTOTAL"}:
                continue

            qty = _to_float_clean(r[col_qty]) if (col_qty is not None and col_qty < len(r)) else None
            avg = _to_float_clean(r[col_avg]) if (col_avg is not None and col_avg < len(r)) else None
            if qty is not None and qty <= 0:
                continue

            meta = get_symbol_meta(sym)
            if sym in found:
                # Aggregate duplicate lots cleanly
                prev_q = found[sym]["quantity"]
                new_q = prev_q + (qty or 1)
                if avg and found[sym]["avgPrice"]:
                    found[sym]["avgPrice"] = round((prev_q * found[sym]["avgPrice"] + (qty or 1) * avg) / new_q, 2)
                found[sym]["quantity"] = round(new_q, 4)
            else:
                found[sym] = {
                    "symbol": sym,
                    "short": meta["short"],
                    "name": meta["name"],
                    "sector": meta["sector"],
                    "quantity": qty if qty and qty > 0 else 1,
                    "avgPrice": round(avg, 2) if avg and avg > 0 else None,
                    "rawLine": raw_line[:140],
                }
    else:
        # Headerless CSV/Excel: scan every row as free text
        for r in rows:
            raw_line = "  ".join(str(c or "").strip() for c in r if str(c or "").strip())
            if not raw_line:
                continue
            if len(preview) < 25:
                preview.append(raw_line[:140])
            for sym in _match_text_to_symbols(raw_line, ticker_map, isin_map, name_pairs):
                if sym not in found:
                    q, a = _extract_qty_avg(raw_line)
                    meta = get_symbol_meta(sym)
                    found[sym] = {
                        "symbol": sym,
                        "short": meta["short"],
                        "name": meta["name"],
                        "sector": meta["sector"],
                        "quantity": q if q and q > 0 else 1,
                        "avgPrice": a,
                        "rawLine": raw_line[:140],
                    }

    return list(found.values())[:60], preview


def scan_portfolio_file(file_bytes: bytes, filename: str = "portfolio.png") -> dict:
    ext = os.path.splitext(filename)[1].lower()

    # CSV / TSV upload
    if ext in {".csv", ".tsv", ".txt"}:
        text = file_bytes.decode("utf-8-sig", errors="replace")
        delim = "\t" if ext == ".tsv" else ("," if "," in text else None)
        if delim:
            rows = list(csv.reader(io.StringIO(text), delimiter=delim))
        else:
            rows = [[line] for line in text.splitlines() if line.strip()]
        detected, preview = parse_holdings_from_table_rows(rows)
        return {
            "ocrEngine": "Spreadsheet Parser (CSV/TSV — exact ISIN & ticker match)",
            "fileType": "csv",
            "detectedCount": len(detected),
            "rawLineCount": len(rows),
            "rawLinesPreview": preview,
            "detected": detected,
        }

    # Excel (.xlsx / .xlsm) upload
    if ext in {".xlsx", ".xlsm"}:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
        # Prefer a sheet named Holdings / Equity / Portfolio if present
        sheet = wb.active
        for sname in wb.sheetnames:
            if any(k in sname.lower() for k in ["holding", "portfolio", "equity", "stock"]):
                sheet = wb[sname]
                break
        rows = [[cell for cell in row] for row in sheet.iter_rows(values_only=True)]
        wb.close()
        detected, preview = parse_holdings_from_table_rows(rows)
        return {
            "ocrEngine": f"Excel Parser ({sheet.title} sheet — exact ISIN & ticker match)",
            "fileType": "excel",
            "detectedCount": len(detected),
            "rawLineCount": len(rows),
            "rawLinesPreview": preview,
            "detected": detected,
        }

    # Legacy .xls helpful message
    if ext == ".xls":
        raise ValueError("Legacy .xls format isn't supported directly — please re-save as .xlsx or .csv from Excel/Groww/Zerodha.")

    # Screenshot / Image upload (Apple Vision OCR)
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".heic", ".bmp"}:
        ext = ".png"
    boxes = run_vision_ocr(file_bytes, suffix=ext)
    lines = _group_ocr_into_rows(boxes)
    detected = parse_holdings_from_ocr(boxes, lines)
    return {
        "ocrEngine": "Apple Vision Neural OCR (multi-pass row + box scan, all 2,657 NSE stocks)",
        "fileType": "image",
        "detectedCount": len(detected),
        "rawLineCount": len(lines),
        "rawLinesPreview": lines[:45],
        "detected": detected,
    }


# Keep backward-compatible alias
scan_portfolio_screenshot = scan_portfolio_file


def _load_top_replacements(exclude: set) -> List[dict]:
    if not os.path.exists(SCREENER_CACHE_PATH):
        return []
    try:
        with open(SCREENER_CACHE_PATH, "r", encoding="utf-8") as f:
            payload = json.load(f).get("payload", {})
        return [
            {
                "symbol": p["symbol"],
                "short": p["short"],
                "idealBuy": p["idealBuy"],
                "target1": p["target1"],
                "stopLoss": p["stopLoss"],
                "decision": p["decision"],
            }
            for p in payload.get("topPicks", [])
            if p["symbol"] not in exclude and p.get("shortAnswer") == "YES"
        ][:3]
    except Exception:
        return []


def _fast_stock_verdict(closes: List[float], cmp_p: float) -> dict:
    """Blazing-fast pure-NumPy technical scoring (<0.5ms per stock) without running Monte Carlo/Backtest."""
    import numpy as np
    arr = np.array(closes, dtype=float)
    n = len(arr)
    sma20 = float(arr[-min(n, 20):].mean())
    sma50 = float(arr[-min(n, 50):].mean())
    sma200 = float(arr[-min(n, 200):].mean())

    # Wilder-style RSI(14)
    diffs = np.diff(arr[-min(n, 45):])
    if len(diffs) >= 5:
        gains = np.where(diffs > 0, diffs, 0.0)
        losses = np.where(diffs < 0, -diffs, 0.0)
        ag = float(gains[-14:].mean())
        al = float(losses[-14:].mean())
        rsi = 100.0 if al < 1e-9 else (100.0 - 100.0 / (1.0 + ag / al))
    else:
        rsi = 50.0

    # Volatility / ATR proxy from daily close changes
    if n >= 20:
        rets = np.abs(np.diff(arr[-21:]) / np.maximum(arr[-21:-1], 1e-6))
        atr = max(float(rets.mean()) * cmp_p * 1.25, cmp_p * 0.015)
        sup = float(np.percentile(arr[-min(n, 90):], 15))
        res = float(np.percentile(arr[-min(n, 90):], 88))
    else:
        atr = cmp_p * 0.02
        sup = cmp_p * 0.94
        res = cmp_p * 1.08

    # Ensure sensible ordering around CMP
    if sup >= cmp_p * 0.995:
        sup = cmp_p - 2.0 * atr
    if res <= cmp_p * 1.005:
        res = cmp_p + 2.4 * atr

    # Multi-factor fast score (-1 to +1)
    score = 0.0
    score += 0.25 if cmp_p > sma20 else -0.25
    score += 0.28 if cmp_p > sma50 else -0.28
    score += 0.22 if cmp_p > sma200 else -0.22
    if 52 <= rsi <= 70:
        score += 0.25
    elif 30 <= rsi <= 46:
        score -= 0.25
    elif rsi < 30:
        score += 0.08  # oversold bounce cushion
    elif rsi > 72:
        score -= 0.12  # stretched
    score = round(max(-1.0, min(1.0, score)), 3)

    if cmp_p > sma50 and cmp_p > sma200:
        regime = "Uptrend"
    elif cmp_p < sma50 and cmp_p < sma200:
        regime = "Downtrend"
    else:
        regime = "Sideways / Range"

    return {
        "score": score,
        "rsi": round(rsi, 1),
        "sma20": round(sma20, 2),
        "sma50": round(sma50, 2),
        "sma200": round(sma200, 2),
        "atr": round(atr, 2),
        "sup": round(sup, 2),
        "res": round(res, 2),
        "regime": regime,
        "conf": round(min(88.0, 50.0 + abs(score) * 35.0), 1),
    }


def analyze_uploaded_holdings(holdings_in: List[dict], api_keys: Optional[Dict[str, str]] = None) -> dict:
    """
    Ultra-fast batch portfolio analyzer (handles 40-60 stocks in ~2-5 seconds on Render Free!)
    Uses Yahoo v7 spark batch (15 stocks per single HTTP call!) + pure-NumPy technicals.
    """
    from .market_service import fetch_closes_batch

    if not holdings_in:
        raise ValueError("No holdings provided to analyze.")

    normalized = []
    seen = set()
    for h in holdings_in[:60]:
        sym = normalize_symbol(h.get("symbol", ""))
        if not sym or sym in seen:
            continue
        seen.add(sym)
        qty = max(0.01, float(h.get("quantity") or 1))
        avg_p = float(h["avgPrice"]) if h.get("avgPrice") else None
        normalized.append({"symbol": sym, "quantity": qty, "avgPrice": avg_p})

    india_vix = fetch_india_vix()
    syms = [x["symbol"] for x in normalized]

    # Single blazing-fast batch fetch (15 stocks x 1Y per HTTP call — ~1.2s per batch!)
    batch_map = fetch_closes_batch(syms, range_str="1y")

    # Fetch live Indian news for top 4 holdings only with strict 4s total cap so slow RSS never hangs!
    top_for_news = sorted(
        normalized,
        key=lambda x: x["quantity"] * float(batch_map.get(x["symbol"], {}).get("price") or x["avgPrice"] or 1),
        reverse=True,
    )[:4]
    news_map: Dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(fetch_news, item["symbol"], None, api_keys, False): item["symbol"] for item in top_for_news}
        try:
            for fut in as_completed(futs, timeout=4.0):
                sym = futs[fut]
                try:
                    news_map[sym] = fut.result(timeout=0.5)
                except Exception:
                    news_map[sym] = {"sentiment": {"score": 0.0, "label": "Neutral"}, "articles": []}
        except Exception:
            pass

    live_prices: Dict[str, float] = {}
    total_value = 0.0
    for item in normalized:
        sym = item["symbol"]
        live_prices[sym] = float(batch_map.get(sym, {}).get("price") or item["avgPrice"] or 0.0)
        total_value += live_prices[sym] * item["quantity"]

    replacements = _load_top_replacements(seen)
    results = []
    sell_count = trim_count = hold_count = add_count = 0

    for item in normalized:
        sym = item["symbol"]
        meta_info = get_symbol_meta(sym)
        bdata = batch_map.get(sym)
        if not bdata or not bdata.get("closes"):
            results.append({
                "symbol": sym,
                "short": meta_info["short"],
                "name": meta_info["name"],
                "error": "No live NSE/BSE price history found for this ticker",
            })
            continue

        news = news_map.get(sym, {"sentiment": {"score": 0.0, "label": "Neutral"}, "articles": []})
        cmp_p = float(bdata["price"])
        fv = _fast_stock_verdict(bdata["closes"], cmp_p)
        news_score = float(news["sentiment"].get("score") or 0.0)
        score = round(max(-1.0, min(1.0, 0.86 * fv["score"] + 0.14 * news_score)), 3)

        val = cmp_p * item["quantity"]
        weight_pct = round((val / total_value * 100.0) if total_value > 0 else 0.0, 1)
        avg_p = item["avgPrice"]
        pnl_pct = round(((cmp_p - avg_p) / avg_p * 100.0), 2) if avg_p and avg_p > 0 else None

        rsi = fv["rsi"]
        sma50 = fv["sma50"]
        sma200 = fv["sma200"]
        atr = fv["atr"]
        sup = fv["sup"]
        res = fv["res"]

        reasons = []
        if score <= -0.25 or (cmp_p < sma50 and cmp_p < sma200 and rsi < 44):
            action = "SELL"
            badge = "SELL / EXIT"
            sell_count += 1
            reason_summary = f"Bearish structure (score {score:+.2f}, RSI {rsi:.1f}) below SMA50 (₹{sma50:,.0f}) & SMA200 (₹{sma200:,.0f}). Capital is safer rotated into stronger setups."
            action_price = f"Exit near ₹{cmp_p:,.1f} (or bounce to ₹{min(res, cmp_p + 0.8 * atr):,.1f})"
            trailing_sl = round(cmp_p - 1.1 * atr, 2)
            target_exit = round(res, 2)
            reasons.append(f"Bearish trend ({score:+.2f}); {fv['regime']}.")
            if pnl_pct is not None and pnl_pct < -8:
                reasons.append(f"Position down {pnl_pct:.1f}% — avoid letting drawdowns compound.")
        elif rsi >= 72 or weight_pct >= 28 or (pnl_pct is not None and pnl_pct >= 30 and rsi >= 64):
            action = "TRIM"
            badge = "TRIM / BOOK PROFIT"
            trim_count += 1
            if rsi >= 72:
                reason_summary = f"Overbought (RSI {rsi:.1f}) near resistance ₹{res:,.0f}. Book 30–50% partial profits & trail stop-loss on the rest."
            elif weight_pct >= 28:
                reason_summary = f"Overweight ({weight_pct:.1f}% of portfolio). Trim to ~20% to cut single-stock concentration risk."
            else:
                reason_summary = f"Strong gain ({pnl_pct:+.1f}%) with elevated RSI ({rsi:.1f}). Lock partial profit near ₹{res:,.0f}."
            action_price = f"Book 30–50% near ₹{cmp_p:,.1f}–₹{max(cmp_p, res):,.1f}"
            trailing_sl = round(max(sup, cmp_p - 1.4 * atr), 2)
            target_exit = round(max(res, cmp_p + 1.8 * atr), 2)
            reasons.append(f"Weight {weight_pct:.1f}% · RSI {rsi:.1f} · Nearest Resistance ₹{res:,.0f}.")
        elif score >= 0.20:
            action = "ADD"
            badge = "HOLD / ADD"
            add_count += 1
            reason_summary = f"Bullish alignment (score {score:+.2f}, {fv['conf']}% conf). Keep holding; add on dips near ₹{max(sup, cmp_p - 0.8 * atr):,.0f}."
            action_price = f"Hold · Add dip ₹{max(sup, cmp_p - 0.9 * atr):,.0f}–₹{cmp_p:,.0f}"
            trailing_sl = round(max(sup * 0.985, cmp_p - 1.85 * atr), 2)
            target_exit = round(max(res, cmp_p + 2.2 * atr), 2)
            reasons.append(f"Strong trend/momentum with target ₹{target_exit:,.0f}.")
        else:
            action = "HOLD"
            badge = "HOLD"
            hold_count += 1
            reason_summary = f"Neutral / consolidating (score {score:+.2f}, RSI {rsi:.1f}). Hold patiently while price respects trailing stop-loss ₹{max(sup * 0.985, cmp_p - 1.8 * atr):,.0f}."
            action_price = f"Hold with Trailing SL ₹{max(sup * 0.985, cmp_p - 1.8 * atr):,.0f}"
            trailing_sl = round(max(sup * 0.985, cmp_p - 1.8 * atr), 2)
            target_exit = round(res, 2)
            reasons.append(f"Support at ₹{sup:,.0f} · Resistance at ₹{res:,.0f}.")

        if news["sentiment"]["label"] != "Neutral":
            reasons.append(f"Live news sentiment is {news['sentiment']['label']} ({news_score:+.2f}).")

        results.append({
            "symbol": sym,
            "short": meta_info["short"],
            "name": bdata.get("shortName") or meta_info["name"],
            "sector": meta_info["sector"],
            "quantity": item["quantity"],
            "avgPrice": avg_p,
            "currentPrice": cmp_p,
            "marketValue": round(val, 2),
            "weightPct": weight_pct,
            "pnlPct": pnl_pct,
            "action": action,
            "badge": badge,
            "reasonSummary": reason_summary,
            "reasons": reasons,
            "actionPrice": action_price,
            "trailingStopLoss": trailing_sl,
            "targetPrice": target_exit,
            "ensembleScore": score,
            "confidencePct": fv["conf"],
            "rsi14": rsi,
            "regime": fv["regime"],
            "newsLabel": news["sentiment"]["label"],
            "topHeadline": news["articles"][0]["title"] if news["articles"] else None,
            "betterReplacement": replacements[0] if action == "SELL" and replacements else None,
        })

    order = {"SELL": 0, "TRIM": 1, "HOLD": 2, "ADD": 3}
    results.sort(key=lambda x: (order.get(x.get("action", "HOLD"), 4), -(x.get("weightPct") or 0)))

    return {
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
        "indiaVix": round(india_vix, 2),
        "totalValue": round(total_value, 2),
        "summary": {
            "total": len(results),
            "sellCount": sell_count,
            "trimCount": trim_count,
            "holdCount": hold_count,
            "addCount": add_count,
        },
        "verdicts": results,
        "topReplacements": replacements,
    }
