"""
import_july12_data.py

One-time import of the "Sunday Service Attendance & Data Base
July 12th" roster you already have on paper/WhatsApp, transcribed
into the database.

Run with:
    python3 init_db.py
    python3 import_july12_data.py

Safe to re-run — it skips anyone already in the members table (matched
by name + group + cell), so you won't get duplicates. Attendance for
2026-07-12 is only inserted once per person too.

NOTE ON DATA QUALITY: the original notes had inconsistent formats for
dates (some are just day/month like "Dec 11th", some are full dates
like "20/05/2008" which look like full dates of birth rather than
just a birthday — these were kept as-is in the `birthday` column so
nothing is lost, but you'll want to clean these up over time using
the SQLite Viewer extension in VS Code). A few sub-totals in the
original notes (e.g. Emerald Cell 1's "TOTAL - 6") don't perfectly
match the number of checkmarks transcribed here — that looks like a
small manual counting slip in the original notes, not something this
script should silently correct.
"""

import sqlite3

DB_FILE = "members.db"
SERVICE_DATE = "2026-07-12"

# (name, phone, group, cell, birthday_raw, address, first_timer, attended)
ROSTER = [
    # --- LIGHTHOUSE, Cell 1 ---
    ("Christabel Airhuleyefe", "08158728524", "Lighthouse", 1, "Dec 11th", "19th street", 0, 1),
    ("Marvelous Omoh Robinson", "09135148344", "Lighthouse", 1, "may 22nd", "BDPA", 0, 1),
    ("Jeremiah Sanusi", "09016978143", "Lighthouse", 1, "Dec 23", "s&t", 0, 1),
    ("Endurance Opeyemi", "07049789971", "Lighthouse", 1, "june 26", "no 4, igbinovia off awunwa street", 1, 1),
    ("Rebecca Nwinyodee", "08057989121", "Lighthouse", 1, "sept 29", "UNIBEN hall 5", 0, 1),
    ("Onyedo Favour", "08167217560", "Lighthouse", 1, "Nov19", "Newton street Ekosodin", 0, 0),
    ("Jeremiah Precious", "07032683018", "Lighthouse", 1, "April 28", "osasogie street", 0, 1),
    ("Gift Obuwe", "09136395020", "Lighthouse", 1, "March 10th", "Edo street ekosodin", 0, 0),
    ("Shedrack Aisha", "07072123560", "Lighthouse", 1, "Feb 20", "okun junction", 0, 0),
    ("Emmanuel Samuel", "09161960071", "Lighthouse", 1, "july 13", "okun junction", 0, 0),
    ("Elisha Atafo", "08080880480", "Lighthouse", 1, "Jan 2nd", "school hostel Ekosodin", 0, 0),

    # --- LIGHTHOUSE, Cell 2 ---
    ("Charis Menekpo", "08114832108", "Lighthouse", 2, None, None, 0, 1),
    ("Owens", "08128932895", "Lighthouse", 2, None, None, 0, 0),
    ("Uche", "08146560488", "Lighthouse", 2, None, None, 0, 1),
    ("Fortune Izevbigie", "09029300113", "Lighthouse", 2, None, None, 0, 0),
    ("Ogbebor Peter Osayande", "09040330333", "Lighthouse", 2, "20/05/2008", "225 ugbowo Lagos road Benin city", 0, 0),

    # --- SUPERNATURALS, Cell 1 ---
    ("Peace Allasseh", None, "Supernaturals", 1, None, None, 0, 1),
    ("Michelle Evborein", "09150953886", "Supernaturals", 1, None, None, 0, 1),
    ("Constance Adams", None, "Supernaturals", 1, None, None, 0, 1),
    ("Naomi Osenum Oluchi", "09132066456", "Supernaturals", 1, "jan19th", "danjuma hostel uniben", 1, 1),
    ("Micheal", "09154930960", "Supernaturals", 1, "April 24", "Obaporlo street Uwasota 2", 1, 1),
    ("Kate Saliu", "09021605957", "Supernaturals", 1, None, None, 0, 1),
    ("Destiny Okosun", "08076698085", "Supernaturals", 1, "Feb 2", "ojo", 0, 1),
    ("Rosebeth", "08142467190", "Supernaturals", 1, None, None, 0, 1),
    ("Destiny (Bro)", None, "Supernaturals", 1, None, None, 0, 0),
    ("Simon", None, "Supernaturals", 1, None, None, 0, 0),
    ("Becky", "07061301143", "Supernaturals", 1, None, None, 0, 1),
    ("Perfect David", "08113384051", "Supernaturals", 1, "Feb 15", "Nifor", 1, 1),
    ("Kewe", None, "Supernaturals", 1, None, None, 0, 1),
    ("Mirabel Lucky", "09065750619", "Supernaturals", 1, "June 10th", "ahuwan", 1, 1),
    ("Leo", None, "Supernaturals", 1, None, None, 0, 0),
    ("William Joshua", None, "Supernaturals", 1, None, None, 0, 0),
    ("Harrison", None, "Supernaturals", 1, None, None, 0, 0),
    ("Barka Tizhe", None, "Supernaturals", 1, None, None, 0, 0),
    ("Obi Godstime", "091672806230", "Supernaturals", 1, "oct 1st", "no 6 awunwa off Adolor junction", 1, 1),
    ("Fabian Francis", "09138850945", "Supernaturals", 1, "Feb 20", "Off Lucky Street", 0, 0),
    ("Moses Callistus", "07065309688", "Supernaturals", 1, "may 6", "off lucky street", 0, 0),
    ("Jediel Anthony", "08068415171", "Supernaturals", 1, "may 5th", "at the end of lucky street", 0, 0),
    ("Osahon Ogbeide", "08110617876", "Supernaturals", 1, "August 6th", "USELU", 0, 1),
    ("Confidence Udeme", "09136414566", "Supernaturals", 1, "2/23/2006", None, 0, 0),
    ("Santi Philip Santi Victor", "09072138095", "Supernaturals", 1, "17/10/1998", None, 0, 0),
    ("Bright", "08113801487", "Supernaturals", 1, "Dec 31st", None, 0, 0),
    ("Isuekebhor Godsave", "08133009479", "Supernaturals", 1, "Jan 8th", "UWASOTA off ojo stress", 0, 0),

    # --- SUPERNATURALS, Cell 2 ---
    ("Peter Osemwegie", None, "Supernaturals", 2, None, None, 0, 0),
    ("Promise Orobosa", "09138036133", "Supernaturals", 2, "March 16th", "USELU", 0, 1),
    ("Prosper Michael", "07065326516", "Supernaturals", 2, "Oct 3rd", "Ikponmwosa Adolor", 0, 1),
    ("Favour Odalo", None, "Supernaturals", 2, None, None, 0, 0),

    # --- SUPERNATURALS, Cell 3 ---
    ("Collins Alake", "09074637318", "Supernaturals", 3, "march 25th", "amende osawende off 19 street", 0, 1),
    ("Precious Enaigbe", "09158726870", "Supernaturals", 3, "sept 22", "Uwelu", 0, 0),

    # --- SUPERNATURALS, Cell 4 ---
    ("Great Okoh", "09034872712", "Supernaturals", 4, "June 3rd", "Osasogie street", 0, 1),
    ("Famous Olenloa", "08087878979", "Supernaturals", 4, "2008 July 7", "Upper odia street off ediaken road", 0, 1),
    ("Micheal Ese", "08081776306", "Supernaturals", 4, "June 11th", "hall 4", 0, 1),
    ("Kings Obiuwevwi", None, "Supernaturals", 4, None, None, 0, 1),
    ("Noah", "09011349061", "Supernaturals", 4, None, None, 0, 1),
    ("Daniel Osagie", "08138426387", "Supernaturals", 4, "Jan 2nd 2009", "Hall 4", 0, 0),

    # --- SUPERNATURALS, Cell 5 ---
    ("Ovoke Daniels", "07040221407", "Supernaturals", 5, "April 6th", "Off Adolor college rd BDPA", 0, 1),
    ("Efemena Prosper", "08125805488", "Supernaturals", 5, "Feb 18th", "umuetiyan road off Uwelu", 0, 1),

    # --- EMERALD, Cell 1 ---
    ("John Atubeh", "07086519872", "Emerald", 1, "Jan 20th", "68,upper odia street off edaiken road", 0, 1),
    ("Emmanuel Imonije", "08115186743", "Emerald", 1, "march 30th", "Uselu market", 0, 0),
    ("Innocent Isitekhale", "08069345266", "Emerald", 1, "march 15th", "19th street bdpa", 0, 1),
    ("Magdalene", "09073772517", "Emerald", 1, "January 31st", "Akure road", 1, 1),
    ("Ekundayo Iruedeemi", "08151779582", "Emerald", 1, "Oct 8th", "No 1 agbontean Street off adolo", 0, 1),
    ("Clinton Erhabor", "07081069647", "Emerald", 1, "Dec 21", "2 Ewaen Street off PEC road oluku Benin city", 0, 0),
    ("Blessing Osariemen", "09034354247", "Emerald", 1, "14 of April", "USELU", 1, 1),
    ("Osarenoma Favour", "0707867108", "Emerald", 1, "march 28", "13 onisesa street off ojo Adolor college road", 0, 0),
    ("Umoru Victory Ekpemi", "08050455219", "Emerald", 1, "April 14", "USELU opp mount Gilead hospital", 0, 0),
    ("Glory Obazee", "09044831600", "Emerald", 1, "March 5th", "no 15 guobadia street off lucky street", 0, 0),
    ("Gift Obazee", "08076752836", "Emerald", 1, "Feb 5th", "no 15 guobadia street", 0, 0),
    ("John Omorodion", "09065244593", "Emerald", 1, "July 8th", "otaphobogie street off lucky street", 0, 0),
    ("Stephen", "09038765935", "Emerald", 1, None, None, 0, 0),
    ("Max", "09077273443", "Emerald", 1, None, None, 0, 0),
    ("Adaeze", "08054895060", "Emerald", 1, None, None, 0, 0),
    ("Efe Rave", "07064302603", "Emerald", 1, "June 28th", "off adolo college road", 0, 0),
    ("Joy Ukhuedoba", "09050236589", "Emerald", 1, "Nov 7th", "16 Ohonree street", 0, 0),
    ("Ahmed Rasheed", "07026183362", "Emerald", 1, "March 25", "Agen road", 0, 0),
    ("Sunday Dennis", "07048985392", "Emerald", 1, "Dec 21st", "uwasota", 0, 0),
    ("Egualkhide Prudence", "09160825442", "Emerald", 1, "March 25th", "Ubth estate", 0, 0),
    ("Praise Asemota", "07019336235", "Emerald", 1, "Oct 18th", "ekosodin", 0, 0),
    ("Hossana Eddy Sambo", "07052448612", "Emerald", 1, "August 14th", "Airport road", 0, 0),

    # --- EMERALD, Cell 2 ---
    ("Osnal Odili", None, "Emerald", 2, None, None, 0, 1),
    ("Charles Eguaje", None, "Emerald", 2, None, None, 0, 0),
    ("Ada Chukwuduro Izuka", "07013244792", "Emerald", 2, "sep 13", None, 0, 1),
    ("Oyewole Caleb Bankz", None, "Emerald", 2, None, None, 0, 1),
    ("Peter Uwagbae", None, "Emerald", 2, None, None, 0, 1),
    ("Abel Favour", "08117025140", "Emerald", 2, "July 16th", None, 0, 0),
    ("Bobby Agare", "09021746385", "Emerald", 2, "april 27", "Adolo", 0, 0),
    ("Prince Samuel", "09068689572", "Emerald", 2, "sep 27", "Ekosodin", 0, 1),
    ("Raphael Timothy", "08084237862", "Emerald", 2, "July 15th", "otakhogbigie street", 0, 0),
    ("David", "07077678529", "Emerald", 2, None, "New Benin", 0, 1),
    ("Yakubu Joshua", "08169565101", "Emerald", 2, "July 17th", "Ekosodin", 1, 1),

    # --- MAKARIOUS, Cell 1 ---
    ("Georgelyn Adewole", None, "Makarious", 1, None, None, 0, 1),
    ("Victory Evbayiro", None, "Makarious", 1, None, None, 0, 1),
    ("Idonije David", None, "Makarious", 1, None, None, 0, 1),
    ("Clement Augustina", None, "Makarious", 1, None, None, 0, 1),
    ("Stanley", None, "Makarious", 1, None, None, 0, 0),
    ("Gift Otakhogbigie", "09153309903", "Makarious", 1, "July 12", "No10B Adolor road", 0, 1),
    ("Osazemen Otakhogbigie", "08159362570", "Makarious", 1, "march 17", None, 0, 1),
    ("Oluwafemi Dayo", "09051799136", "Makarious", 1, "Oct 4th", "no 6 enotie off 19 street", 0, 0),
    ("Queen", None, "Makarious", 1, None, "3 amadi street lucky street", 1, 1),

    # --- MAKARIOUS, Cell 2 ---
    ("Success Evbayiro", None, "Makarious", 2, None, None, 0, 1),

    # --- TITANS, Cell 1 ---
    ("David Ferdinand", None, "Titans", 1, None, None, 0, 1),
    ("Gabriel Isio", None, "Titans", 1, None, None, 0, 1),
    ("Ekpoma Annabel", None, "Titans", 1, None, None, 0, 1),
    ("Destiny Okojie", "08115001090", "Titans", 1, "June 26th", "Ekosodin", 1, 1),
    ("Odogie Victor", "09063220031", "Titans", 1, "September 2nd", "boundary road Ekosodin", 0, 0),
    ("Emmanuel Zazzau", None, "Titans", 1, None, None, 0, 0),
    ("Gold Oduche", "090685901311", "Titans", 1, None, None, 0, 0),
    ("Ehiosu", None, "Titans", 1, None, None, 0, 1),
    ("Favour (Brother)", "09137969702", "Titans", 1, "August 13th", None, 0, 0),
    ("Chika", "09022789564", "Titans", 1, "September 26", None, 0, 1),
    ("Prosper", "09132883894", "Titans", 1, "oct 22", None, 0, 0),
    ("Jeffrey", None, "Titans", 1, None, None, 0, 0),
    ("Favour Christopher", None, "Titans", 1, None, None, 0, 0),
    ("John Destiny", None, "Titans", 1, None, None, 0, 1),

    # --- HOLY REGIMENT, Cell 1 ---
    ("Juliet Eric", None, "Holy Regiment", 1, None, None, 0, 1),
    ("Felix Sonia", "08075347754", "Holy Regiment", 1, "February 22", "ogida barrack", 0, 1),
    ("Blessed", "07058558092", "Holy Regiment", 1, "September 11", "Uwelu", 1, 1),
    ("Favour Alagbala", None, "Holy Regiment", 1, None, None, 0, 1),

    # --- MOTIVATORS, Cell 1 ---
    ("Shedrach Osaigie", None, "Motivators", 1, None, None, 0, 1),
    ("Rume Owen", None, "Motivators", 1, None, None, 0, 0),
    ("Benedicta", None, "Motivators", 1, None, None, 0, 0),
    ("Clinton", None, "Motivators", 1, None, None, 0, 1),
    ("Gift", "09063286774", "Motivators", 1, None, None, 0, 1),
    ("Dante", "09038157242", "Motivators", 1, None, None, 1, 1),
    ("Victoria Odalonu", "08113363617", "Motivators", 1, "sept 29", "nifor", 0, 1),
    ("Chioma Onyenolua", None, "Motivators", 1, "march 28th", "nifor", 0, 1),
    ("Deborah", None, "Motivators", 1, None, None, 0, 0),

    # --- MOTIVATORS, Cell 2 ---
    ("Jacob Destiny", None, "Motivators", 2, None, None, 0, 1),
]


