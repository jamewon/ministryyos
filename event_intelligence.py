"""
event_intelligence.py

Rule-based guidance for ministry calendar events: priority level, how
to mobilize/coordinate your cells and team, and how to personally
prepare. This is deliberately rule-based (keyword matching), not an
AI call — it works instantly, needs no API key, and gives the same
answer every time for the same event type, which matters for
something you're relying on to plan around.

Matching is by keyword found in the event name, checked in order —
first match wins, so more specific keywords are listed first. Falls
back to a generic default for anything unrecognized.
"""

# Each entry: (keyword, priority, default_prep_weeks, mobilization_notes, personal_prep_notes)
RULES = [
    ("IPPC", "high", 3,
     "If hosting an 'IPPC in Your City' option, start venue, logistics, and volunteer "
     "planning at least 3 weeks out. Communicate the specific date option to your "
     "leadership team early. If attending centrally, coordinate delegate registration "
     "and travel. Delegate day-to-day pastoral care to your cell leaders for the days "
     "you'll be away.",
     "Block this out on your calendar now. Prepare a handover briefing for your cell "
     "leaders covering follow-ups, attendance, and any urgent pastoral matters."),

    ("International Pastors", "high", 3,
     "Coordinate delegate registration and travel early. Communicate any local "
     "responsibilities to your leadership team, and delegate pastoral oversight for "
     "the days you'll be attending.",
     "Block your calendar early. Prepare specific questions or growth areas you want "
     "to focus on."),

    ("Healing Streams", "high", 2,
     "Mobilize prayer and prayer-partner teams. Publicize broadcast times across every "
     "cell and platform. Prepare a process for collecting testimonies. Coordinate with "
     "your media team for streaming, and arrange a follow-up/counseling team for new "
     "contacts reached through the broadcast.",
     "Pray specifically for a strong healing anointing over the services. Prepare your "
     "own testimony (or a family member's) in case there's an opportunity to share. "
     "Test any streaming/hosting setup days ahead, not hours ahead."),

    ("Global Communion", "high", 1,
     "Ensure communion elements are prepared and distributed in advance. Brief ushers "
     "and the protocol team. Promote church-wide attendance, and confirm media/livestream "
     "setup with cell leaders reminding their members.",
     "Set aside personal prayer time before administering communion. Review the "
     "month's testimonies you might share. Prioritize your own rest and spiritual "
     "preparation beforehand."),

    ("Prayer and Fasting", "high", 1,
     "Communicate fasting guidelines and prayer points to every cell early. Organize "
     "corporate prayer sessions with clear timings, and encourage cells to fast/pray "
     "together where possible.",
     "Plan your personal fasting schedule realistically around your other "
     "commitments. Get extra rest beforehand. Prepare a short devotional or word to "
     "share with your brethren during the fast."),

    ("Day of Prayer", "high", 1,
     "Cascade the specific prayer points and timing to every cell well ahead of time. "
     "Coordinate corporate participation, and track engagement across your cells.",
     "Set your own prayer targets for the day. Prepare to lead by example — your own "
     "visible participation encourages the congregation's."),

    ("Rhapathon", "high", 2,
     "Rally your distribution team and set a clear per-cell distribution target. "
     "Ensure adequate Rhapsody of Realities copies (print or digital) are ready. "
     "Organize volunteer shifts to cover the full 24 hours, and publicize "
     "distribution points.",
     "Decide your own personal outreach participation slot. Personally follow up "
     "with each cell leader on their committed target."),

    ("ReachOut", "high", 2,
     "Rally your distribution/outreach team and set clear targets per cell. Ensure "
     "materials are ready and organize volunteer shifts.",
     "Commit to a personal outreach target and follow up with your team."),

    ("Crusade", "high", 2,
     "Distribute crusade materials and information across every cell. Organize "
     "outreach/invitation teams, and coordinate logistics if hosting a physical "
     "viewing or participation point.",
     "Personally invite a specific number of contacts. Prepare your own outreach "
     "targets and prayer focus for souls."),

    ("Sons of Ministry", "high", 2,
     "Coordinate your attendance and travel. Delegate pastoral oversight to trusted "
     "leaders while you're away, and prepare a debrief plan to share key insights "
     "with your team afterward.",
     "Block your calendar early. Prepare specific questions or growth areas you want "
     "to focus on during the conference."),

    ("Thanksgiving", "high", 2,
     "Plan the service program (testimonies, giving, praise). Coordinate ushers, "
     "media, and protocol. Encourage members to prepare something to give thanks "
     "with, and to bring guests.",
     "Take time to personally reflect on the season's testimonies. Prepare your own "
     "word or moment of thanksgiving."),

    ("Midnight Party", "high", 2,
     "Plan event logistics (venue, decor, catering) and volunteer teams early. "
     "Publicize widely and encourage members to bring guests. Coordinate media "
     "coverage.",
     "Plan your own family/personal time around the event."),

    ("Banquet", "high", 2,
     "Plan event logistics and volunteer teams early. Coordinate invitations and "
     "catering/decor well ahead of time.",
     "Plan your own schedule and any personal hosting responsibilities early."),

    ("Christmas Eve", "high", 2,
     "Plan the service program, decor, and volunteer teams early. Publicize widely "
     "and encourage members to bring guests.",
     "Protect personal/family time around the service; prepare a short personal "
     "reflection for the occasion."),

    ("New Year's Eve", "high", 2,
     "Plan the service program and volunteer teams early. Publicize widely.",
     "Prepare a personal word or reflection to close the year."),

    ("Global Service", "high", 1,
     "Publicize the service broadly and encourage full attendance/viewing. "
     "Coordinate ushers and media.",
     "Come prepared spiritually — this is a flagship service."),

    ("Praise Night", "high", 1,
     "Publicize the broadcast time across every cell. Consider organizing a "
     "corporate viewing/worship gathering. Brief ushers/protocol if hosting one.",
     "Set your heart in an attitude of worship beforehand."),

    ("Miracle Faith Seminar", "medium", 1,
     "Publicize the seminar broadcast. Encourage cell leaders to gather members to "
     "watch together, and prepare a follow-up discussion afterward.",
     "Prepare your own faith-building notes from past seminars, and plan how you'll "
     "reinforce the teaching in the following weeks."),

    ("Media Expo", "medium", 2,
     "Register your media team members ahead of time. Prepare a summary of your "
     "church's current media work, and assign someone to bring back key learnings.",
     "Review your own media strategy gaps beforehand so you know what to look for."),

    ("YLWS", "medium", 1,
     "Coordinate with your youth leader on registration and attendance. Remind "
     "youth and young adults early, and prepare local viewing arrangements if "
     "broadcast.",
     "Identify specific young people who'd benefit most and personally encourage "
     "them to attend."),

    ("Kids Connect", "medium", 1,
     "Coordinate with your children's church workers. Publicize to parents early, "
     "and prepare a simple way for children to participate or watch.",
     "Personally check in with a few families to ensure their children are engaged."),

    ("Haven Convention", "medium", 2,
     "Coordinate attendance/registration for relevant team members, and plan a "
     "follow-up application session afterward.",
     "Identify what you hope to gain and apply from this convention."),

    ("MBTC", "medium", 1,
     "Coordinate registration for any ministers/leaders attending, and plan how the "
     "training will be cascaded to your local team afterward.",
     "Identify what you personally want to gain from this training cycle."),

    ("First-Fruit", "medium", 1,
     "Communicate the concept and importance of first-fruit giving to your "
     "congregation ahead of time, and coordinate with your finance/giving team.",
     "Prepare your own first-fruit giving and a short teaching or testimony on its "
     "importance."),

    ("Awards", "low", 1,
     "If any of your members or team are eligible, prepare nominations ahead of the "
     "deadline. Publicize the event if relevant to your team.",
     "Consider whom on your team deserves recognition and whether to nominate them."),
]

DEFAULT_RULE = ("medium", 1,
    "Communicate this program to your cell leaders and congregation ahead of time, "
    "and assign a point person to coordinate logistics.",
    "Block time on your calendar and prepare spiritually and practically.")


def classify_event(name):
    """Returns (priority, prep_weeks, mobilization_notes, personal_prep_notes)."""
    name_lower = name.lower()
    for keyword, priority, prep_weeks, mobilization, personal in RULES:
        if keyword.lower() in name_lower:
            return priority, prep_weeks, mobilization, personal
    return DEFAULT_RULE
