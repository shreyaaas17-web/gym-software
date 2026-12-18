import os, sys, json, uuid, random, secrets
from datetime import datetime, timedelta, timezone
import psycopg
from dotenv import load_dotenv
from app.core.security import hash_password

load_dotenv()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
random.seed(11)
DOMAIN = "@seed.example.com"

if os.getenv("ENVIRONMENT", "dev").strip().lower() == "prod":
    sys.exit("Refusing to seed demo data in production.")

PASSWORD = os.getenv("SEED_USER_PASSWORD")
if not PASSWORD:
    sys.exit("Set SEED_USER_PASSWORD before creating demo accounts.")

def log(msg):
    print(msg, flush=True)


hash_pw = hash_password
conn = psycopg.connect(os.environ["DATABASE_URL"])
cur = conn.cursor()
uid = lambda: str(uuid.uuid4())
now = datetime.now(timezone.utc)


def bulk(sql, rows):
    if not rows:
        return
    prefix, suffix = sql.rsplit("%s", 1)
    width = len(rows[0])
    if any(len(row) != width for row in rows):
        raise ValueError("Bulk insert rows must have the same number of columns.")
    row_template = "(" + ", ".join(["%s"] * width) + ")"
    for offset in range(0, len(rows), 500):
        batch = rows[offset:offset + 500]
        placeholders = ", ".join([row_template] * len(batch))
        values = tuple(value for row in batch for value in row)
        cur.execute(prefix + placeholders + suffix, values)


def reset():
    cur.execute("select user_id from users where email like %s", ("%" + DOMAIN,))
    users = [r[0] for r in cur.fetchall()]
    if users:
        cur.execute("delete from sessions where user_id = any(%s)", (users,))
        cur.execute("select gym_id from gyms where owner_id = any(%s)", (users,))
        gyms = [r[0] for r in cur.fetchall()]
        cur.execute("delete from ratings where user_id = any(%s) or target_id = any(%s)", (users, gyms))
        cur.execute("delete from checkins where user_id = any(%s) or gym_id = any(%s)", (users, gyms))
        cur.execute("delete from user_favorite_gyms where user_id = any(%s) or gym_id = any(%s)", (users, gyms))
        cur.execute("delete from subscriptions where user_id = any(%s)", (users,))
        cur.execute("delete from gym_photos where gym_id = any(%s)", (gyms,))
        cur.execute("delete from files where owner_id = any(%s)", (gyms,))
        cur.execute("delete from verification_applications where applicant_id = any(%s)", (users,))
        cur.execute("delete from gyms where owner_id = any(%s)", (users,))
        cur.execute("delete from users where user_id = any(%s)", (users,))
    cur.execute("delete from subscription_tiers where tier_id like 'seed\\_%'")
    cur.execute("delete from exercises where exercise_id like 'seed\\_%'")
    log("Old seed data removed.")


