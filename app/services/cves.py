# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Find CVE IDs (like CVE-2024-3400) in article text.

Limitation: this only finds vulnerabilities written as a CVE ID. A story that
says "a new Cisco zero-day" without the ID won't be matched, and the free news
APIs only give us the title, description and a short snippet, not the full article.
"""

import re

# Dashes that news sites use in place of a plain hyphen: hyphen (U+2010),
# non-breaking hyphen (U+2011), en dash (U+2013) and em dash (U+2014).
_DASH = "[-‐‑–—]"

# CVE-<4-digit year>-<4 to 7 digit number>. [0-9] rather than \d, because in Python
# \d also matches digits from other alphabets (e.g. Arabic-Indic numerals).
# \b on both ends means "CVE-2024-12345678" (too many digits) or "XCVE-..." don't match.
CVE_PATTERN = re.compile(rf"\bCVE{_DASH}([0-9]{{4}}){_DASH}([0-9]{{4,7}})\b", re.IGNORECASE)


def extract_cves(text):
    """Return the unique CVE IDs in `text`, in the standard form "CVE-YYYY-NNNN",
    sorted by year and then number. Returns [] for empty or missing text."""
    if not text:
        return []

    # Rebuild each ID with a plain hyphen and uppercase "CVE", so every dash/case
    # variant becomes one standard form. The digits are kept exactly as written.
    found = {f"CVE-{year}-{number}" for year, number in CVE_PATTERN.findall(text)}

    # Sort by number value, so CVE-2024-9999 comes before CVE-2024-10000.
    return sorted(found, key=lambda cve: tuple(int(part) for part in cve.split("-")[1:]))
