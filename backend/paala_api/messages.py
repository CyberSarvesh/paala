"""The Hindi lines a farmer sees and hears. A Hindi speaker must check every one (WO-07).

SCHEDULED, COVER and REPLAN are the plan's wording. SAFE and DONE were added here.
"""
from planner.schedule import powered_minutes

LINES = {
    "SCHEDULED": "{name} जी, आज रात आपके {crop} के खेत में पाला पड़ने का खतरा है। आपकी पानी की बारी {time} बजे है। आपको {minutes} मिनट मिलेंगे।",
    "REPLAN": "{name} जी, बिजली जाने से समय बदल गया है। आपकी नई बारी {time} बजे है।",
    "COVER": "{name} जी, आज रात आपके खेत में पाले का खतरा है, लेकिन पंप की बारी समय पर नहीं आ पाएगी। छोटे पौधों और नर्सरी को पुआल या कपड़े से ढक दीजिए।",
    "SAFE": "{name} जी, आज रात आपके {crop} के खेत में पाले का खतरा कम है। आज कुछ करने की ज़रूरत नहीं है।",
    "DONE": "{name} जी, आपके {crop} के खेत में पानी लग चुका है।",
}
CROPS = {"mustard": "सरसों", "potato": "आलू"}
NAMES_HI = {
    "Ramesh": "रमेश", "Suresh": "सुरेश", "Kamla": "कमला", "Mahendra": "महेंद्र", "Geeta": "गीता",
    "Bhanwar": "भँवर", "Santosh": "संतोष", "Rukmini": "रुक्मिणी", "Hanuman": "हनुमान", "Sita": "सीता",
    "Mohan": "मोहन", "Prem": "प्रेम", "Laxmi": "लक्ष्मी", "Ramprasad": "रामप्रसाद", "Kailash": "कैलाश",
    "Saroj": "सरोज", "Gopal": "गोपाल", "Bhagwati": "भगवती", "Shankar": "शंकर", "Manju": "मंजू",
    "Jagdish": "जगदीश", "Pushpa": "पुष्पा", "Om Prakash": "ओम प्रकाश", "Dhapu": "धापू",
}


def clock_hi(minute):
    """Minutes after 18:00 as a time a person would say."""
    hour, mins = divmod(18 * 60 + minute, 60)
    hour %= 24
    part = "शाम" if 17 <= hour < 20 else "सुबह" if 4 <= hour < 12 else "रात"
    return f"{part} {hour % 12 or 12}:{mins:02d}"


def message(entry, props, windows, previous=None):
    """The line for one field's plan entry. previous is its entry in the plan before a power cut."""
    farmer = str(props.get("farmer", "")).removesuffix(" (fictional)")
    kind, start = entry["status"], entry.get("start_min")
    words = {"name": NAMES_HI.get(farmer, farmer or "किसान"), "crop": CROPS.get(props.get("crop"), "फसल")}
    if kind == "SCHEDULED":
        words["time"] = clock_hi(start)
        words["minutes"] = powered_minutes(entry["end_min"], windows) - powered_minutes(start, windows)
        if previous is not None and previous.get("start_min") != start:
            kind = "REPLAN"
    return LINES[kind].format(**words)
