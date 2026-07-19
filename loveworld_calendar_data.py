"""
loveworld_calendar_data.py

The LoveWorld Ministry Programs Calendar (July 2026 - February 2027),
parsed from the official calendar PDF into (name, date) pairs. Used
by the /calendar/import-loveworld route to bulk-load these into
calendar_events, each auto-classified for priority and guidance via
event_intelligence.py.

Multi-day programs are recorded once, on their start date, with the
date range noted in the name itself (e.g. "Jul 3-4") so they don't
generate a separate prep-alert for every single day.
"""

LOVEWORLD_EVENTS = [
    ("Luke 10:9 Conference (Jul 3-4)", "2026-07-03"),
    ("July Global Communion Service", "2026-07-05"),
    ("Mid-Year Thanksgiving Service", "2026-07-05"),
    ("Road to Healing Streams Live Healing Services (Jul 9-23)", "2026-07-09"),
    ("Global Prayer and Fasting (Jul 17-18)", "2026-07-17"),
    ("Healing Streams Live Healing Services (Jul 24-26)", "2026-07-24"),
    ("Healing Streams Festival of Miracles (Jul 27 - Aug 9)", "2026-07-27"),

    ("August Global Communion Service", "2026-08-02"),
    ("Global Prayer and Fasting (Aug 3-4)", "2026-08-03"),
    ("A Night of A Thousand Crusades Nation Edition", "2026-08-21"),

    ("Haven Convention (Sep 4-5)", "2026-09-04"),
    ("September Global Communion Service", "2026-09-06"),
    ("YLWS Season 12 Phase 4 (Sep 9-11)", "2026-09-09"),
    ("Global Miracle Faith Seminar (Sep 12-13)", "2026-09-12"),
    ("Global Kids Connect with Pastor Chris", "2026-09-13"),
    ("Loveworld Media Expo (Sep 17-19)", "2026-09-17"),
    ("Praise Night with Pastor Chris", "2026-09-20"),
    ("Global Day of Prayer 27th Edition (Sep 25-26)", "2026-09-25"),
    ("Global Prayer and Fasting (Sep 25-27)", "2026-09-25"),

    ("ReachOut 24-Hour Rhapathon (Oct 2-3)", "2026-10-02"),
    ("October Global Communion Service", "2026-10-04"),
    ("Healing Streams Live Healing Services (Oct 23-25)", "2026-10-23"),
    ("Global Prayer and Fasting (Oct 27-29)", "2026-10-27"),

    ("November Global Communion Service", "2026-11-01"),
    ("International Pastors' Conference (Nov 9-11)", "2026-11-09"),
    ("International Pastors' & Partners' Conference (Nov 12-15)", "2026-11-12"),
    ("Loveworld Partners' Awards", "2026-11-14"),
    ("Global Thanksgiving (Morning)", "2026-11-15"),
    ("Praise Night with Pastor Chris (Evening)", "2026-11-15"),
    ("Global Day of Prayer 28th Edition (Nov 27-28)", "2026-11-27"),
    ("Global Prayer and Fasting (Nov 27-29)", "2026-11-27"),

    ("IPPC in Your City (1st Option, Dec 2-5)", "2026-12-02"),
    ("December Global Communion Service", "2026-12-06"),
    ("December 6th Midnight Party", "2026-12-06"),
    ("December 7th Royal Thanksgiving Service", "2026-12-07"),
    ("December 7th Banquet", "2026-12-07"),
    ("End of the Year Thanksgiving (1st Option)", "2026-12-13"),
    ("Annual Staff Thanksgiving", "2026-12-17"),
    ("Loveworld Staff Awards", "2026-12-18"),
    ("End of the Year Thanksgiving (2nd Option)", "2026-12-20"),
    ("LIMA Awards", "2026-12-20"),
    ("Christmas Eve Praise Service with Pastor Chris", "2026-12-24"),
    ("Sons of Ministry Conference (Dec 27-29)", "2026-12-27"),
    ("Global Prayer and Fasting (Dec 29-30)", "2026-12-29"),
    ("New Year's Eve Service", "2026-12-31"),

    ("January Global Communion Service", "2027-01-03"),
    ("IPPC in Your City (2nd Option, Jan 6-9)", "2027-01-06"),
    ("IPPC in Your City (3rd Option, Jan 13-16)", "2027-01-13"),
    ("Global Service with Pastor Chris", "2027-01-17"),
    ("Global Prayer and Fasting (Jan 19-21)", "2027-01-19"),

    ("YLWS Season 13 Phase 1 (Feb 3-5)", "2027-02-03"),
    ("February Global Communion Service", "2027-02-07"),
    ("First-Fruit Service (1st Option)", "2027-02-07"),
    ("MBTC 18 (Feb 8-12)", "2027-02-08"),
    ("First-Fruit Service (2nd Option)", "2027-02-14"),
    ("Praise Night with Pastor Chris", "2027-02-21"),
    ("Global Prayer and Fasting (Feb 23-25)", "2027-02-23"),
]
