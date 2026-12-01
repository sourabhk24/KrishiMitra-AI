"""Minimal valid request bodies, shown pre-filled in Swagger (/docs).

Without these, Swagger generates every optional field as "string"/0,
which fails validation (e.g. district "string" is not a real district).
"""

CREATE = {
    "farmers": {
        "mobile_number": "9876543210",
        "farmer_name": "Ramesh Patil",
        "district": "Nashik",
        "village": "Niphad",
        "consent": True,
    },
    "farms": {
        "farmer_id": "KMF00001",
        "farm_name": "Plot A",
        "main_crop": "द्राक्षे (Grapes)",
        "farm_area": 2.5,
        "latitude": 20.08,
        "longitude": 74.11,
    },
    "weekly_observations": {
        "farmer_id": "KMF00001",
        "farm_id": "KMP00001",
        "observation_date": "2026-12-01",
        "district": "Nashik",
        "crop_stage": "फुलोरा (Flowering)",
        "disease_found": True,
        "disease_name": "भुरी (Powdery Mildew)",
        "disease_severity": "मध्यम (Medium)",
        "weekly_consent": True,
    },
    "harvest_reports": {
        "farmer_id": "KMF00001",
        "farm_id": "KMP00001",
        "harvest_date": "2027-03-15",
        "total_yield": 12000,
        "selling_price_per_kg": 60,
        "harvest_consent": True,
    },
    "prunings": {
        "farm_id": "KMP00001",
        "pruning_date": "2026-10-05",
        "pruning_type": "forward",
    },
}

UPDATE = {
    "farmers": {"village": "Pimpalgaon Baswant", "smartphone": True},
    "farms": {"latitude": 20.08, "longitude": 74.11},
    "weekly_observations": {"disease_severity": "जास्त (High)"},
    "harvest_reports": {"crop_sold": True},
    "prunings": {"notes": "Hydrogen cyanamide applied"},
}


def openapi(examples: dict, table: str) -> dict | None:
    body = examples.get(table)
    return {"minimal": {"summary": "Minimal valid example", "value": body}} if body else None
