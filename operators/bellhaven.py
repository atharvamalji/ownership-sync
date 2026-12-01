"""Operator definition: everything specific to one operator lives here (data, not logic)."""
KEY = "bellhaven"
NAME = "Bellhaven Senior Living"
SITE = "https://analyst-assessment-production.up.railway.app"
PARENT_ID = "0015QAPLGS3FVYEEEM"          # Bellhaven Senior Living (Parent Account)
SCRAPER = "ownership_sync.sources.bellhaven"
MIN_LOCATIONS = 20                         # abort if the scrape returns fewer (site down / layout changed)

# Accounts the pipeline must never touch (scratch accounts created while API write-testing).
IGNORE_ACCOUNT_IDS = {"001AEA925D4A7F57CD", "001BD6E21E5B1266B1"}

# Website care offering -> CRM care_type vocabulary (used when creating accounts).
CARE_TYPE_MAP = {
    "Assisted Living": "Assisted Living",
    "Memory Support": "Memory Care",
    "Short-Term Rehabilitation & Nursing": "Skilled Nursing",
}
