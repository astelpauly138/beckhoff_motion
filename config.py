"""
config.py — All constants, credentials, and lookup tables.
"""

SUPABASE_URL = "https://kmdacerhdpfuxccahrtt.supabase.co"
SUPABASE_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImttZGFjZXJoZHBmdXhjY2FocnR0Iiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc3NTE5MzkyOSwiZXhwIjoyMDkwNzY5OTI5fQ"
    ".0uERMd0M73obqKO1ucocrPvLiKyrDa-m8U9uASIKZLI"
)

WORKDIR = r"C:\Users\Astel\Desktop\beckhoff_motion"
WAYBACK_BASE = "https://web.archive.org/web"

BATCH_SIZE = 20
SPEC_BATCH_SIZE = 50
WAYBACK_DELAY_MIN = 0.4
WAYBACK_DELAY_MAX = 0.9
SUPABASE_TIMEOUT = 30
SCRAPE_TIMEOUT = 40
MAX_RETRIES = 4

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# URL slugs that are navigation/info pages, not product pages
SKIP_SLUGS = frozenset({
    "tabular-product-overview",
    "product-finder-motion",
    "motion-news",
    "servo-drive-news",
    "distributed-servo-drive-system-news",
    "xts-linear-product-transport-news",
    "planetary-gear-news",
    "drive-technology-twinsafe-news",
    "compact-drive-system-news",
    "first-steps-with-xplanar",
    "motion-specific-accessories",
    "software",
})

# URL of the tabular product overview page (static, best data source)
TABULAR_OVERVIEW_URL = "https://www.beckhoff.com/en-en/products/motion/tabular-product-overview/"

# Known category slug → display name (from existing motion_scraper.py)
CATEGORY_NAMES = {
    "atro-automation-technology-for-robotics": "ATRO - Automation Technology for Robotics",
    "compact-drive-technology": "Compact Drive Technology",
    "distributed-drive-systems": "Distributed Drive Systems",
    "distributed-drive-technology": "Distributed Drive Technology",
    "distributed-servo-drive-systems": "Distributed Servo Drive Systems",
    "economy-drive-system": "Economy Drive System",
    "economy-drives-for-low-to-mid-range-power-requirements": "Economy Drives for Low to Mid-Range Power",
    "frequency-inverter": "Frequency Inverter",
    "motion-software": "Motion Software",
    "motion-specific-accessories": "Motion-Specific Accessories",
    "oct-one-cable-technology": "OCT - One Cable Technology",
    "planetary-gears": "Planetary Gears",
    "rotary-servomotors": "Rotary Servomotors",
    "servo-drives": "Servo Drives",
    "translatory-servomotors": "Translatory Servomotors",
    "twinsafe-safe-drive-technology": "TwinSAFE Safe Drive Technology",
    "xplanar-planar-motor-system": "XPlanar Planar Motor System",
    "xts-ecoline-motor-module": "XTS Ecoline Motor Module",
    "xts-hygienic": "XTS Hygienic",
    "xts-linear-product-transport": "XTS Linear Product Transport",
    "xts-with-nct": "XTS with NCT",
    "ami8100-compact-integrated-servo-drive-as-ethercat-slave-with-ds402-profile": "AMI8100 Compact Integrated Servo Drive",
    "al8000-and-al8100-linear-motors-with-one-cable-technology": "AL8000/AL8100 Linear Motors with OCT",
    "am8000-am8100-am8500-endat-3-encoder-with-sil-3-safety-integration": "AM8xxx - EnDat 3 Encoder with SIL3",
    "am8000-am8500-backlash-free-permanent-magnet-holding-brake": "AM8xxx - Holding Brake",
    "am8000-am8500-external-axial-ventilation-ip65": "AM8xxx - External Axial Ventilation IP65",
    "beckhoff-smart-system-diagnosis-b-ssd": "Beckhoff Smart System Diagnosis (B-SSD)",
    "tf5850-leave-and-arrive": "TF5850 - Leave and Arrive",
}