try:
    if "--reset" in sys.argv:
        reset()
    cur.execute("select count(*) from users where email like %s", ("%" + DOMAIN,))
    if cur.fetchone()[0]:
        sys.exit("Seed data already exists. Run: python seed.py --reset")

    pw = hash_pw(PASSWORD)
    used_phones = set()

    def phone():
        while True:
            p = random.choice("6789") + "".join(random.choices("0123456789", k=9))
            if p not in used_phones:
                used_phones.add(p)
                return p

    users_rows = []

    def add_user(name, email, role, tier_id=None):
        u = uid()
        t = now - timedelta(days=random.randint(30, 150))
        users_rows.append((u, name, email, phone(), pw, role, "active", True, True, tier_id, t, t))
        return u

    gyms = [
        ("Iron Temple Fitness", "Rajarampuri", 16.7001, 74.2370, "premium", 120, "Premium strength and cardio floor with certified trainers.", "Rajesh Patil"),
        ("Shahupuri Power House", "Shahupuri", 16.6993, 74.2420, "standard", 80, "Friendly neighbourhood gym focused on strength training.", "Sunita Jadhav"),
        ("Tarabai Park Fitness Club", "Tarabai Park", 16.7037, 74.2276, "standard", 100, "Cardio, group classes and a dedicated yoga studio.", "Amit Kulkarni"),
        ("Rankala Active Zone", "Rankala Lake Road", 16.6990, 74.2200, "basic", 60, "Compact gym near Rankala Lake with all the basics.", "Vijay Mane"),
        ("Kasba Bawda Flex Gym", "Kasba Bawda", 16.7120, 74.2000, "basic", 50, "Affordable gym for students and beginners.", "Kavita Shinde"),
        ("Laxmipuri Fitness Hub", "Laxmipuri", 16.6952, 74.2290, "standard", 90, "Central gym with modern machines and personal training.", "Sandeep Pawar"),
        ("Mahadwar Muscle Factory", "Mahadwar Road", 16.6935, 74.2250, "basic", 55, "Old-school bodybuilding gym with free weights.", "Manisha Desai"),
        ("Sambhajinagar Strength Club", "Sambhajinagar", 16.7130, 74.2530, "standard", 85, "Strength and conditioning with CrossFit-style zone.", "Nitin Bhosale"),
        ("Nagala Park Fit Studio", "Nagala Park", 16.7060, 74.2390, "premium", 110, "Air-conditioned studio with cardio theatre and spa.", "Anil Salunkhe"),
        ("Ruikar Colony Wellness Gym", "Ruikar Colony", 16.7155, 74.2310, "standard", 70, "Wellness-focused gym with yoga and Zumba batches.", "Meena Chavan"),
        ("Kadamwadi Fitness Arena", "Kadamwadi", 16.7010, 74.2480, "basic", 60, "Value-for-money gym for all fitness levels.", "Prakash Kamble"),
        ("Shivaji Peth Body Works", "Shivaji Peth", 16.6970, 74.2330, "basic", 50, "Compact gym with experienced local trainers.", "Rekha Gaikwad"),
        ("Station Road Gold Gym", "Station Road", 16.6915, 74.2455, "premium", 130, "Large floor with 24 cardio machines and steam room.", "Suresh Nikam"),
        ("Bapat Camp Fitness Point", "Bapat Camp", 16.6890, 74.2510, "standard", 75, "Modern gym with functional training area.", "Anita Mohite"),
        ("Uchgaon Power Gym", "Uchgaon", 16.6840, 74.2640, "basic", 45, "Community gym popular with local athletes.", "Ganesh Thorat"),
        ("Phulewadi Flex Zone", "Phulewadi", 16.7180, 74.2470, "basic", 55, "Beginner-friendly gym with guided workouts.", "Sarika Yadav"),
        ("Kawala Naka Fitness Club", "Kawala Naka", 16.7270, 74.2380, "standard", 80, "Highway-side gym with ample parking.", "Ramesh Sawant"),
        ("Shiye Fit Life", "Shiye", 16.7330, 74.2150, "basic", 40, "Neighbourhood gym with morning and evening batches.", "Jyoti Kadam"),
        ("Gokul Shirgaon Iron House", "Gokul Shirgaon", 16.6670, 74.2610, "standard", 90, "Industrial-area gym open for early shifts.", "Dattatray Jagtap"),
        ("Pachgaon Health Club", "Pachgaon", 16.6720, 74.1990, "basic", 50, "Peaceful gym near the Pachgaon hills.", "Vaishali Patil"),
        ("Mangalwar Peth Fitness Lab", "Mangalwar Peth", 16.6980, 74.2270, "standard", 65, "Technique-focused training with small batches.", "Mahesh Khot"),
        ("Dasara Chowk Muscle Hub", "Dasara Chowk", 16.7040, 74.2440, "basic", 60, "Powerlifting rack and platform for serious lifters.", "Swati Pawar"),
        ("Sane Guruji Active Gym", "Sane Guruji Vasahat", 16.7100, 74.2390, "standard", 70, "Family gym with separate women's timings.", "Balasaheb Shinde"),
        ("New Shahupuri Cardio Club", "New Shahupuri", 16.6960, 74.2470, "premium", 100, "Cardio-heavy gym with group HIIT classes.", "Pallavi Mane"),
        ("Kalamba Road Fitness Pro", "Kalamba Road", 16.6820, 74.2290, "basic", 45, "Budget gym with a dedicated stretching area.", "Santosh Jadhav"),
    ]

    tiers = [("seed_user_monthly", "Monthly Pass", "user", 999, None, 30, ["Full gym access", "Locker"]),
             ("seed_user_quarterly", "Quarterly Pass", "user", 850, None, 90, ["Full gym access", "Locker", "1 free trainer session"]),
             ("seed_user_yearly", "Yearly Pass", "user", 700, 8400, 365, ["Full gym access", "Locker", "Monthly body analysis", "2 free trainer sessions"]),
             ("seed_gym_basic", "Basic", "gym", 1999, 19990, 30, ["Up to 100 members", "Basic analytics"]),
             ("seed_gym_standard", "Standard", "gym", 3999, 39990, 30, ["Up to 500 members", "Analytics", "Announcements"]),
             ("seed_gym_premium", "Premium", "gym", 6999, 69990, 30, ["Unlimited members", "Advanced analytics", "Priority support"])]
    bulk("""insert into subscription_tiers (tier_id, tier_name, tier_type, price_monthly, price_yearly, features,
            is_active, display_order, created_at, updated_at, duration_days) values %s""",
         [(tid, n, typ, pm, py, json.dumps(f), True, i, now, now, d) for i, (tid, n, typ, pm, py, d, f) in enumerate(tiers)])

    exercises = [("Treadmill Run", "Steady-pace running for cardio fitness.", "cardio", "minutes"),
                 ("Cycling", "Stationary bike intervals.", "cardio", "minutes"),
                 ("Jump Rope", "Skipping for endurance and coordination.", "cardio", "minutes"),
                 ("Rowing Machine", "Full-body cardio on the rower.", "cardio", "meters"),
                 ("Push-ups", "Bodyweight chest and triceps exercise.", "strength", "reps"),
                 ("Squats", "Compound lower-body strength exercise.", "strength", "reps"),
                 ("Deadlift", "Barbell lift for back and legs.", "strength", "reps"),
                 ("Bench Press", "Barbell press for chest strength.", "strength", "reps"),
                 ("Pull-ups", "Bodyweight back and biceps exercise.", "strength", "reps"),
                 ("Shoulder Press", "Dumbbell overhead press.", "strength", "reps"),
                 ("Plank", "Isometric core hold.", "core", "seconds"),
                 ("Crunches", "Basic abdominal exercise.", "core", "reps"),
                 ("Russian Twists", "Rotational core work.", "core", "reps"),
                 ("Hip Mobility Flow", "Dynamic hip opener sequence.", "mobility", "minutes"),
                 ("Hamstring Stretch", "Seated hamstring stretch.", "flexibility", "seconds"),
                 ("Cat-Cow Stretch", "Spinal mobility drill.", "mobility", "reps")]
    bulk("""insert into exercises (exercise_id, name, description, category, measurement_type, is_active, created_at)
            values %s""", [(f"seed_ex_{i+1:02d}", n, d, c, m, True, now) for i, (n, d, c, m) in enumerate(exercises)])
    log("Tiers and exercises added.")

    admin_id = add_user("Platform Admin", "admin" + DOMAIN, "admin")
    owners = [add_user(g[7], f"owner{i+1}{DOMAIN}", "gym_owner") for i, g in enumerate(gyms)]
    gym_ids = [uid() for _ in gyms]

    equipment = ["Treadmill", "Dumbbells", "Barbells", "Cable Machine", "Leg Press", "Rowing Machine", "Bench Press",
                 "Smith Machine", "Elliptical", "Kettlebells"]
    facilities = ["Locker Room", "Shower", "Drinking Water", "Parking", "Trainer on Floor", "Air Conditioning", "Steam Room"]
    hours = {d: "05:30-22:00" for d in ["mon", "tue", "wed", "thu", "fri", "sat"]}
    hours["sun"] = "07:00-12:00"

    first = ["Rohan", "Priya", "Aditya", "Sneha", "Omkar", "Pooja", "Vikram", "Neha", "Saurabh", "Ankita",
             "Tejas", "Riya", "Kunal", "Shruti", "Pranav", "Mayuri", "Harshad", "Komal", "Swapnil", "Dipali",
             "Akash", "Rutuja", "Yash", "Madhuri", "Ajinkya", "Snehal", "Sagar", "Trupti", "Nikhil", "Apurva"]
    last = ["Deshmukh", "Shinde", "More", "Pawar", "Salunkhe", "Mane", "Chavan", "Kamble", "Gaikwad",
            "Bhosale", "Nikam", "Mohite", "Thorat", "Patil", "Yadav", "Jadhav", "Kulkarni", "Sawant",
            "Kadam", "Jagtap", "Khot", "Mulik", "Powar", "Sutar", "Kore"]
    names = [f"{a} {b}" for a in first for b in last]
    random.shuffle(names)

    user_tiers = [("seed_user_monthly", "Monthly Pass", 30), ("seed_user_quarterly", "Quarterly Pass", 90),
                  ("seed_user_yearly", "Yearly Pass", 365)]
    comments = ["Clean gym and helpful trainers.", "Great equipment, can get crowded in the evening.",
                "Good value for money.", "Love the atmosphere here.", "Trainers are very supportive.",
                "Open early, perfect for my schedule.", "Well maintained machines.", "Good for beginners.",
                "Excellent free weights section.", "Friendly staff and a motivating crowd."]

    gym_rows, ver_rows, file_rows, photo_rows = [], [], [], []
    sub_rows, fav_rows, checkin_rows, rating_rows = [], [], [], []

    for i, (name, loc, lat, lng, tier, cap, desc, _o) in enumerate(gyms):
        g = gym_ids[i]
        gym_rows.append((g, owners[i], name, desc, f"{loc}, Kolhapur, Maharashtra", lat, lng, f"contact{i+1}{DOMAIN}",
                         phone(), json.dumps(random.sample(equipment, 6)), json.dumps(random.sample(facilities, 4)),
                         "active", tier, 0, 0, json.dumps(hours), cap,
                         now - timedelta(days=random.randint(60, 200)), now, False))
        ver_rows.append((uid(), "gym_owner", owners[i], "approved", now, now, admin_id, now, now))
        for p in range(3):
            f = uid()
            fn = f"gym{i+1}_photo{p+1}.jpg"
            file_rows.append((f, "gym", g, "image", "gym_photo", fn, "jpg", "image/jpeg", 120000, "local",
                              f"seed/{fn}", f"https://picsum.photos/seed/gym{i+1}{p+1}/800/600", "gyms", g,
                              False, True, now))
            photo_rows.append((uid(), g, f, p == 0, p, now))

    member_no = 0
    for i, g in enumerate(gym_ids):
        lat, lng = gyms[i][2], gyms[i][3]
        for _ in range(random.randint(10, 15)):
            member_no += 1
            tid, plan, days = random.choice(user_tiers)
            status = "active" if random.random() < 0.92 else random.choice(["past_due", "cancelled"])
            m = add_user(names[member_no - 1], f"member{member_no}{DOMAIN}", "gym_user",
                         tid if status == "active" else None)
            start = now - timedelta(days=random.randint(1, 25))
            sub_rows.append((uid(), m, tid, plan, status, "paystack", start, start + timedelta(days=days),
                             False, start, now))
            fav_rows.append((uid(), m, g, now))
            for _ in range(random.randint(6, 14)):
                t = now - timedelta(days=random.randint(0, 30), hours=random.randint(0, 12))
                checkin_rows.append((uid(), m, g, secrets.token_hex(12), t, "confirmed", t,
                                     round(random.uniform(0.85, 0.99), 3),
                                     lat + random.uniform(-0.0004, 0.0004), lng + random.uniform(-0.0004, 0.0004), t, t))
            t = now - timedelta(days=random.randint(1, 20))
            rating_rows.append((uid(), m, "gym", g, random.choice([3, 4, 4, 5, 5]), random.choice(comments), t, 1, t, t))

    log(f"Prepared {len(users_rows)} users, {len(checkin_rows)} check-ins. Inserting...")
    bulk("""insert into users (user_id, full_name, email, phone_number, password_hash, role, status, email_verified,
            phone_verified, current_subscription_tier_id, created_at, updated_at) values %s""", users_rows)
    log("Users inserted.")
    bulk("""insert into gyms (gym_id, owner_id, name, description, address, latitude, longitude, contact_email,
            contact_phone, equipment, facilities, status, subscription_tier, average_rating, total_ratings,
            opening_hours, capacity, created_at, updated_at, payouts_enabled) values %s""", gym_rows)
    bulk("""insert into verification_applications (application_id, applicant_type, applicant_id, status, submitted_at,
            reviewed_at, reviewed_by, created_at, updated_at) values %s""", ver_rows)
    bulk("""insert into files (file_id, owner_type, owner_id, file_type, purpose, original_filename, extension, mime_type,
            file_size, storage_provider, storage_key, storage_url, associated_table, associated_record_id,
            is_temporary, is_public, created_at) values %s""", file_rows)
    bulk("""insert into gym_photos (gym_photo_id, gym_id, file_id, is_primary, display_order, created_at) values %s""", photo_rows)
    log("Gyms, owners and photos inserted.")
    bulk("""insert into subscriptions (subscription_id, user_id, tier_id, plan_name, status, provider,
            current_period_start, current_period_end, cancel_at_period_end, created_at, updated_at) values %s""", sub_rows)
    bulk("""insert into user_favorite_gyms (favorite_id, user_id, gym_id, created_at) values %s""", fav_rows)
    bulk("""insert into checkins (checkin_id, user_id, gym_id, qr_nonce, qr_issued_at, status, confirmed_at, face_score,
            client_lat, client_lng, created_at, updated_at) values %s""", checkin_rows)
    bulk("""insert into ratings (rating_id, user_id, target_type, target_id, rating, comment, visit_date, would_recommend,
            created_at, updated_at) values %s""", rating_rows)
    cur.execute("UPDATE users SET is_demo = TRUE WHERE email LIKE %s", ("%" + DOMAIN,))
    cur.execute("UPDATE gyms SET is_demo = TRUE WHERE contact_email LIKE %s", ("%" + DOMAIN,))
    cur.execute("UPDATE subscription_tiers SET is_demo = TRUE WHERE left(tier_id, 5) = 'seed_'")
    cur.execute("UPDATE exercises SET is_demo = TRUE WHERE left(exercise_id, 8) = 'seed_ex_'")
    cur.execute(
        "UPDATE subscriptions SET is_demo = TRUE "
        "WHERE user_id IN (SELECT user_id FROM users WHERE is_demo = TRUE)"
    )
    cur.execute(
        "UPDATE checkins SET is_demo = TRUE "
        "WHERE user_id IN (SELECT user_id FROM users WHERE is_demo = TRUE) "
        "OR gym_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"
    )
    cur.execute(
        "UPDATE ratings SET is_demo = TRUE "
        "WHERE user_id IN (SELECT user_id FROM users WHERE is_demo = TRUE) "
        "OR target_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"
    )
    cur.execute(
        "UPDATE user_favorite_gyms SET is_demo = TRUE "
        "WHERE user_id IN (SELECT user_id FROM users WHERE is_demo = TRUE) "
        "OR gym_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"
    )
    cur.execute(
        "UPDATE files SET is_demo = TRUE "
        "WHERE owner_id IN (SELECT user_id FROM users WHERE is_demo = TRUE) "
        "OR owner_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"
    )
    cur.execute(
        "UPDATE gym_photos SET is_demo = TRUE "
        "WHERE gym_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"
    )
    cur.execute(
        "UPDATE verification_applications SET is_demo = TRUE "
        "WHERE applicant_id IN (SELECT user_id FROM users WHERE is_demo = TRUE)"
    )
    cur.execute("""update gyms g set average_rating = r.avg, total_ratings = r.cnt
                   from (select target_id, round(avg(rating)::numeric, 2) avg, count(*) cnt
                         from ratings where target_type='gym' group by target_id) r
                   where g.gym_id = r.target_id""")
    conn.commit()
    n_members = len(sub_rows)
    log(f"Seeded: 1 admin, {len(owners)} approved owners, {n_members} members ({n_members/len(gyms):.1f} per gym), "
        f"{len(gyms)} gyms, {len(checkin_rows)} check-ins, {len(rating_rows)} ratings.")
    log(f"Demo login emails use the {DOMAIN} domain; password is provided via SEED_USER_PASSWORD.")
except SystemExit:
    raise
except Exception as e:
    conn.rollback()
    log(f"FAILED; the transaction was rolled back ({type(e).__name__}).")
    sys.exit(1)
finally:
    conn.close()
