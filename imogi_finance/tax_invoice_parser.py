"""Faktur Pajak text parser: the header and totals of an Indonesian tax invoice (e-Faktur / Coretax PDF) from
its text (the PDF's text layer or OCR): number, date, seller / buyer NPWP, Harga Jual, potongan, DPP, PPN, PPnBM,
DPP Nilai Lain.

Taken as it is from Imogi Finance v15 (tax_invoice_ocr.py, proven on real tax invoices); only the settings
lookup is local (NPWP normalisation is always on).
"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Optional

import frappe
from frappe import _
from frappe.utils import cint, flt


ALLOWED_OCR_FIELDS = {"fp_no", "fp_date", "npwp", "harga_jual", "potongan_harga", "uang_muka", "dpp", "ppn", "ppnbm", "ppn_type", "tax_rate", "notes", "ocr_error_log"}


def get_settings() -> dict[str, Any]:
	return frappe._dict(npwp_normalize=1)


def normalize_npwp(npwp: str | None) -> str | None:
    """
    Normalize NPWP by removing dots, dashes, and spaces.

    Use this function when you already have an NPWP string and need to normalize it.

    For EXTRACTING NPWP from raw OCR text, use:
        from imogi_finance.imogi_finance.parsers.normalization import extract_npwp
        npwp = extract_npwp(ocr_text)  # Extracts + normalizes

    Args:
        npwp: NPWP string (may contain formatting like dots/dashes)

    Returns:
        Normalized NPWP (digits only) or None
    """
    if not npwp:
        return npwp
    settings = get_settings()
    if cint(settings.get("npwp_normalize")):
        return re.sub(r"[.\-\s]", "", npwp or "")
    return npwp


NPWP_REGEX = re.compile(r"(?P<npwp>\d{2}\.\d{3}\.\d{3}\.\d-\d{3}\.\d{3}|\d{15,20})")


NPWP_LABEL_REGEX = re.compile(r"NPWP\s*[:\-]?\s*(?P<npwp>[\d.\-\s]{10,})", re.IGNORECASE)


PPN_RATE_REGEX = re.compile(r"(?:Tarif\s*)?PPN[^\d%]{0,10}(?P<rate>\d{1,2}(?:[.,]\d+)?)\s*%", re.IGNORECASE)


TAX_INVOICE_REGEX = re.compile(r"(?P<fp>\d{2,3}[.\-\s]?\d{2,3}[.\-\s]?\d{1,2}[.\-\s]?\d{8})")


DATE_REGEX = re.compile(r"(?P<date>\d{1,2}[\-/]\d{1,2}[\-/]\d{2,4})")


AMOUNT_REGEX = re.compile(r"(?P<amount>\d+(?:[.,\s]\d{3})*[.,]\d{2})")


FAKTUR_NO_LABEL_REGEX = re.compile(
    r"Kode\s+dan\s+Nomor\s+Seri\s+Faktur\s+Pajak\s*[:\-]?\s*(?P<fp>[\d.\-\s]{10,})",
    re.IGNORECASE,
)


FP_NO_PATTERNS = [
    re.compile(r"(?:No\.?\s*Faktur|Nomor\s*Faktur|No\.?\s*FP|Faktur\s*Pajak\s*No)\s*[:\-]?\s*(?P<fp>\d{2,3}[.\-\s]?\d{2,3}[.\-\s]?\d{1,2}[.\-\s]?\d{8})", re.IGNORECASE),
    re.compile(r"(?:Kode\s+dan\s+Nomor\s+Seri)\s*[:\-]?\s*(?P<fp>\d{2,3}[.\-\s]?\d{2,3}[.\-\s]?\d{1,2}[.\-\s]?\d{8})", re.IGNORECASE),
    # Fallback: standalone FP number pattern (stricter to avoid false positives)
    re.compile(r"\b(?P<fp>\d{3}[.\-]\d{3}[.\-]\d{2}[.\-]\d{8})\b"),
]


FP_DATE_PATTERNS = [
    re.compile(r"(?:Tanggal\s*Faktur|Tanggal|Tgl\s*FP|Date)\s*[:\-]?\s*(?P<date>\d{1,2}[\-/]\d{1,2}[\-/]\d{2,4})", re.IGNORECASE),
    re.compile(r"(?:Tanggal\s*Faktur|Tanggal|Tgl\s*FP|Date)\s*[:\-]?\s*(?P<date>\d{1,2}\s+\w+\s+\d{4})", re.IGNORECASE),  # Indonesian date format
    # Fallback: date near FP number (within same line or next line)
    re.compile(r"(?P<date>\d{1,2}[\-/]\d{1,2}[\-/]\d{4})"),
]


INDO_DATE_REGEX = re.compile(r"(?P<day>\d{1,2})\s+(?P<month>[A-Za-z]+)\s+(?P<year>\d{4})")


INDO_MONTHS = {
    "januari": 1,
    "februari": 2,
    "maret": 3,
    "april": 4,
    "mei": 5,
    "juni": 6,
    "juli": 7,
    "agustus": 8,
    "september": 9,
    "oktober": 10,
    "november": 11,
    "desember": 12,
}


def extract_fp_number_with_label(text: str) -> Optional[str]:
    """
    Extract Faktur Pajak number using label-based patterns.

    Tries multiple label variations in order of specificity:
    1. "No. Faktur: xxx.xxx-xx.xxxxxxxx"
    2. "Kode dan Nomor Seri: xxx.xxx-xx.xxxxxxxx"
    3. Standalone pattern (fallback)

    Args:
        text: Full invoice text

    Returns:
        Faktur Pajak number (normalized with separators) or None

    Example:
        >>> extract_fp_number_with_label("No. Faktur: 010.001-26.12345678")
        '010.001-26.12345678'
    """
    if not text:
        return None

    # Try each pattern in order (most specific first)
    for pattern in FP_NO_PATTERNS:
        match = pattern.search(text)
        if match:
            fp_no = match.group("fp")
            # Normalize: ensure standard format xxx.xxx-xx.xxxxxxxx
            digits = re.sub(r"[^\d]", "", fp_no)
            if len(digits) == 16:  # Valid FP has 16 digits
                normalized = f"{digits[:3]}.{digits[3:6]}-{digits[6:8]}.{digits[8:]}"
                frappe.logger().debug(f"[FP_EXTRACT] Found FP Number: {normalized} (pattern: {pattern.pattern[:50]})")
                return normalized

    frappe.logger().debug("[FP_EXTRACT] No valid FP number found")
    return None


def extract_fp_date_with_label(text: str) -> Optional[str]:
    """
    Extract Faktur Pajak date using label-based patterns.

    Supports multiple date formats:
    - DD/MM/YYYY or DD-MM-YYYY
    - DD Month YYYY (Indonesian: "15 Januari 2026")

    Args:
        text: Full invoice text

    Returns:
        Date string in YYYY-MM-DD format or None

    Example:
        >>> extract_fp_date_with_label("Tanggal Faktur: 15/01/2026")
        '2026-01-15'
    """
    if not text:
        return None

    from datetime import datetime

    # Try each pattern in order
    for pattern in FP_DATE_PATTERNS:
        match = pattern.search(text)
        if match:
            date_str = match.group("date")

            # Try parsing DD/MM/YYYY or DD-MM-YYYY
            for fmt in ["%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y"]:
                try:
                    dt = datetime.strptime(date_str, fmt)
                    normalized = dt.strftime("%Y-%m-%d")
                    frappe.logger().debug(f"[FP_DATE] Found date: {normalized} (pattern: {pattern.pattern[:50]})")
                    return normalized
                except ValueError:
                    continue

            # Try Indonesian format: DD Month YYYY
            indo_match = INDO_DATE_REGEX.match(date_str)
            if indo_match:
                day = int(indo_match.group("day"))
                month_name = indo_match.group("month").lower()
                year = int(indo_match.group("year"))
                month = INDO_MONTHS.get(month_name)

                if month:
                    try:
                        dt = datetime(year, month, day)
                        normalized = dt.strftime("%Y-%m-%d")
                        frappe.logger().debug(f"[FP_DATE] Found Indonesian date: {normalized}")
                        return normalized
                    except ValueError:
                        continue

    frappe.logger().debug("[FP_DATE] No valid date found")
    return None


def detect_nilai_lain_factor(text: str) -> Optional[float]:
    """
    Detect "DPP Nilai Lain" pattern (11/12 or 12/11 factor).

    Common in Indonesian invoices for specific tax calculations where
    DPP is adjusted using a fraction factor.

    Args:
        text: Full invoice text to search for pattern

    Returns:
        Factor (0.9167 for 11/12, 1.0909 for 12/11) or None if not detected

    Example:
        >>> detect_nilai_lain_factor("DPP Nilai Lain 11/12")
        0.9167
        >>> detect_nilai_lain_factor("Nilai Lain: 12 : 11")
        1.0909
    """
    # Regex pattern to match "nilai lain" followed by fraction (11/12, 12/11, 11:12, etc.)
    NILAI_LAIN_REGEX = re.compile(
        r"nilai\s*lain.*?(11\s*/\s*12|12\s*/\s*11|11\s*:\s*12|12\s*:\s*11)",
        re.IGNORECASE
    )

    match = NILAI_LAIN_REGEX.search(text or "")
    if not match:
        return None

    factor_str = match.group(1)
    # Normalize: remove spaces and convert ":" to "/"
    factor_str_clean = factor_str.replace(" ", "").replace(":", "/")

    # Determine which fraction (11/12 or 12/11)
    if factor_str_clean.startswith("11"):
        # DPP = Harga Jual × 11/12
        return 11/12  # 0.916666...
    elif factor_str_clean.startswith("12"):
        # DPP = Harga Jual × 12/11
        return 12/11  # 1.090909...

    return None


def _to_decimal(value: Any) -> Decimal | None:
    """Safely convert numeric values to Decimal using string conversion."""
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _compute_harga_jual_from_dpp_nilai_lain(dpp_value: Any, factor: float | None) -> float | None:
    """Compute Harga Jual from DPP using Nilai Lain factor with Decimal precision.

    Formula:
    - DPP = Harga Jual × factor
    - Harga Jual = DPP / factor
    """
    if not factor:
        return None

    dpp_dec = _to_decimal(dpp_value)
    factor_dec = _to_decimal(factor)
    if dpp_dec is None or factor_dec in (None, Decimal("0")):
        return None

    harga = (dpp_dec / factor_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(harga)


def _infer_nilai_lain_factor_from_amounts(dpp_value: Any, ppn_value: Any) -> tuple[float | None, str]:
    """Infer Nilai Lain factor when explicit fraction is not present.

    Returns tuple of (factor, reason):
    - matched-by-data: PPN ratio close to 12% => use 11/12
    - default-policy: fallback to 11/12 when context indicates Nilai Lain
    """
    dpp_dec = _to_decimal(dpp_value)
    ppn_dec = _to_decimal(ppn_value)
    if dpp_dec is None or ppn_dec is None:
        return None, "missing_dpp_or_ppn"
    if dpp_dec <= 0 or ppn_dec < 0:
        return None, "invalid_dpp_or_ppn"

    try:
        ratio = (ppn_dec / dpp_dec) if dpp_dec else Decimal("0")
    except Exception:
        ratio = Decimal("0")

    # If PPN≈12% of DPP, infer canonical Nilai Lain factor 11/12
    if abs(ratio - Decimal("0.12")) <= Decimal("0.01"):
        return float(Decimal("11") / Decimal("12")), "matched_by_ppn_ratio"

    # Conservative default policy for Nilai Lain context
    return float(Decimal("11") / Decimal("12")), "default_policy"


def infer_tax_rate(dpp: float = None, ppn: float = None, fp_date: str = None, docname: str = None) -> float:
    """
    Infer effective PPN tax rate from actual values or document date.

    Returns actual ratio for dynamic rates (1.1%, 2%, etc) instead of forced 11/12%.

    Priority:
        1. Actual ppn/dpp ratio (0.5% - 15% sanity range)
        2. Date-based fallback: >= 2025-01-01 → 12%, else 11%

    Args:
        dpp: Dasar Pengenaan Pajak (tax base)
        ppn: Pajak Pertambahan Nilai (VAT amount)
        fp_date: Faktur Pajak date (ISO format: YYYY-MM-DD)
        docname: Document name for logging context (optional)

    Returns:
        Tax rate as float (4 decimal precision, e.g., 0.011 for 1.1%)

    Example:
        >>> infer_tax_rate(dpp=1010625, ppn=121275, fp_date="2025-12-20")
        0.12
        >>> infer_tax_rate(dpp=1000000, ppn=11000, fp_date="2024-06-15")
        0.011  # 1.1% rate
    """
    logger = frappe.logger("tax_invoice_ocr", allow_site=True, file_count=50)
    context = f"[{docname}]" if docname else ""

    # Priority 1: Infer from actual PDF values
    if dpp and ppn and dpp > 0:
        ratio = ppn / dpp

        # Sanity check: 0.5% - 15% range (covers edge cases like KMS/KSM 1.1%, luxury goods 2-3%)
        if 0.005 <= ratio <= 0.15:
            # Round to 4 decimals for precision
            rate = round(ratio, 4)

            # ERPNext v15+ Audit: Log non-standard rates for monitoring
            if rate not in [0.11, 0.12]:
                logger.warning(
                    f"{context} Non-standard PPN rate detected: {rate*100:.2f}% "
                    f"(DPP: {frappe.format(dpp, {'fieldtype': 'Currency'})}, "
                    f"PPN: {frappe.format(ppn, {'fieldtype': 'Currency'})})"
                )
            else:
                logger.info(f"{context} Standard PPN rate inferred: {rate*100:.0f}%")

            return rate
        else:
            # Out of sanity range - log error and fallback
            logger.error(
                f"{context} Tax rate {ratio*100:.2f}% outside sanity range (0.5%-15%). "
                f"Falling back to date-based rate. DPP={dpp}, PPN={ppn}"
            )

    # Priority 2: Date-based fallback (PPN 12% effective 1 Jan 2025)
    rate = 0.11  # Default
    if fp_date:
        try:
            from datetime import datetime
            if isinstance(fp_date, str):
                # Handle ISO format and common date formats
                for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
                    try:
                        date_obj = datetime.strptime(fp_date, fmt)
                        break
                    except ValueError:
                        continue
                else:
                    date_obj = None
            else:
                date_obj = fp_date

            if date_obj and date_obj.year >= 2025:
                rate = 0.12
        except Exception as e:
            logger.error(f"{context} Date parsing failed for {fp_date}: {str(e)}")

    logger.info(f"{context} Fallback to date-based rate: {rate*100:.0f}%")
    return rate


def _extract_section(text: str, start_label: str, end_label: str | None = None) -> str:
    if not text:
        return ""
    lower_text = text.lower()
    start_index = lower_text.find(start_label.lower())
    if start_index < 0:
        return text
    if end_label:
        end_index = lower_text.find(end_label.lower(), start_index)
        if end_index > start_index:
            return text[start_index:end_index]
    return text[start_index:]


def _parse_idr_amount(value: str) -> float:
    """
    LEGACY WRAPPER: Parse Indonesian Rupiah amount format.

    Delegates to parsers.normalization.parse_idr_amount for unified logic.
    Maintained for backward compatibility with existing code.

    Indonesian format:
    - Thousand separator: . (dot)
    - Decimal separator: , (comma)
    - Example: "1.234.567,89" -> 1234567.89

    Args:
        value: String representation of IDR amount

    Returns:
        Float value (defaults to 0.0 if parsing fails)
    """
    from imogi_finance.imogi_finance.parsers.normalization import parse_idr_amount
    result = parse_idr_amount(value)
    return result if result is not None else 0.0


def _sanitize_amount(value: Any, *, max_abs: float = 9_999_999_999_999.99) -> float | None:
    try:
        number = flt(value)
    except Exception:
        return None

    if not math.isfinite(number):
        return None
    if abs(number) > max_abs:
        return None
    return number


def _extract_section_lines(text: str, start_label: str, stop_labels: tuple[str, ...]) -> list[str]:
    lines = text.splitlines()
    start_idx = next((idx for idx, line in enumerate(lines) if start_label.lower() in line.lower()), None)
    if start_idx is None:
        return []

    collected: list[str] = []
    for line in lines[start_idx:]:
        normalized = line.lower().strip()
        if any(normalized.startswith(stop.lower()) for stop in stop_labels):
            break
        collected.append(line.strip())
    return collected


def _extract_first_after_label(section_lines: list[str], label: str) -> str | None:
    pattern = re.compile(rf"{re.escape(label)}\s*[:\-]?\s*(?P<value>.+)", re.IGNORECASE)
    for line in section_lines:
        match = pattern.search(line)
        if match:
            return match.group("value").strip()
    return None


def _find_amount_after_label(text: str, label: str, max_lines_to_check: int = 5) -> float | None:
    """
    Find amount after a label in text.

    Args:
        text: Text to search in
        label: Label to search for
        max_lines_to_check: Maximum number of non-empty lines to check after label (default: 5)

    Returns:
        Float amount if found, None otherwise
    """
    def _extract_amount(line: str) -> float | None:
        # 🔧 FIX 1: Enhanced skip keywords to include reference patterns
        skip_keywords = [
            "Referensi:", "Reference:", "Invoice:", "INV-", "/MTLA/", "/GMM/",
            "Pemberitahuan:", "PERINGATAN:", "(Referensi", "Nomor Referensi",
            "No. Ref", "Faktur", "No. Invoice"
        ]
        if any(keyword in line for keyword in skip_keywords):
            logger.info(f"🔍 _extract_amount: Skipping line with reference keyword: '{line[:80]}'")
            return None

        # ONLY match amounts with proper currency format (has decimal separator)
        amount_match = AMOUNT_REGEX.search(line or "")
        if amount_match:
            amount = _sanitize_amount(_parse_idr_amount(amount_match.group("amount")))
            # For Harga Jual, typically should be at least 10,000 IDR
            if amount is not None and amount >= 10000:
                return amount
            elif amount is not None:
                logger.info(f"🔍 _extract_amount: Amount {amount} too small (< 10000), ignoring")
        return None

    logger = frappe.logger("tax_invoice_ocr")

    # Normalize label: handle multiple spaces and slash variations
    normalized_label = re.sub(r'\s+', r'\\s+', label.strip())
    normalized_label = normalized_label.replace('/', r'\s*/\s*')

    logger.info(f"🔍 _find_amount_after_label: Searching for label '{label}' with pattern: {normalized_label}")

    pattern = re.compile(rf"{normalized_label}\s*[:\-]?\s*(?P<value>.*)", re.IGNORECASE)
    lines = (text or "").splitlines()

    for idx, line in enumerate(lines):
        match = pattern.search(line)
        if not match:
            continue

        logger.info(f"🔍 _find_amount_after_label: Found label '{label}' at line {idx}: '{line[:100]}'")

        # 🔧 CRITICAL FIX: Extract amount CLOSEST to label, not rightmost
        # BUG: When multiple summary fields on same line (e.g., "DPP 4.313.371,00  PPN 517.605,00"),
        # the old logic returned RIGHTMOST amount which could belong to a different field!
        # FIX: Return amount immediately AFTER label position (first amount after match.end())
        label_end_pos = match.end()
        all_amounts_in_line = []
        for amt_match in AMOUNT_REGEX.finditer(line):
            amt = _sanitize_amount(_parse_idr_amount(amt_match.group("amount")))
            if amt is not None and amt >= 10000:
                # Store: (amount, start_position, distance_from_label)
                distance = amt_match.start() - label_end_pos
                all_amounts_in_line.append((amt, amt_match.start(), distance))

        if all_amounts_in_line:
            # Filter: only amounts AFTER the label (positive distance)
            amounts_after_label = [a for a in all_amounts_in_line if a[2] >= 0]

            if amounts_after_label:
                # Get the CLOSEST amount after the label (smallest positive distance)
                amounts_after_label.sort(key=lambda x: x[2])  # Sort by distance from label
                closest_amount = amounts_after_label[0][0]
                logger.info(f"🔍 _find_amount_after_label: Found {len(all_amounts_in_line)} amounts in line, using CLOSEST after label: {closest_amount}")
                return closest_amount
            else:
                logger.info(f"🔍 _find_amount_after_label: Found {len(all_amounts_in_line)} amounts but none are after label position")


        # PRIORITY 2: Check if amount is after the label in the same line
        inline_value = match.group("value") or ""
        inline_amount = _extract_amount(inline_value)
        if inline_amount is not None:
            logger.info(f"🔍 _find_amount_after_label: Found inline amount after label: {inline_amount}")
            return inline_amount

        # If not found in same line, check next few non-empty lines
        logger.info(f"🔍 _find_amount_after_label: No inline amount, checking next {max_lines_to_check} lines")
        lines_checked = 0
        for offset, next_line in enumerate(lines[idx + 1 :], start=1):
            if not next_line.strip():
                continue

            logger.info(f"🔍 _find_amount_after_label: Checking line {idx + offset}: '{next_line[:80]}'")

            next_amount = _extract_amount(next_line)
            if next_amount is not None:
                logger.info(f"🔍 _find_amount_after_label: Found amount in next line: {next_amount}")
                return next_amount

            lines_checked += 1
            if lines_checked >= max_lines_to_check:
                logger.info(f"🔍 _find_amount_after_label: Reached max {max_lines_to_check} lines, stopping")
                break

    logger.info(f"🔍 _find_amount_after_label: Label '{label}' not found or no amount extracted")
    return None


def _extract_harga_jual_from_signature_section(text: str) -> float | None:
    """
    🔧 FIXED VERSION V3: Extract Harga Jual with robust multi-strategy approach.

    Improvements:
    1. Try label-based extraction FIRST (most reliable)
    2. Improved signature regex with better amount capture
    3. Line-by-line parsing with enhanced filtering
    4. Aggressive fallback for edge cases
    """
    logger = frappe.logger("tax_invoice_ocr")
    logger.info("🔍 _extract_harga_jual_from_signature_section: Starting V3 extraction")

    if not text:
        logger.info("🔍 _extract_harga_jual_from_signature_section: No text provided, returning None")
        return None

    # 🔧 STRATEGY 0: Try label-based extraction FIRST (most reliable)
    logger.info("🔍 Strategy 0: Trying label-based extraction")
    label_patterns = [
        "Harga Jual/Penggantian/Uang Muka/Termin",
        "Harga Jual / Penggantian / Uang Muka / Termin",
        "Harga Jual",
    ]

    for pattern in label_patterns:
        labeled_value = _find_amount_after_label(text, pattern, max_lines_to_check=3)
        if labeled_value and labeled_value >= 10000:
            logger.info(f"🔍 Strategy 0: SUCCESS with pattern '{pattern}': {labeled_value}")
            return labeled_value

    logger.info("🔍 Strategy 0: Label-based extraction failed, trying signature patterns")

    # 🔧 STRATEGY 1: Improved regex pattern
    signature_pattern = re.compile(
        r'Ditandatangani\s+secara\s+elektronik\s*\n'  # Marker
        r'\s*([A-Z][A-Za-z\s\.]+?)\s*\n'              # Nama (must start with uppercase)
        r'(?:.*?\n){0,5}?'                             # Skip 0-5 lines non-greedy (for references/notes)
        r'\s*(\d[\d\s\.,]+?)(?=\s*\n)',               # Amount (positive lookahead to stop at newline)
        re.IGNORECASE | re.MULTILINE
    )

    logger.info("🔍 Strategy 1: Trying improved regex pattern matching")
    match = signature_pattern.search(text)
    if match:
        name_captured = match.group(1).strip()
        amount_str = match.group(2).strip()
        logger.info(f"🔍 Strategy 1: Regex matched! Name: '{name_captured}', Amount string: '{amount_str}'")

        parsed = _parse_idr_amount(amount_str)
        logger.info(f"🔍 Strategy 1: _parse_idr_amount returned: {parsed}")

        sanitized = _sanitize_amount(parsed)
        logger.info(f"🔍 Strategy 1: _sanitize_amount returned: {sanitized}")

        if sanitized and sanitized >= 10000:
            logger.info(f"🔍 Strategy 1: SUCCESS! Returning {sanitized}")
            return sanitized
        else:
            logger.info(f"🔍 Strategy 1: Amount {sanitized} too small or None, trying next strategy")
    else:
        logger.info("🔍 Strategy 1: Regex did not match, trying next strategy")

    # 🔧 FIX 3: Enhanced line-by-line parsing with better skip keywords
    logger.info("🔍 Strategy 2: Trying line-by-line parsing with enhanced filters")
    signature_marker_idx = text.find("Ditandatangani secara elektronik")
    if signature_marker_idx == -1:
        signature_marker_idx = text.lower().find("ditandatangani secara elektronik")

    if signature_marker_idx != -1:
        logger.info(f"🔍 Strategy 2: Found signature marker at index {signature_marker_idx}")
        after_signature = text[signature_marker_idx:]
        lines = after_signature.split('\n')
        logger.info(f"🔍 Strategy 2: Split into {len(lines)} lines after signature")

        found_name = False
        # 🔧 Enhanced skip keywords list
        skip_keywords = [
            "Harga", "Jual", "Penggantian", "Uang", "Muka", "Termin", "(Rp)",
            "Dikurangi", "Potongan", "Dasar", "Pengenaan", "Pajak", "Jumlah", "PPN", "PPnBM",
            # Reference/invoice patterns
            "Referensi:", "Reference:", "Invoice:", "INV-", "/MTLA/", "/GMM/",
            "Pemberitahuan:", "PERINGATAN:", "(Referensi", "Nomor Referensi",
            "No. Ref", "Faktur"
        ]

        for idx, line in enumerate(lines[1:], start=1):
            line = line.strip()

            if not line:
                continue

            # Check if this is likely a signer name
            if not found_name and len(line) > 3:
                clean_line = line.replace(' ', '').replace('.', '').replace(',', '')
                if clean_line.isalpha():
                    found_name = True
                    logger.info(f"🔍 Strategy 2: Found name at line {idx}: '{line}'")
                    continue

            # After finding the name, look for the first amount
            if found_name and line:
                # Skip lines containing label/reference keywords
                if any(keyword.lower() in line.lower() for keyword in skip_keywords):
                    logger.info(f"🔍 Strategy 2: Skipping line with keyword at {idx}: '{line[:50]}'")
                    continue

                # Check if this line contains only a number pattern
                if re.match(r'^\s*\d[\d\s\.,]+\s*$', line):
                    logger.info(f"🔍 Strategy 2: Found amount pattern at line {idx}: '{line}'")
                    parsed = _parse_idr_amount(line)
                    logger.info(f"🔍 Strategy 2: _parse_idr_amount returned: {parsed}")

                    sanitized = _sanitize_amount(parsed)
                    logger.info(f"🔍 Strategy 2: _sanitize_amount returned: {sanitized}")

                    if sanitized and sanitized >= 10000:
                        logger.info(f"🔍 Strategy 2: SUCCESS! Returning {sanitized}")
                        return sanitized
                    else:
                        logger.info(f"🔍 Strategy 2: Amount {sanitized} too small, continuing search")
    else:
        logger.info("🔍 Strategy 2: Signature marker not found")

    # Strategy 3: Aggressive fallback with better filtering
    logger.info("🔍 Strategy 3: Trying aggressive fallback")
    signature_marker_idx = text.find("Ditandatangani secara elektronik")
    if signature_marker_idx == -1:
        signature_marker_idx = text.lower().find("ditandatangani secara elektronik")

    if signature_marker_idx != -1:
        logger.info(f"🔍 Strategy 3: Found signature marker at index {signature_marker_idx}")
        after_signature = text[signature_marker_idx:]

        # Match standalone amounts - use positive lookahead to stop at newline
        amount_pattern = re.compile(r'(?:^|\n)\s*(\d[\d\s\.,]+?)(?=\s*\n)')

        matches_found = list(amount_pattern.finditer(after_signature))
        logger.info(f"🔍 Strategy 3: Found {len(matches_found)} amount patterns")

        for idx, match in enumerate(matches_found):
            amount_str = match.group(1).strip()
            logger.info(f"🔍 Strategy 3: Pattern {idx+1}: '{amount_str}'")

            parsed = _parse_idr_amount(amount_str)
            logger.info(f"🔍 Strategy 3: _parse_idr_amount returned: {parsed}")

            sanitized = _sanitize_amount(parsed)
            logger.info(f"🔍 Strategy 3: _sanitize_amount returned: {sanitized}")

            if sanitized and sanitized >= 10000:
                logger.info(f"🔍 Strategy 3: SUCCESS! Returning {sanitized}")
                return sanitized
            else:
                logger.info(f"🔍 Strategy 3: Amount {sanitized} too small, continuing...")
    else:
        logger.info("🔍 Strategy 3: Signature marker not found")

    logger.info("🔍 _extract_harga_jual_from_signature_section: All strategies failed, returning None")
    return None


def _extract_amounts_after_signature(text: str) -> list[float] | None:
    """
    🔧 FIXED VERSION V2: Extract all amounts from signature section.

    Key improvements:
    1. More aggressive reference line detection
    2. Better handling of parenthetical notes like "(Referensi: ...)"
    3. Stricter pure-amount line detection
    4. Debug logging untuk troubleshooting
    """
    logger = frappe.logger("tax_invoice_ocr")
    logger.info("🔍 _extract_amounts_after_signature: Starting extraction V2")

    if not text:
        return None

    # Find signature marker (case-insensitive)
    signature_marker_idx = text.lower().find("ditandatangani secara elektronik")
    if signature_marker_idx == -1:
        logger.info("🔍 _extract_amounts_after_signature: Signature marker not found")
        return None

    after_signature = text[signature_marker_idx:]
    logger.info(f"🔍 _extract_amounts_after_signature: Found signature at index {signature_marker_idx}")

    lines = after_signature.split('\n')
    found_name = False
    amounts = []

    # 🔧 ENHANCED: More comprehensive skip patterns
    skip_patterns = [
        # Labels
        r'harga\s+jual', r'penggantian', r'uang\s+muka', r'termin',
        r'dikurangi', r'potongan', r'dasar\s+pengenaan', r'pajak',
        r'jumlah\s+ppn', r'ppnbm', r'barang\s+mewah',
        r'nilai\s+pertambahan', r'\(rp\)',

        # Reference patterns - CRITICAL FIX for reference lines
        r'referensi\s*:', r'reference\s*:', r'invoice\s*:',
        r'\(referensi', r'nomor\s+referensi', r'no\.?\s*ref',
        r'faktur\s+\d+', r'inv[-/]\d', r'/mtla/', r'/gmm/',
        r'no\.?\s*inv', r'\binv-', r'\binv/',

        # Warnings/notices
        r'pemberitahuan\s*:', r'peringatan\s*:',
        r'sesuai\s+dengan', r'ketentuan',

        # 🔧 CRITICAL: Lines containing BOTH text and numbers (like "Referensi: INV/2024/001")
        # This catches mixed content that should not be treated as pure amounts
        r'[a-zA-Z]{2,}.*[:/].*\d',  # Text with : or / and digits
        r'\d.*[a-zA-Z]{2,}',          # Digits followed by text
    ]

    # Compile all patterns into one regex
    skip_regex = re.compile('|'.join(skip_patterns), re.IGNORECASE)

    for idx, line in enumerate(lines[1:], start=1):  # Skip first line (marker itself)
        line_stripped = line.strip()

        logger.info(f"🔍 Line {idx}: '{line_stripped[:80]}'")

        if not line_stripped:
            logger.info(f"🔍 Line {idx}: Empty, skipping")
            continue

        # Step 1: Find the signer name
        if not found_name:
            # Name detection: must be mostly alphabetic (allow spaces, dots, commas)
            clean_line = line_stripped.replace(' ', '').replace('.', '').replace(',', '')

            # Name must:
            # 1. Be at least 4 chars
            # 2. Be mostly letters (>80% alphabetic)
            # 3. Not contain numbers
            if len(clean_line) >= 4 and clean_line.isalpha():
                found_name = True
                logger.info(f"🔍 Line {idx}: ✓ Found name: '{line_stripped}'")
                continue
            else:
                logger.info(f"🔍 Line {idx}: Not a name (has numbers or too short)")
                continue

        # Step 2: After finding name, extract amounts
        if found_name:
            # 🔧 CRITICAL FIX: Skip lines matching any skip pattern
            if skip_regex.search(line_stripped):
                logger.info(f"🔍 Line {idx}: ⚠️ SKIPPED - matches skip pattern: '{line_stripped[:50]}'")
                continue

            # 🔧 CRITICAL FIX: Only accept lines that are PURELY amounts
            # Pattern: optional whitespace + digits/commas/dots/spaces + optional whitespace
            # NO letters, colons, slashes, or special chars allowed
            pure_amount_pattern = r'^\s*[\d\s\.,]+\s*$'

            if not re.match(pure_amount_pattern, line_stripped):
                logger.info(f"🔍 Line {idx}: ⚠️ SKIPPED - not pure amount (contains text): '{line_stripped[:50]}'")
                continue

            # 🔧 ADDITIONAL CHECK: Ensure it's not a date-like pattern (DD-MM-YYYY or similar)
            # Dates like "30-01-2024" could pass as amounts
            if re.match(r'^\d{1,2}[-/]\d{1,2}[-/]\d{2,4}$', line_stripped.replace(' ', '')):
                logger.info(f"🔍 Line {idx}: ⚠️ SKIPPED - looks like a date: '{line_stripped}'")
                continue

            # If we reach here, line is purely numeric
            logger.info(f"🔍 Line {idx}: ✓ Pure amount line detected: '{line_stripped}'")

            # Parse the amount
            try:
                parsed = _parse_idr_amount(line_stripped)
                logger.info(f"🔍 Line {idx}: Parsed value: {parsed}")

                sanitized = _sanitize_amount(parsed)
                logger.info(f"🔍 Line {idx}: Sanitized value: {sanitized}")

                if sanitized is not None:
                    amounts.append(sanitized)
                    logger.info(f"🔍 Line {idx}: ✅ Amount #{len(amounts)} added: {sanitized}")

                    # Standard Faktur Pajak has exactly 6 amounts in signature section
                    if len(amounts) >= 6:
                        logger.info(f"🔍 Line {idx}: Reached 6 amounts, stopping extraction")
                        break
                else:
                    logger.info(f"🔍 Line {idx}: ⚠️ Amount sanitized to None")

            except Exception as e:
                logger.error(f"🔍 Line {idx}: ❌ Error parsing amount: {e}")
                continue

    logger.info(f"🔍 _extract_amounts_after_signature: ===== FINAL RESULT =====")
    logger.info(f"🔍 _extract_amounts_after_signature: Total amounts: {len(amounts)}")
    logger.info(f"🔍 _extract_amounts_after_signature: Values: {amounts}")

    return amounts if amounts else None


def _pick_best_npwp(candidates: list[str]) -> str | None:
    valid = [normalize_npwp((val or "").strip()) for val in candidates if val]
    valid = [val for val in valid if val]
    if not valid:
        return None

    def _score(value: str) -> tuple[int, int, str]:
        preferred_len = 0 if len(value) in {15, 16} else 1
        return (preferred_len, len(value), value)

    return sorted(valid, key=_score)[0]


def _extract_npwp_from_text(text: str) -> str | None:
    candidates = [match.group("npwp") for match in NPWP_REGEX.finditer(text or "")]
    return _pick_best_npwp(candidates)


def _extract_npwp_with_label(text: str) -> str | None:
    candidates = [match.group("npwp") for match in NPWP_LABEL_REGEX.finditer(text or "")]
    return _pick_best_npwp(candidates)


def _extract_address(section_lines: list[str], label: str) -> str | None:
    address: list[str] = []
    capture = False
    for line in section_lines:
        if label.lower() in line.lower() and ":" in line:
            capture = True
            address.append(line.split(":", 1)[1].strip())
            continue
        if capture:
            if not line or any(stop in line.lower() for stop in ("npwp", "nik", "email", "pembeli", "kode")):
                break
            address.append(line.strip())
    if not address:
        return None
    return " ".join(part for part in address if part)


def _parse_date_from_text(text: str) -> str | None:
    date_match = DATE_REGEX.search(text or "")
    if date_match:
        raw_date = date_match.group("date")
        for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d-%m-%y", "%d/%m/%y"):
            try:
                return datetime.strptime(raw_date, fmt).date().isoformat()
            except Exception:
                continue

    indo_match = INDO_DATE_REGEX.search(text or "")
    if indo_match:
        try:
            day = int(indo_match.group("day"))
            month_name = indo_match.group("month").strip().lower()
            year = int(indo_match.group("year"))
            month = INDO_MONTHS.get(month_name)
            if month:
                return datetime(year, month, day).date().isoformat()
        except Exception:
            return None
    return None


def _normalize_faktur_number(value: str | None) -> str | None:
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) < 10:
        return None
    return digits


def _extract_summary_from_last_section(text: str) -> dict[str, float]:
    """
    Extract summary values from the LAST occurrence of the summary section.

    On multi-item invoices, labels like "Harga Jual / Penggantian" and
    "Dasar Pengenaan Pajak" can appear MULTIPLE times:
      - As column headers at the TOP of the item table
      - As summary labels at the BOTTOM of the invoice

    ``_find_amount_after_label`` picks up the FIRST occurrence, which is
    often a column header followed by an individual item value — not the
    summary total.

    This function finds the **LAST** "Harga Jual / Penggantian" marker
    and extracts DPP / PPN / Harga Jual from the text after it, ensuring
    we read the summary totals.

    Returns:
        Dict with 'harga_jual', 'dpp', 'ppn' keys (floats).  Empty dict
        if the marker is not found.
    """
    logger = frappe.logger("tax_invoice_ocr")
    if not text:
        return {}

    # Find the LAST occurrence of the summary section marker
    summary_markers = [
        r'Harga\s+Jual\s*/\s*Penggantian\s*/\s*Uang\s+Muka\s*/\s*Termin',
        r'Harga\s+Jual\s*/\s*Penggantian',
        r'Harga\s+Jual\s*/',
    ]

    summary_start = -1
    for marker_re in summary_markers:
        all_matches = list(re.finditer(marker_re, text, re.IGNORECASE))
        if all_matches:
            summary_start = all_matches[-1].start()  # LAST occurrence
            logger.info(
                f"\U0001f50d _extract_summary_from_last_section: "
                f"Found marker at pos {summary_start} (last of {len(all_matches)} matches)"
            )
            break

    if summary_start < 0:
        logger.info("\U0001f50d _extract_summary_from_last_section: No summary marker found")
        return {}

    # Only look at text after the LAST marker
    summary_text = text[summary_start:]
    lines = summary_text.split('\n')

    result: dict[str, float] = {}

    summary_fields = [
        ('harga_jual', [
            r'Harga\s+Jual\s*/\s*Penggantian',
            r'Harga\s+Jual',
        ]),
        ('dpp', [
            r'Dasar\s+Pengenaan\s+Pajak',
            r'DPP',
        ]),
        ('ppn', [
            r'Jumlah\s+PPN',
            r'PPN\s*\(',
            r'Pajak\s+Pertambahan\s+Nilai',
        ]),
    ]

    for field_name, label_patterns in summary_fields:
        for lp in label_patterns:
            found = False
            for idx, line in enumerate(lines):
                if not re.search(lp, line, re.IGNORECASE):
                    continue

                # Found label — look for amount on the same line
                for amt_match in AMOUNT_REGEX.finditer(line):
                    amt = _sanitize_amount(_parse_idr_amount(amt_match.group("amount")))
                    if amt is not None and amt >= 1.0:
                        result[field_name] = amt
                        found = True
                        break

                if not found:
                    # Check next 3 non-empty lines
                    for next_idx in range(idx + 1, min(idx + 4, len(lines))):
                        next_line = lines[next_idx].strip()
                        if not next_line:
                            continue
                        for amt_match in AMOUNT_REGEX.finditer(next_line):
                            amt = _sanitize_amount(_parse_idr_amount(amt_match.group("amount")))
                            if amt is not None and amt >= 1.0:
                                result[field_name] = amt
                                found = True
                                break
                        if found:
                            break

                break  # Found label match — move to next field
            if found:
                break

    logger.info(f"\U0001f50d _extract_summary_from_last_section: Extracted {result}")
    return result


def parse_faktur_pajak_text(text: str) -> tuple[dict[str, Any], float]:
    """
    ⚠️ LEGACY HEADER/TOTALS EXTRACTOR - OCR Text-Based Parsing

    Scope:
        Extracts HEADER FIELDS and DOCUMENT TOTALS from OCR text using regex patterns.
        Does NOT extract line items (use parse_invoice() for that).

    Extracted Fields:
        - fp_no (Faktur Pajak number)
        - fp_date (Invoice date)
        - npwp (Seller NPWP)
        - harga_jual (TOTAL from signature section)
        - dpp (TOTAL Dasar Pengenaan Pajak)
        - ppn (TOTAL Pajak Pertambahan Nilai)
        - ppnbm (TOTAL PPnBM if applicable)

    Used By:
        - _run_ocr_job() → Sets header fields on:
          * Purchase Invoice
          * Expense Request
          * Sales Invoice
          * Tax Invoice OCR Upload

    Parsing Strategy:
        1. Regex-based extraction from plain OCR text
        2. Label-based amount extraction (prioritized)
        3. Signature section fallback (6-amount format)
        4. Validation: Harga Jual >= DPP

    Why Legacy?
        - Proven stable in production for header extraction
        - Regex works well for unstructured header text
        - Different use case than token-based line item parsing

    ⚠️ DO NOT USE FOR LINE ITEMS
        For line item extraction, use:
        from imogi_finance.imogi_finance.parsers.faktur_pajak_parser import parse_invoice

    Args:
        text: Raw OCR text from Google Vision or other OCR provider

    Returns:
        Tuple of (matches_dict, confidence_score)
        - matches_dict: Extracted field values
        - confidence_score: Float 0.0-1.0 based on extraction success

    Example:
        >>> ocr_text = frappe.get_value("Tax Invoice OCR Upload", upload_name, "ocr_text")
        >>> matches, conf = parse_faktur_pajak_text(ocr_text)
        >>> print(matches["fp_no"])  # "010.000-24.12345678"
        >>> print(matches["harga_jual"])  # 10000000.00 (TOTAL)
    """
    matches: dict[str, Any] = {}
    confidence = 0.0
    debug_notes: list[str] = []
    logger = frappe.logger("tax_invoice_ocr")

    seller_section = _extract_section_lines(
        text or "", "Pengusaha Kena Pajak", ("Pembeli Barang Kena Pajak", "Pembeli Barang Kena Pajak/Penerima Jasa Kena Pajak")
    )
    buyer_section = _extract_section_lines(
        text or "", "Pembeli Barang Kena Pajak", ("No.", "Kode Barang", "Nama Barang", "Harga Jual")
    )

    # 🔥 NEW: Use enhanced label-based extraction with multiple patterns
    fp_no_extracted = extract_fp_number_with_label(text or "")
    if fp_no_extracted:
        matches["fp_no"] = fp_no_extracted
        confidence += 0.35  # Higher confidence for label-based match
        logger.info(f"🔍 parse_faktur_pajak_text: ✅ FP Number from label: {fp_no_extracted}")
    else:
        # Fallback to legacy extraction
        faktur_match = FAKTUR_NO_LABEL_REGEX.search(text or "")
        if faktur_match:
            normalized_fp = _normalize_faktur_number(faktur_match.group("fp"))
            if normalized_fp:
                matches["fp_no"] = normalized_fp
                confidence += 0.3
        else:
            fp_match = TAX_INVOICE_REGEX.search(text or "")
            if fp_match:
                normalized_fp = _normalize_faktur_number(fp_match.group("fp"))
                if normalized_fp:
                    matches["fp_no"] = normalized_fp
                    confidence += 0.25

    pkp_section = _extract_section(text or "", "Pengusaha Kena Pajak", "Pembeli")
    seller_npwp = _extract_npwp_with_label(pkp_section) or _extract_npwp_from_text(pkp_section)
    if seller_npwp:
        matches["npwp"] = seller_npwp
        confidence += 0.25
    else:
        seller_npwp = _extract_npwp_with_label(text) or _extract_npwp_from_text(text)
        if seller_npwp:
            matches["npwp"] = seller_npwp
            confidence += 0.2

    # 🔥 NEW: Use enhanced label-based date extraction
    fp_date_extracted = extract_fp_date_with_label(text or "")
    if fp_date_extracted:
        matches["fp_date"] = fp_date_extracted
        confidence += 0.3  # Higher confidence for label-based match
        logger.info(f"🔍 parse_faktur_pajak_text: ✅ FP Date from label: {fp_date_extracted}")
    else:
        # Fallback to legacy extraction
        parsed_date = _parse_date_from_text(text or "")
        if parsed_date:
            matches["fp_date"] = parsed_date
        confidence += 0.15

    seller_name = _extract_first_after_label(seller_section, "Nama")
    seller_address = _extract_address(seller_section, "Alamat")
    buyer_name = _extract_first_after_label(buyer_section, "Nama")
    buyer_address = _extract_address(buyer_section, "Alamat")
    buyer_section_text = "\n".join(buyer_section)
    buyer_npwp = _extract_npwp_with_label(buyer_section_text) or _extract_npwp_from_text(buyer_section_text)

    amounts = [_sanitize_amount(_parse_idr_amount(m.group("amount"))) for m in AMOUNT_REGEX.finditer(text or "")]
    amounts = [amt for amt in amounts if amt is not None and amt >= 1.0]

    logger.info(f"🔍 parse_faktur_pajak_text: Found {len(amounts)} amounts in text")
    if amounts:
        logger.info(f"🔍 parse_faktur_pajak_text: All amounts: {amounts}")
        # Show first 10 and last 10 for debugging
        if len(amounts) > 20:
            logger.info(f"🔍 parse_faktur_pajak_text: First 10: {amounts[:10]}")
            logger.info(f"🔍 parse_faktur_pajak_text: Last 10: {amounts[-10:]}")
    else:
        logger.warning("🔍 parse_faktur_pajak_text: ⚠️ NO AMOUNTS FOUND IN TEXT!")

    # 🔧 FIX PRIORITY 1: Try label-based extraction FIRST (most reliable)
    logger.info("🔍 parse_faktur_pajak_text: ===== PRIORITY 1: LABEL-BASED EXTRACTION =====")

    # Extract DPP (Dasar Pengenaan Pajak) from label - try multiple variants
    dpp_labeled = None
    for dpp_label in ["Dasar Pengenaan Pajak", "DPP"]:
        dpp_labeled = _find_amount_after_label(text or "", dpp_label, max_lines_to_check=3)
        if dpp_labeled:
            matches["dpp"] = dpp_labeled
            logger.info(f"🔍 parse_faktur_pajak_text: ✅ DPP from label '{dpp_label}': {dpp_labeled}")
            confidence += 0.3
            break

    # Extract PPN (Pajak Pertambahan Nilai) from label - try multiple variants
    # 🔧 CRITICAL FIX: Validate PPN is not same as DPP
    ppn_labeled = None
    dpp_for_validation = matches.get("dpp")
    for ppn_label in ["Jumlah PPN", "PPN", "Pajak Pertambahan Nilai"]:
        ppn_candidate = _find_amount_after_label(text or "", ppn_label, max_lines_to_check=3)
        if ppn_candidate:
            # 🔧 BUG FIX: Validate PPN is NOT the same as DPP (this was causing PPN=DPP bug!)
            if dpp_for_validation and ppn_candidate == dpp_for_validation:
                logger.warning(f"🔍 parse_faktur_pajak_text: ⚠️ Rejecting PPN {ppn_candidate} from '{ppn_label}' - same as DPP!")
                continue  # Try next label

            # Also validate PPN is roughly 8-13% of DPP (reasonable tax range)
            if dpp_for_validation and ppn_candidate > dpp_for_validation * 0.15:
                logger.warning(f"🔍 parse_faktur_pajak_text: ⚠️ Rejecting PPN {ppn_candidate} from '{ppn_label}' - too high (>15% of DPP)")
                continue  # Try next label

            ppn_labeled = ppn_candidate
            matches["ppn"] = ppn_labeled
            logger.info(f"🔍 parse_faktur_pajak_text: ✅ PPN from label '{ppn_label}': {ppn_labeled}")
            confidence += 0.3
            break

    # Extract Harga Jual from label - try multiple variants including long format
    # 🔧 PRIORITY FIX: Try the most specific pattern FIRST
    harga_jual_labeled = None
    hj_labels_priority = [
        "Harga Jual / Penggantian / Uang Muka / Termin",  # Most specific, with spaces
        "Harga Jual/Penggantian/Uang Muka/Termin",         # Without spaces
        "Harga Jual / Penggantian / Uang Muka",            # Partial match
        "Harga Jual/Penggantian",
        "Harga Jual / Penggantian",
        "Harga Jual",  # Last resort, most generic
    ]

    for hj_label in hj_labels_priority:
        harga_jual_labeled = _find_amount_after_label(text or "", hj_label, max_lines_to_check=2)
        if harga_jual_labeled:
            # Validate: Harga Jual must be >= DPP (if DPP already extracted)
            dpp_check = matches.get("dpp")
            if not dpp_check or harga_jual_labeled >= dpp_check:
                matches["harga_jual"] = harga_jual_labeled
                logger.info(f"🔍 parse_faktur_pajak_text: ✅ Harga Jual from label '{hj_label}': {harga_jual_labeled}")
                confidence += 0.4  # Higher confidence for label-based extraction
                break
            else:
                logger.info(f"🔍 parse_faktur_pajak_text: ⚠️ Rejected Harga Jual {harga_jual_labeled} < DPP {dpp_check} from label '{hj_label}'")
    signature_amounts = _extract_amounts_after_signature(text or "")
    logger.info(f"🔍 parse_faktur_pajak_text: Signature amounts: {signature_amounts}")

    if signature_amounts and len(signature_amounts) >= 4:
        logger.info(f"🔍 parse_faktur_pajak_text: ✅ USING SIGNATURE AMOUNTS (length={len(signature_amounts)})")

        # Standard format validation:
        # [0] = Harga Jual
        # [1] = Harga Jual duplicate (or sometimes potongan)
        # [2] = Potongan (usually 0) OR DPP if no potongan
        # [3] = DPP
        # [4] = PPN
        # [5] = PPnBM (optional)

        if len(signature_amounts) >= 6:
            # Full 6-amount format
            # [0] = Harga Jual, [1] = Harga Jual dup, [2] = Potongan, [3] = DPP, [4] = PPN, [5] = PPnBM
            dpp = signature_amounts[3]
            ppn = signature_amounts[4]

            # Only set DPP and PPN if not already set by label extraction
            if "dpp" not in matches:
                matches["dpp"] = dpp
                logger.info(f"🔍 parse_faktur_pajak_text: ✅ Set DPP={dpp} from signature")
                confidence += 0.25
            else:
                logger.info(f"🔍 parse_faktur_pajak_text: ℹ️ DPP already set by label, skipping signature value")

            if "ppn" not in matches:
                matches["ppn"] = ppn
                logger.info(f"🔍 parse_faktur_pajak_text: ✅ Set PPN={ppn} from signature")
                confidence += 0.25
            else:
                logger.info(f"🔍 parse_faktur_pajak_text: ℹ️ PPN already set by label, skipping signature value")

            # Now determine Harga Jual with validation (only if not already set by label)
            if "harga_jual" not in matches:
                harga_jual_0 = signature_amounts[0]
                harga_jual_1 = signature_amounts[1]
                current_dpp = matches.get("dpp", dpp)

                # 🔧 Validation: Harga Jual should be >= DPP
                if harga_jual_0 >= current_dpp:
                    matches["harga_jual"] = harga_jual_0
                    logger.info(f"🔍 parse_faktur_pajak_text: ✅ Harga Jual from [0]: {harga_jual_0}")
                    confidence += 0.35
                elif harga_jual_1 >= current_dpp:
                    # Try index [1] as alternative
                    matches["harga_jual"] = harga_jual_1
                    logger.info(f"🔍 parse_faktur_pajak_text: ✅ Harga Jual from [1]: {harga_jual_1}")
                    confidence += 0.35
                else:
                    # Both failed validation - will use fallback later
                    logger.info(f"🔍 parse_faktur_pajak_text: ⚠️ Both [0]={harga_jual_0} and [1]={harga_jual_1} < DPP={current_dpp}")
                    logger.info(f"🔍 parse_faktur_pajak_text: Will try fallback for Harga Jual")
            else:
                logger.info(f"🔍 parse_faktur_pajak_text: ℹ️ Harga Jual ALREADY SET by label ({matches['harga_jual']}), SKIPPING signature value")

        elif len(signature_amounts) == 5:
            # 5-amount format (no duplicate or no ppnbm)
            # Could be: [Harga Jual, Harga Jual dup, DPP, PPN, PPnBM] OR [Harga Jual, Potongan, DPP, PPN, PPnBM]
            dpp = signature_amounts[2]
            ppn = signature_amounts[3]

            # Only set if not already set by label extraction
            if "dpp" not in matches:
                matches["dpp"] = dpp
                logger.info(f"🔍 parse_faktur_pajak_text: ✅ Set DPP={dpp} from signature (5-amt)")
                confidence += 0.2

            if "ppn" not in matches:
                matches["ppn"] = ppn
                logger.info(f"🔍 parse_faktur_pajak_text: ✅ Set PPN={ppn} from signature (5-amt)")
                confidence += 0.2

            if "harga_jual" not in matches:
                harga_jual = signature_amounts[0]
                current_dpp = matches.get("dpp", dpp)
                if harga_jual >= current_dpp:
                    matches["harga_jual"] = harga_jual
                    logger.info(f"🔍 parse_faktur_pajak_text: ✅ Harga Jual: {harga_jual}")
                    confidence += 0.3
                else:
                    logger.info(f"🔍 parse_faktur_pajak_text: ⚠️ Harga Jual {harga_jual} < DPP {current_dpp}, will try fallback")

        elif len(signature_amounts) == 4:
            # Minimal 4-amount format: [Harga Jual, Harga Jual dup, DPP, PPN]
            dpp = signature_amounts[2]
            ppn = signature_amounts[3]

            # Only set if not already set by label extraction
            if "dpp" not in matches:
                matches["dpp"] = dpp
                logger.info(f"🔍 parse_faktur_pajak_text: ✅ Set DPP={dpp} from signature (4-amt)")
                confidence += 0.2

            if "ppn" not in matches:
                matches["ppn"] = ppn
                logger.info(f"🔍 parse_faktur_pajak_text: ✅ Set PPN={ppn} from signature (4-amt)")
                confidence += 0.2

            if "harga_jual" not in matches:
                harga_jual = signature_amounts[0]
                current_dpp = matches.get("dpp", dpp)
                if harga_jual >= current_dpp:
                    matches["harga_jual"] = harga_jual
                    logger.info(f"🔍 parse_faktur_pajak_text: ✅ Harga Jual: {harga_jual}")
                    confidence += 0.25
                else:
                    logger.info(f"🔍 parse_faktur_pajak_text: ⚠️ Harga Jual {harga_jual} < DPP {current_dpp}, will try fallback")

    else:
        logger.info(f"🔍 parse_faktur_pajak_text: ⚠️ Signature extraction insufficient (got {len(signature_amounts) if signature_amounts else 0} amounts)")

        # 🔧 NEW: Try to get DPP and PPN from labels if signature failed completely
        if "dpp" not in matches:
            dpp_from_label = _find_amount_after_label(text or "", "Dasar Pengenaan Pajak")
            if dpp_from_label is None:
                dpp_from_label = _find_amount_after_label(text or "", "DPP")
            if dpp_from_label:
                matches["dpp"] = dpp_from_label
                logger.info(f"🔍 parse_faktur_pajak_text: ✓ Found DPP from label: {dpp_from_label}")

        if "ppn" not in matches:
            ppn_from_label = _find_amount_after_label(text or "", "Jumlah PPN")
            if ppn_from_label is None:
                ppn_from_label = _find_amount_after_label(text or "", "PPN")
            if ppn_from_label:
                matches["ppn"] = ppn_from_label
                logger.info(f"🔍 parse_faktur_pajak_text: ✓ Found PPN from label: {ppn_from_label}")

    # 🔧 FIX 5: Enhanced fallback with better Harga Jual detection
    if "harga_jual" not in matches:
        logger.info("🔍 parse_faktur_pajak_text: ===== FALLBACK: Trying individual Harga Jual extraction =====")

        # Strategy 0: Look for pattern "Nilai Harga Jual dari Faktur Pajak" (from UI field description)
        logger.info("🔍 parse_faktur_pajak_text: Strategy 0: Looking for 'Nilai Harga Jual dari Faktur Pajak'")
        nilai_hj_from_desc = _find_amount_after_label(text or "", "Nilai Harga Jual dari Faktur Pajak", max_lines_to_check=2)
        if nilai_hj_from_desc and nilai_hj_from_desc >= 10000:
            dpp_check = matches.get("dpp")
            if not dpp_check or nilai_hj_from_desc >= dpp_check:
                matches["harga_jual"] = nilai_hj_from_desc
                logger.info(f"🔍 parse_faktur_pajak_text: ✅ Strategy 0: Harga Jual from description: {nilai_hj_from_desc}")
                confidence += 0.3
            else:
                logger.info(f"🔍 parse_faktur_pajak_text: ⚠️ Strategy 0: Rejected {nilai_hj_from_desc} < DPP {dpp_check}")

        # Strategy 1: Calculate from DPP + PPN (most reliable if both are correct)
        if "harga_jual" not in matches:
            dpp_value = matches.get("dpp")
            ppn_value = matches.get("ppn")

            if dpp_value and ppn_value:
                logger.info(f"🔍 parse_faktur_pajak_text: Strategy 1: Looking for Harga Jual > DPP ({dpp_value})")

                # Show diagnostic info
                amounts_gt_dpp = [amt for amt in amounts if amt > dpp_value]
                amounts_eq_dpp = [amt for amt in amounts if amt == dpp_value]

                logger.info(f"🔍 parse_faktur_pajak_text: Total amounts in text: {len(amounts)}")
                logger.info(f"🔍 parse_faktur_pajak_text: Amounts > DPP ({dpp_value}): {amounts_gt_dpp}")
                logger.info(f"🔍 parse_faktur_pajak_text: Amounts = DPP: {len(amounts_eq_dpp)} occurrences")

                # Look for amount that matches DPP + something (likely original Harga Jual)
                found = False

                if amounts_gt_dpp:
                    # 🔧 CRITICAL FIX: Don't just take any amount > DPP
                    # Look for amounts that are close to DPP + PPN (within reasonable range)
                    expected_hj = dpp_value + ppn_value

                    # Find amounts within 20% tolerance of expected Harga Jual
                    tolerance = expected_hj * 0.2
                    candidates = [amt for amt in amounts_gt_dpp if abs(amt - expected_hj) <= tolerance]

                    if candidates:
                        # Use the one closest to expected value
                        best_candidate = min(candidates, key=lambda x: abs(x - expected_hj))
                        matches["harga_jual"] = best_candidate
                        logger.info(f"🔍 parse_faktur_pajak_text: ✅ Strategy 1: Harga Jual (closest to DPP+PPN={expected_hj}): {best_candidate}")
                        confidence += 0.25
                        found = True
                    else:
                        # Fallback: Use the smallest amount > DPP (most conservative)
                        best_candidate = min(amounts_gt_dpp)
                        matches["harga_jual"] = best_candidate
                        logger.info(f"🔍 parse_faktur_pajak_text: ⚠️ Strategy 1: Using smallest amount > DPP: {best_candidate}")
                        confidence += 0.15
                        found = True

                if not found:
                    logger.info(f"🔍 parse_faktur_pajak_text: ⚠️ Strategy 1 failed - no amount > DPP found")
                    logger.warning(f"🔍 parse_faktur_pajak_text: ❌ Strategy 1 completely failed - NO amount > DPP!")

        # Strategy 2: Try focused extraction from signature section
        if "harga_jual" not in matches:
            labeled_harga_jual = _extract_harga_jual_from_signature_section(text or "")
            logger.info(f"🔍 parse_faktur_pajak_text: Strategy 2 (signature with labels): {labeled_harga_jual}")
            if labeled_harga_jual is not None and labeled_harga_jual >= 10000:
                # Validate against DPP if available
                dpp_check = matches.get("dpp")
                if not dpp_check or labeled_harga_jual >= dpp_check:
                    matches["harga_jual"] = labeled_harga_jual
                    logger.info(f"🔍 parse_faktur_pajak_text: ✓ Set Harga Jual from signature: {labeled_harga_jual}")
                    confidence += 0.2
                else:
                    logger.info(f"🔍 parse_faktur_pajak_text: ⚠️ Rejected: {labeled_harga_jual} < DPP {dpp_check}")
            else:
                logger.info(f"🔍 parse_faktur_pajak_text: ⚠️ Strategy 2 failed - no valid Harga Jual found")

        # Strategy 3: Direct label extraction with multiple variants
        if "harga_jual" not in matches:
            logger.info("🔍 parse_faktur_pajak_text: Strategy 3: Direct label extraction")
            harga_from_label = _find_amount_after_label(text or "", "Harga Jual")
            if harga_from_label is None:
                harga_from_label = _find_amount_after_label(text or "", "Harga Jual/Penggantian")
            if harga_from_label is None:
                harga_from_label = _find_amount_after_label(text or "", "Penggantian")

            logger.info(f"🔍 parse_faktur_pajak_text: Strategy 3 (label): {harga_from_label}")

            if harga_from_label is not None and harga_from_label >= 10000:
                # 🔧 CRITICAL: Validate against DPP if available
                dpp_value = matches.get("dpp")
                if dpp_value and harga_from_label >= dpp_value:
                    matches["harga_jual"] = harga_from_label
                    logger.info(f"🔍 parse_faktur_pajak_text: ✓ Set Harga Jual from label: {harga_from_label}")
                    confidence += 0.15
                elif not dpp_value:
                    # No DPP to validate against, accept it anyway
                    matches["harga_jual"] = harga_from_label
                    logger.info(f"🔍 parse_faktur_pajak_text: ✓ Set Harga Jual from label (no DPP check): {harga_from_label}")
                    confidence += 0.1
                else:
                    logger.info(f"🔍 parse_faktur_pajak_text: ✗ Harga Jual {harga_from_label} < DPP {dpp_value}, rejected")

    # Extract DPP and PPN if not already set
    if "dpp" not in matches or "ppn" not in matches:
        logger.info("🔍 parse_faktur_pajak_text: ===== FALLBACK: Extracting DPP/PPN =====")

        if len(amounts) >= 6:
            tail_amounts = amounts[-6:]
            logger.info(f"🔍 parse_faktur_pajak_text: Using tail amounts: {tail_amounts}")

            if "dpp" not in matches:
                matches["dpp"] = tail_amounts[3]
                logger.info(f"🔍 parse_faktur_pajak_text: Set DPP: {tail_amounts[3]}")
            if "ppn" not in matches:
                matches["ppn"] = tail_amounts[4]
                logger.info(f"🔍 parse_faktur_pajak_text: Set PPN: {tail_amounts[4]}")
            confidence += 0.2

        elif len(amounts) >= 2:
            # 🔧 CRITICAL FIX: Don't blindly assign largest amounts
            # This was causing DPP to be assigned to both DPP and PPN
            sorted_amounts = sorted(amounts, reverse=True)

            # Find distinct amounts (avoid duplicates)
            distinct_amounts = []
            for amt in sorted_amounts:
                if not distinct_amounts or amt != distinct_amounts[-1]:
                    distinct_amounts.append(amt)

            logger.info(f"🔍 parse_faktur_pajak_text: Distinct amounts for fallback: {distinct_amounts[:5]}")

            if "dpp" not in matches and len(distinct_amounts) >= 1:
                # DPP is typically one of the larger amounts (but not always the largest)
                # Could be at index 0 or 1
                matches["dpp"] = distinct_amounts[0]
                logger.info(f"🔍 parse_faktur_pajak_text: Fallback DPP: {distinct_amounts[0]}")

            if "ppn" not in matches and len(distinct_amounts) >= 2:
                # PPN is typically smaller than DPP (around 11-12% of DPP)
                # Look for an amount that's roughly 10-13% of DPP
                dpp_val = matches.get("dpp", distinct_amounts[0])
                fp_date = matches.get("fp_date")

                # 🔥 FIX: Use dynamic tax rate based on document date
                effective_rate = infer_tax_rate(dpp=dpp_val, ppn=None, fp_date=fp_date)
                expected_ppn = dpp_val * effective_rate
                best_ppn_candidate = None
                best_ppn_diff = float('inf')

                for amt in distinct_amounts[1:]:  # Skip first (likely DPP)
                    if amt < dpp_val:  # PPN must be less than DPP
                        diff = abs(amt - expected_ppn)
                        if diff < best_ppn_diff:
                            best_ppn_diff = diff
                            best_ppn_candidate = amt

                if best_ppn_candidate:
                    matches["ppn"] = best_ppn_candidate
                    logger.info(f"🔍 parse_faktur_pajak_text: Fallback PPN (matched ~{effective_rate*100:.0f}% rule): {best_ppn_candidate}")
                elif len(distinct_amounts) >= 2:
                    # Fallback to second distinct amount
                    matches["ppn"] = distinct_amounts[1]
                    logger.info(f"🔍 parse_faktur_pajak_text: Fallback PPN (second distinct): {distinct_amounts[1]}")

            confidence += 0.15

    # =====================================================================
    # 🔥 MULTI-ITEM INVOICE SANITY CHECK
    # On multi-item invoices the label-based extraction may pick up
    # column-header values or individual item amounts instead of the
    # summary totals.  Detect this by comparing DPP against the largest
    # amounts found in the text and re-extract from the bottom section.
    # =====================================================================
    if amounts and matches.get("dpp"):
        max_amount = max(amounts)
        current_dpp = matches["dpp"]

        # If DPP is < 50 % of the largest amount AND there are many amounts
        # in the text (multi-item indicator), the extraction is suspect.
        if current_dpp < max_amount * 0.5 and len(amounts) >= 8:
            logger.warning(
                f"\U0001f50d parse_faktur_pajak_text: \u26a0\ufe0f "
                f"DPP ({current_dpp:,.0f}) looks like an item-level value "
                f"(max amount in text = {max_amount:,.0f}).  "
                f"Re-extracting from bottom summary section."
            )

            bottom = _extract_summary_from_last_section(text or "")

            if bottom:
                for key in ('harga_jual', 'dpp', 'ppn'):
                    new_val = bottom.get(key)
                    # Only override if bottom-section value is LARGER
                    if new_val and new_val > (matches.get(key) or 0):
                        old_val = matches.get(key)
                        matches[key] = new_val
                        logger.info(
                            f"\U0001f50d parse_faktur_pajak_text: "
                            f"\u2705 Bottom-section override: "
                            f"{key} {old_val} \u2192 {new_val}"
                        )
                debug_notes.append(
                    f"Multi-item sanity check: re-extracted summary from "
                    f"bottom section (old DPP={current_dpp:,.0f}, "
                    f"new DPP={matches.get('dpp', 0):,.0f})"
                )

    # 🔧 CRITICAL FIX: Final validation and correction for Harga Jual
    logger.info("=" * 80)
    logger.info("🔍 parse_faktur_pajak_text: FINAL VALIDATION")
    logger.info("=" * 80)

    dpp_value = matches.get("dpp")
    ppn_value = matches.get("ppn")
    harga_jual_value = matches.get("harga_jual")

    logger.info(f"🔍 Current values: Harga Jual={harga_jual_value}, DPP={dpp_value}, PPN={ppn_value}")

    if harga_jual_value and dpp_value and harga_jual_value < dpp_value:
        logger.info(f"🔍 ⚠️ VALIDATION ERROR: Harga Jual ({harga_jual_value}) < DPP ({dpp_value})")
        logger.info(f"🔍 Searching for correct Harga Jual from all extracted amounts...")

        # Strategy 1: Find amounts > DPP in the tail section (most recent amounts in document)
        # These are likely from signature section
        if len(amounts) >= 6:
            tail_amounts = amounts[-6:]
            logger.info(f"🔍 Checking tail amounts: {tail_amounts}")

            # Find amounts > DPP within reasonable range (< DPP * 1.5)
            candidates_tail = [amt for amt in tail_amounts if amt > dpp_value and amt < dpp_value * 1.5]

            if candidates_tail:
                # Use the first one found (likely Harga Jual position)
                matches["harga_jual"] = candidates_tail[0]
                logger.info(f"🔍 ✅ Corrected Harga Jual from tail: {matches['harga_jual']}")
            else:
                logger.info(f"🔍 No valid candidates in tail amounts")

                # Strategy 2: Search all amounts
                candidates_all = [amt for amt in reversed(amounts) if amt > dpp_value and amt < dpp_value * 1.5]

                if candidates_all:
                    matches["harga_jual"] = candidates_all[0]
                    logger.info(f"🔍 ✅ Corrected Harga Jual from all amounts: {matches['harga_jual']}")
                else:
                    logger.info(f"🔍 ❌ Could not find valid Harga Jual > DPP")
        else:
            # Search all amounts if not enough for tail
            candidates_all = [amt for amt in reversed(amounts) if amt > dpp_value and amt < dpp_value * 1.5]

            if candidates_all:
                matches["harga_jual"] = candidates_all[0]
                logger.info(f"🔍 ✅ Corrected Harga Jual: {matches['harga_jual']}")
    elif harga_jual_value and dpp_value:
        logger.info(f"🔍 ✅ Validation passed: Harga Jual ({harga_jual_value}) >= DPP ({dpp_value})")
    else:
        logger.info(f"🔍 ⚠️ Missing values - Harga Jual: {harga_jual_value}, DPP: {dpp_value}")

    logger.info(f"🔍 parse_faktur_pajak_text: ===== FINAL RESULTS =====")
    logger.info(f"🔍 parse_faktur_pajak_text: Harga Jual: {matches.get('harga_jual')}")
    logger.info(f"🔍 parse_faktur_pajak_text: DPP: {matches.get('dpp')}")
    logger.info(f"🔍 parse_faktur_pajak_text: PPN: {matches.get('ppn')}")
    logger.info(f"🔍 parse_faktur_pajak_text: Confidence: {confidence}")

    # 🔧 LAST RESORT: If Harga Jual still not found, try to find ANY amount > DPP
    if not matches.get("harga_jual") and matches.get("dpp"):
        logger.warning("⚠️ LAST RESORT: Harga Jual not found, searching for any amount > DPP...")
        dpp_val = matches.get("dpp")

        # Find all amounts greater than DPP
        candidates = [amt for amt in amounts if amt > dpp_val]

        if candidates:
            # Use the one closest to DPP (most likely to be correct)
            # Sort by distance from DPP
            candidates_sorted = sorted(candidates, key=lambda x: x - dpp_val)
            best = candidates_sorted[0]
            matches["harga_jual"] = best
            logger.info(f"🔍 ✅ LAST RESORT: Set Harga Jual to {best} (closest amount > DPP)")
            confidence += 0.1
        else:
            # ABSOLUTE LAST RESORT: derive harga_jual from DPP + tax ratio (no 0.92 hardcode)
            ppn_val = matches.get("ppn")
            inferred_rate = infer_tax_rate(dpp=dpp_val, ppn=ppn_val, fp_date=matches.get("fp_date"))
            if inferred_rate and inferred_rate > 0:
                dpp_dec = _to_decimal(dpp_val)
                rate_dec = _to_decimal(inferred_rate)
                if dpp_dec is not None and rate_dec is not None:
                    estimated_hj = (dpp_dec * (Decimal("1") + rate_dec)).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    matches["harga_jual"] = float(estimated_hj)
                    logger.warning(
                        f"🔍 ⚠️ ABSOLUTE LAST RESORT: Estimated Harga Jual = {estimated_hj} "
                        f"(DPP × (1 + rate={inferred_rate:.4f}))"
                    )
                else:
                    matches["harga_jual"] = dpp_val
            else:
                matches["harga_jual"] = dpp_val
            confidence = min(confidence, 0.4)  # Very low confidence

    # 🔧 CRITICAL: Validation for duplicate values (bug detection)
    harga_jual_final = matches.get("harga_jual")
    dpp_final = matches.get("dpp")
    ppn_final = matches.get("ppn")

    # Check for suspicious duplications
    duplicate_detected = False

    if harga_jual_final and dpp_final and harga_jual_final == dpp_final:
        logger.warning(f"⚠️ WARNING: Harga Jual ({harga_jual_final}) sama dengan DPP ({dpp_final})")
        duplicate_detected = True

    if ppn_final and dpp_final and ppn_final == dpp_final:
        # 🔧 ENHANCED FIX: More aggressive PPN correction with dynamic rate
        ppn_corrected = False
        if dpp_final:
            fp_date = matches.get("fp_date")
            effective_rate = infer_tax_rate(dpp=dpp_final, ppn=None, fp_date=fp_date)
            expected_ppn = dpp_final * effective_rate
            best_ppn_candidate = None
            best_ppn_diff = float('inf')

            # Search for amount close to expected PPN (8-13% of DPP range)
            for amt in amounts:
                if amt != dpp_final and 0.08 * dpp_final <= amt <= 0.13 * dpp_final:
                    diff = abs(amt - expected_ppn)
                    if diff < best_ppn_diff:
                        best_ppn_diff = diff
                        best_ppn_candidate = amt

            if best_ppn_candidate:
                matches["ppn"] = best_ppn_candidate
                ppn_final = best_ppn_candidate
                logger.info(f"🔍 ✅ CORRECTED PPN from {dpp_final} to: {best_ppn_candidate} (found amount matching ~{effective_rate*100:.0f}% of DPP)")
                ppn_corrected = True
            else:
                # Last resort: Calculate PPN using effective rate
                calculated_ppn = round(dpp_final * effective_rate, 2)
                # Verify calculated PPN exists in amounts (within 1000 IDR tolerance)
                for amt in amounts:
                    if amt != dpp_final and abs(amt - calculated_ppn) <= 1000:
                        matches["ppn"] = amt
                        ppn_final = amt
                        logger.info(f"🔍 ✅ CORRECTED PPN from {dpp_final} to: {amt} (close to calculated {effective_rate*100:.0f}%: {calculated_ppn})")
                        ppn_corrected = True
                        break
                else:
                    # If no matching amount found, use calculated value
                    matches["ppn"] = calculated_ppn
                    ppn_final = calculated_ppn
                    logger.info(f"🔍 ✅ ESTIMATED PPN: {calculated_ppn} ({effective_rate*100:.0f}% of DPP, no exact match found)")
                    ppn_corrected = True
                    confidence = min(confidence, 0.5)  # Lower confidence for estimated value

        # Only log error and set duplicate flag if correction failed
        if not ppn_corrected:
            logger.error(f"❌ CRITICAL ERROR: PPN ({ppn_final}) sama dengan DPP ({dpp_final}) - CORRECTION FAILED!")
            duplicate_detected = True

    if harga_jual_final and ppn_final and harga_jual_final == ppn_final:
        logger.error(f"❌ CRITICAL ERROR: Harga Jual ({harga_jual_final}) sama dengan PPN ({ppn_final}) - INI BUG!")
        duplicate_detected = True
    # Validate Harga Jual vs DPP relationship - BEFORE checking duplicate_detected
    # This allows recovery to happen first
    if harga_jual_final and dpp_final and harga_jual_final < dpp_final:
        logger.warning(f"⚠️ WARNING: Harga Jual ({harga_jual_final}) LEBIH KECIL dari DPP ({dpp_final}) - attempting recovery...")

        # 🔥 RECOVERY: Try to find correct Harga Jual from amounts
        # Harga Jual should be >= DPP (typically DPP + PPN or with small discount)
        hj_recovered = False
        candidates = [amt for amt in amounts if amt >= dpp_final]
        if candidates:
            # Use the smallest value >= DPP (most likely correct Harga Jual)
            candidates.sort()
            recovered_hj = candidates[0]
            matches["harga_jual"] = recovered_hj
            harga_jual_final = recovered_hj
            logger.info(f"🔍 ✅ RECOVERED Harga Jual: {recovered_hj} (smallest amount >= DPP)")
            hj_recovered = True
            confidence = min(confidence, 0.6)  # Still lower confidence
        else:
            # 🔥 LAST RESORT: Calculate Harga Jual = DPP + PPN
            ppn_val = matches.get("ppn", 0)
            if ppn_val and ppn_val > 0 and ppn_val != dpp_final:
                calculated_hj = dpp_final + ppn_val
                matches["harga_jual"] = calculated_hj
                harga_jual_final = calculated_hj
                logger.info(f"🔍 ✅ CALCULATED Harga Jual: {calculated_hj} (DPP + PPN)")
                hj_recovered = True
                confidence = min(confidence, 0.5)

        if not hj_recovered:
            # Give up - set confidence very low for manual review
            logger.error(f"❌ Cannot recover Harga Jual - manual review required")
            confidence = min(confidence, 0.3)

    # Only log duplicate error if still have issues after all recovery attempts
    if duplicate_detected:
        logger.warning("⚠️ DUPLICATE VALUES DETECTED - some extraction issues occurred but may have been corrected")
        confidence = min(confidence, 0.4)  # Mark as lower confidence

    # 🔥 REMOVED: Auto-detection of PPN Type
    # PPN Type is now REQUIRED user input, not auto-detected from OCR
    # Verification will check if user's selected PPN Type matches OCR data

    # Still extract PPN rate from text for verification purposes
    ppn_rate_from_text = None
    ppn_rate_match = PPN_RATE_REGEX.search(text or "")
    if ppn_rate_match:
        raw_rate = ppn_rate_match.group("rate").replace(",", ".")
        try:
            ppn_rate_from_text = flt(raw_rate)
        except Exception:
            ppn_rate_from_text = None

    # Store extracted rate for verification (not for setting ppn_type)
    if ppn_rate_from_text:
        matches["ppn_rate_from_text"] = ppn_rate_from_text
        logger.info(f"📋 Extracted PPN rate from text: {ppn_rate_from_text}%")

    # DO NOT set ppn_type from OCR - user must select it manually
    # matches["ppn_type"] is intentionally NOT set here

    # 🔥 ERPNext v15+ Feature: Detect "DPP Nilai Lain" pattern (11/12 or 12/11)
    nilai_lain_factor = detect_nilai_lain_factor(text)
    nilai_lain_context = bool(re.search(r"nilai\s*lain", text or "", re.IGNORECASE))

    if nilai_lain_context and not nilai_lain_factor:
        inferred_factor, infer_reason = _infer_nilai_lain_factor_from_amounts(matches.get("dpp"), matches.get("ppn"))
        if inferred_factor:
            nilai_lain_factor = inferred_factor
            reason_label = {
                "matched_by_ppn_ratio": "matched by ppn≈12% of dpp",
                "default_policy": "default 11/12 policy",
            }.get(infer_reason, infer_reason)
            note = (
                "DPP Nilai Lain detected without explicit fraction; "
                f"factor inferred from DPP/PPN: {inferred_factor:.4f} ({reason_label})"
            )
            debug_notes.append(note)
            # Force manual review path by lowering confidence for inferred-factor scenario
            confidence = min(confidence, 0.6)
            logger.warning(f"⚠️ {note}")

    if nilai_lain_factor:
        logger.info(f"🔍 DPP Nilai Lain factor detected: {nilai_lain_factor:.4f}")

        dpp_current = matches.get("dpp")
        harga_jual_derived = _compute_harga_jual_from_dpp_nilai_lain(dpp_current, nilai_lain_factor)

        # Re-check explicit OCR/label extraction so derived fallback values don't override business rule
        explicit_hj = None
        for hj_label in (
            "Harga Jual / Penggantian / Uang Muka / Termin",
            "Harga Jual/Penggantian/Uang Muka/Termin",
            "Harga Jual / Penggantian / Uang Muka",
            "Harga Jual/Penggantian",
            "Harga Jual / Penggantian",
            "Harga Jual",
        ):
            explicit_hj = _find_amount_after_label(text or "", hj_label, max_lines_to_check=2)
            if explicit_hj:
                break

        # Prioritize explicit OCR/extracted Harga Jual if present and valid
        if explicit_hj and dpp_current and float(explicit_hj) >= float(dpp_current):
            matches["harga_jual"] = float(_to_decimal(explicit_hj) or explicit_hj)

            # Guardrail: if derived and extracted differ significantly, lower confidence and add debug note
            if harga_jual_derived:
                extracted_dec = _to_decimal(explicit_hj)
                derived_dec = _to_decimal(harga_jual_derived)
                if extracted_dec and derived_dec and extracted_dec > 0:
                    diff_pct = abs((extracted_dec - derived_dec) / extracted_dec) * Decimal("100")
                    if diff_pct > Decimal("1.5"):
                        confidence = min(confidence, 0.7)
                        mismatch_note = (
                            "DPP Nilai Lain guardrail: extracted harga_jual differs from derived value "
                            f"(extracted={float(extracted_dec):,.2f}, derived={float(derived_dec):,.2f}, diff={float(diff_pct):.2f}%)"
                        )
                        debug_notes.append(mismatch_note)
                        logger.warning(f"⚠️ {mismatch_note}")
        elif harga_jual_derived:
            matches["harga_jual"] = harga_jual_derived
            logger.info(
                f"✅ DPP Nilai Lain: derived Harga Jual from DPP using factor {nilai_lain_factor:.4f}: "
                f"{dpp_current:,.2f} -> {harga_jual_derived:,.2f}"
            )

    # � FIX: Set tax_rate from infer_tax_rate() for validation
    # This ensures doctype validation uses the correct rate (11% or 12%)
    dpp_final_for_rate = matches.get("dpp")
    ppn_final_for_rate = matches.get("ppn")
    fp_date_for_rate = matches.get("fp_date")
    inferred_rate = infer_tax_rate(dpp=dpp_final_for_rate, ppn=ppn_final_for_rate, fp_date=fp_date_for_rate)
    matches["tax_rate"] = inferred_rate
    logger.info(f"🔍 parse_faktur_pajak_text: Inferred tax_rate = {inferred_rate} (based on DPP={dpp_final_for_rate}, PPN={ppn_final_for_rate}, date={fp_date_for_rate})")

    # 🔥 CRITICAL VALIDATION: Detect if DPP and PPN have been SWAPPED
    # Common bug: When summary fields are on same line, DPP might get PPN value and vice versa
    if dpp_final_for_rate and ppn_final_for_rate:
        # PPN should always be smaller than DPP (typically 11-12% of DPP)
        if ppn_final_for_rate > dpp_final_for_rate:
            logger.error(
                f"🚨 CRITICAL BUG DETECTED: PPN ({ppn_final_for_rate:,.0f}) > DPP ({dpp_final_for_rate:,.0f})! "
                f"Values appear to be SWAPPED. FIXING..."
            )
            # Swap the values
            matches["dpp"] = ppn_final_for_rate
            matches["ppn"] = dpp_final_for_rate
            dpp_final_for_rate, ppn_final_for_rate = ppn_final_for_rate, dpp_final_for_rate
            logger.info(f"✅ Values swapped: DPP={dpp_final_for_rate:,.0f}, PPN={ppn_final_for_rate:,.0f}")

            # Recalculate tax rate with corrected values
            inferred_rate = infer_tax_rate(dpp=dpp_final_for_rate, ppn=ppn_final_for_rate, fp_date=fp_date_for_rate)
            matches["tax_rate"] = inferred_rate
            logger.info(f"✅ Recalculated tax_rate = {inferred_rate*100:.0f}% after swap")

            # Add warning note
            swap_note = f"⚠️ AUTO-CORRECTED: DPP and PPN were swapped during extraction"
            debug_notes.append(swap_note)

        # Additional validation: Check if PPN matches expected value based on DPP and rate
        expected_ppn = dpp_final_for_rate * inferred_rate
        ppn_diff = abs(ppn_final_for_rate - expected_ppn)
        ppn_diff_pct = (ppn_diff / expected_ppn * 100) if expected_ppn > 0 else 0

        if ppn_diff_pct > 5:  # More than 5% difference is suspicious
            logger.warning(
                f"⚠️ VALIDATION WARNING: PPN mismatch detected! "
                f"Expected: {expected_ppn:,.0f} ({inferred_rate*100:.0f}% of DPP), "
                f"Got: {ppn_final_for_rate:,.0f}, "
                f"Difference: {ppn_diff_pct:.1f}%"
            )
            # Flag for manual review
            confidence = min(confidence, 0.75)
        else:
            logger.info(f"✅ PPN validation passed: {ppn_final_for_rate:,.0f} ≈ {expected_ppn:,.0f} (diff: {ppn_diff_pct:.1f}%)")

    # �🔧 VALIDATION: Check for suspicious Harga Jual = DPP (possible bug)
    harga_jual_final = matches.get("harga_jual")
    dpp_final = matches.get("dpp")

    if harga_jual_final and dpp_final and abs(harga_jual_final - dpp_final) < 1:
        logger.warning(f"⚠️ SUSPICIOUS: Harga Jual ({harga_jual_final}) equals DPP ({dpp_final})")
        logger.warning(f"⚠️ This may indicate extraction error. Please verify manually.")
        # Set confidence lower to flag for manual review
        confidence = min(confidence, 0.70)

    summary = {
        "faktur_pajak": {
            "nomor_seri": matches.get("fp_no"),
            "pengusaha_kena_pajak": {
                "nama": seller_name,
                "npwp": matches.get("npwp"),
                "alamat": seller_address,
            },
            "pembeli": {
                "nama": buyer_name,
                "npwp": buyer_npwp,
                "alamat": buyer_address,
            },
        },
        "ringkasan_pajak": {
            "harga_jual": matches.get("harga_jual"),
            "potongan_harga": matches.get("potongan_harga"),
            "dasar_pengenaan_pajak": matches.get("dpp"),
            "jumlah_ppn": matches.get("ppn"),
        },
        "validation_notes": debug_notes,
    }

    matches["notes"] = json.dumps(summary, ensure_ascii=False, indent=2)

    filtered_matches = {key: value for key, value in matches.items() if key in ALLOWED_OCR_FIELDS}
    return filtered_matches, round(min(confidence, 0.95), 2)