def member_exists(cursor, name, group_name, cell_number):
    cursor.execute(
        "SELECT id FROM members WHERE name = ? AND group_name = ? AND cell_number = ?",
        (name, group_name, cell_number),
    )
    return cursor.fetchone()


def main():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    inserted, skipped, attendance_added = 0, 0, 0

    for name, phone, group, cell, birthday, address, first_timer, attended in ROSTER:
        existing = member_exists(cursor, name, group, cell)
        if existing:
            member_id = existing[0]
            skipped += 1
        else:
            cursor.execute(
                """INSERT INTO members
                   (name, phone, group_name, cell_number, address, birthday, first_timer)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (name, phone, group, cell, address, birthday, first_timer),
            )
            member_id = cursor.lastrowid
            inserted += 1

        # Record attendance for this service, avoiding duplicates on re-run
        cursor.execute(
            "SELECT id FROM attendance WHERE member_id = ? AND service_date = ?",
            (member_id, SERVICE_DATE),
        )
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO attendance (member_id, service_date, present) VALUES (?, ?, ?)",
                (member_id, SERVICE_DATE, attended),
            )
            attendance_added += 1

    conn.commit()
    conn.close()

    print(f"Members inserted: {inserted}")
    print(f"Members already present (skipped as duplicates): {skipped}")
    print(f"Attendance records added for {SERVICE_DATE}: {attendance_added}")
    print()
    print("Note: 'baby orion' mentioned in the original count wasn't added as")
    print("a member row since there was no name/contact info for them beyond")
    print("'baby' — add them with add_member.py once you have more detail.")


if __name__ == "__main__":
    main()
