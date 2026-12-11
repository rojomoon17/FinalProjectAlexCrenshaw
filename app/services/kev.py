# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Keep a local copy of CISA's Known Exploited Vulnerabilities (KEV) catalog.

The catalog is one JSON file listing every CVE that CISA has evidence attackers
are exploiting. We download it once a day and store it in the kev_entries table,
so pages never wait on CISA and the app still works if CISA is unreachable.
"""

import re
from datetime import date, timedelta

import requests
from flask import current_app

from app.extensions import db
from app.models import KevEntry, SyncLog, utcnow

# The whole ID must be a CVE ID (unlike extract_cves, which searches inside text).
_CVE_ID = re.compile(r"^CVE-[0-9]{4}-[0-9]{4,7}$")
_CWE_ID = re.compile(r"^CWE-[0-9]{1,5}$")
_LINK = re.compile(r"https?://[^\s;]+")

# Columns added after the first version. An older database is missing them.
NEW_KEV_COLUMNS = {"notes", "cwes"}


class KevSyncError(Exception):
    """The KEV catalog couldn't be downloaded or didn't look like the KEV catalog."""


def _parse_date(value):
    """CISA dates look like "2024-04-12". Return None if missing or malformed."""
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _text(item, key, max_length):
    """Read a string field and cut it to the column's size."""
    value = item.get(key)
    return str(value)[:max_length] if value is not None else None


def _cwes(item):
    """CISA lists weakness types like ["CWE-77"]. Keep valid IDs, comma-separated."""
    values = item.get("cwes")
    if not isinstance(values, list):
        return None
    valid = [str(value).strip().upper() for value in values if _CWE_ID.match(str(value).strip().upper())]
    return ",".join(valid)[:200] or None


def kev_links(notes):
    """The web links in an entry's notes (CISA separates them with " ; ").
    Only http(s) links are returned, at most 5, so nothing else can become a link."""
    return _LINK.findall(notes or "")[:5]


def kev_cwe_list(cwes):
    """The stored comma-separated CWE IDs as a list."""
    return [cwe for cwe in (cwes or "").split(",") if cwe]


def kev_table_is_outdated():
    """True if kev_entries exists but was created before the notes/cwes columns.

    db.create_all() never changes an existing table, so `flask init-db` uses this
    to rebuild just this table. It only holds downloaded catalog data, which the
    next `flask sync-kev` puts back; no user data lives in it.
    """
    inspector = db.inspect(db.engine)
    if not inspector.has_table(KevEntry.__tablename__):
        return False
    columns = {column["name"] for column in inspector.get_columns(KevEntry.__tablename__)}
    return not NEW_KEV_COLUMNS <= columns


def parse_kev(data):
    """Turn the catalog's JSON into KevEntry objects (not yet saved).

    Raises KevSyncError if the JSON doesn't have the expected shape.
    Entries without a valid CVE ID are skipped; repeated IDs are kept once.
    """
    if not isinstance(data, dict) or not isinstance(data.get("vulnerabilities"), list):
        raise KevSyncError("Response has no 'vulnerabilities' list.")

    entries = {}
    for item in data["vulnerabilities"]:
        if not isinstance(item, dict):
            continue
        cve_id = str(item.get("cveID", "")).strip().upper()
        if not _CVE_ID.match(cve_id):
            continue
        entries[cve_id] = KevEntry(
            cve_id=cve_id,
            vendor_project=_text(item, "vendorProject", 200),
            product=_text(item, "product", 200),
            vulnerability_name=_text(item, "vulnerabilityName", 500),
            date_added=_parse_date(item.get("dateAdded")),
            due_date=_parse_date(item.get("dueDate")),
            short_description=_text(item, "shortDescription", 5000),
            required_action=_text(item, "requiredAction", 5000),
            known_ransomware_use=_text(item, "knownRansomwareCampaignUse", 20),
            notes=_text(item, "notes", 5000),
            cwes=_cwes(item),
        )

    if not entries:
        raise KevSyncError("Catalog contained no valid entries.")
    return list(entries.values())


def download_kev(url):
    """Fetch the catalog JSON. Raises KevSyncError on any network or format problem."""
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as error:
        raise KevSyncError(f"Download failed: {error}") from error


def sync_kev(url=None):
    """Download the catalog and replace the local copy. Returns the entry count.

    The old rows are deleted and the new ones inserted in ONE transaction, so if
    anything fails the previous copy is kept and the app keeps working.
    """
    url = url or current_app.config["KEV_FEED_URL"]
    try:
        data = download_kev(url)
        entries = parse_kev(data)

        db.session.execute(db.delete(KevEntry))
        db.session.add_all(entries)
        db.session.add(
            SyncLog(job="kev", ok=True, count=len(entries),
                    message=f"catalogVersion {data.get('catalogVersion', 'unknown')}"[:500])
        )
        db.session.commit()
        return len(entries)
    except Exception as error:
        db.session.rollback()  # undo the delete, keeping the old catalog
        db.session.add(SyncLog(job="kev", ok=False, count=0, message=str(error)[:500]))
        db.session.commit()
        if isinstance(error, KevSyncError):
            raise
        raise KevSyncError(str(error)) from error


def kev_is_stale(max_age_hours=24):
    """True if there has been no successful KEV sync in the last `max_age_hours`."""
    last_ok = db.session.scalar(
        db.select(SyncLog.ran_at).filter_by(job="kev", ok=True).order_by(SyncLog.ran_at.desc())
    )
    return last_ok is None or utcnow() - last_ok > timedelta(hours=max_age_hours)


def lookup_kev(cve_id):
    """Return the KevEntry for one CVE ID, or None if it isn't in the catalog."""
    if not cve_id:
        return None
    return db.session.get(KevEntry, cve_id.strip().upper())


def kev_matches(cve_ids):
    """Given some CVE IDs, return {cve_id: KevEntry} for the ones in the catalog."""
    if not cve_ids:
        return {}
    rows = db.session.scalars(db.select(KevEntry).where(KevEntry.cve_id.in_(list(cve_ids))))
    return {entry.cve_id: entry for entry in rows}
