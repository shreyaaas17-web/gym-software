r"""Idempotently gives every active Kolhapur demo gym distinct equipment,
facilities, descriptions, 3 custom membership plans, and unique
Christmas 2026 + New Year 2027 campaigns & offer codes.

Usage (from Gym-Software-main):
    .\venv\Scripts\python.exe scripts/seed_unique_gyms_and_offers.py
"""
from datetime import datetime, timezone
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import SessionLocal
from app.models.gyms import Gym
from app.models.memberships import GymPlan
from app.models.offers import GymCampaign, GymOffer

XMAS_START = datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc)
XMAS_END = datetime(2027, 1, 5, 23, 59, 59, tzinfo=timezone.utc)
NY_START = datetime(2026, 12, 20, 0, 0, tzinfo=timezone.utc)
NY_END = datetime(2027, 1, 31, 23, 59, 59, tzinfo=timezone.utc)

# 25 completely distinct gym identities, features, custom plans, and holiday offers.
GYM_PROFILES = {
    "Iron Temple Fitness": {
        "description": "Kolhapur's flagship crimson-lit strength & hypertrophy sanctuary with competition racks, posing suite, and pro coaching.",
        "equipment": ["Competition Power Racks", "Calibrated Plates", "Hammer Strength Chest Press", "Hack Squat Machine", "Pendulum Squat", "Cable Crossover Tower", "Dumbbell Wall (5-60 kg)", "InBody 570 Scanner"],
        "facilities": ["Crimson LED Strength Floor", "Posing & Mirror Room", "Steam & Ice Bath Suite", "Protein Shake Bar", "Smart QR Locker Room", "Valet Parking"],
        "plans": [
            ("Temple Starter", 1499, 30, ["Unlimited floor access", "Smart QR locker", "1 onboarding form check"]),
            ("Hypertrophy Block", 1350, 90, ["All-access strength floor", "InBody scan monthly", "2 PT coaching sessions", "Steam suite access"]),
            ("Elite Iron Annual", 1190, 365, ["24/7 VIP access", "Ice bath & steam recovery", "Quarterly blood-marker review guide", "4 PT sessions", "Free IMPULSO shaker kit"]),
        ],
        "offers": [
            ("Christmas Iron Drop", "Celebrate lifting season with 25% off your Iron Temple membership.", "XMASIRON25", "percentage", 2500, XMAS_START, XMAS_END),
            ("New Year 2027 Apex", "Lock in flat ₹700 off your 2027 transformation pass.", "NY27TEMPLE", "fixed", 70000, NY_START, NY_END),
        ],
    },
    "Shahupuri Power House": {
        "description": "High-voltage neighborhood strength house packed with heavy free weights, incline benches, and coached evening lifting crews.",
        "equipment": ["Heavy Dumbbell Rack (2-50 kg)", "Dual Incline Benches", "T-Bar Row Platform", "Leg Press 45°", "Lat Pulldown Dual Stack", "Preacher Curl Station", "Kettlebell Tower"],
        "facilities": ["Chalk-Friendly Lifting Zone", "Evening Strength Crews", "Filtered RO Hydration", "Locker Room & Showers", "Two-Wheeler Parking"],
        "plans": [
            ("Power Month", 1050, 30, ["Full weight floor access", "Evening crew sessions", "Locker access"]),
            ("House Quarter", 950, 90, ["Weight floor + cardio", "Bi-weekly check-in", "1 strength clinic pass"]),
            ("Iron Year Pass", 820, 365, ["Unlimited access", "4 personal training sessions", "Priority peak-hour rack booking", "Diet template"]),
        ],
        "offers": [
            ("Santa Strength Sale", "Wrap up the year stronger — 20% off any Shahupuri plan.", "XMASSHAHU20", "percentage", 2000, XMAS_START, XMAS_END),
            ("New Year Power Reset", "Start 2027 heavy with flat ₹450 off your first plan.", "NY27POWER", "fixed", 45000, NY_START, NY_END),
        ],
    },
    "Tarabai Park Fitness Club": {
        "description": "Upscale boutique wellness & group-class club blending sunlit cardio decks, reformer flows, and mindful recovery.",
        "equipment": ["Technogym Skillrun Treadmills", "Reformer Pilates Beds", "Concept2 RowErg", "Spin Studio Bikes", "Functional Cable Pods", "TRX Suspension Anchors", "Vibration Plates"],
        "facilities": ["Glass-Walled Group Studio", "Heated Yoga Sanctuary", "Aromatherapy Steam", "Cold-Pressed Juice Bar", "Boutique Changing Lounge", "Covered Parking"],
        "plans": [
            ("Club Flex Month", 1250, 30, ["Gym + 6 group classes", "Boutique lounge access", "Locker & towel service"]),
            ("Studio Rhythm 90", 1120, 90, ["Unlimited yoga & spin classes", "Towel service included", "1 nutrition consult"]),
            ("Tarabai Signature Year", 990, 365, ["All classes + gym floor", "Steam & aromatherapy", "Monthly body comp", "2 guest passes/month"]),
        ],
        "offers": [
            ("Jingle Flow Offer", "22% off boutique memberships & group studio packs.", "JINGLETB22", "percentage", 2200, XMAS_START, XMAS_END),
            ("New Year Glow 2027", "Flat ₹550 off your fresh 2027 club membership.", "NY27GLOW", "fixed", 55000, NY_START, NY_END),
        ],
    },
    "Rankala Active Zone": {
        "description": "Scenic sunrise studio steps from Rankala Lake — made for runners, outdoor movers, and functional strength enthusiasts.",
        "equipment": ["Curved Air Treadmill", "Adjustable Dumbbells", "Battle Ropes", "Plyo Soft Boxes", "Resistance Band Wall", "Pull-Up Rig", "Medicine Balls"],
        "facilities": ["Sunrise Lakeview Stretch Deck", "Weekend Run Club Hub", "Outdoor Warmup Turf", "Drinking Water Refill", "Helmet & Bag Lockers"],
        "plans": [
            ("Lakeview Month", 750, 30, ["Gym floor + stretch deck", "Sunday Rankala run club", "Bag locker"]),
            ("Active 90 Days", 680, 90, ["Full access + run club", "Core & mobility workshop", "Starter running plan"]),
            ("Sunrise Annual", 590, 365, ["All-year access", "2 fitness assessments", "Free run club jersey", "Priority morning slot"]),
        ],
        "offers": [
            ("Lakeside Xmas Special", "Flat ₹250 off any Rankala Active Zone pass.", "XMASLAKE250", "fixed", 25000, XMAS_START, XMAS_END),
            ("2027 Sunrise Stride", "18% off when you start your 2027 running & strength journey.", "NY27RANKALA", "percentage", 1800, NY_START, NY_END),
        ],
    },
    "Kasba Bawda Flex Gym": {
        "description": "Gen-Z friendly student gym with neon vibes, smart guided machines, creator-friendly lighting, and unbeatable budgets.",
        "equipment": ["Smart Selectorized Machines", "Dual Cable Stack", "Smith Machine", "Compact Squat Rack", "Spin Bikes", "Adjustable Benches", "Ab Crunch Station"],
        "facilities": ["Neon Photo/Reel Wall", "Student Discount Desk", "High-Speed Wi-Fi", "Bluetooth Sound System", "Secure Bike Stand"],
        "plans": [
            ("Student Flex Month", 620, 30, ["Unlimited gym floor", "Reel-friendly lighting zone", "Free app workout guide"]),
            ("Campus Term (90d)", 560, 90, ["Semester-friendly pass", "1 trainer orientation", "Buddy guest day"]),
            ("Flex Crew Annual", 490, 365, ["Lowest student rate", "Quarterly progress photo check", "Free locker all year"]),
        ],
        "offers": [
            ("Xmas Student Drop", "30% off your first Flex pass this Christmas!", "XMASFLEX30", "percentage", 3000, XMAS_START, XMAS_END),
            ("New Year Glow-Up", "Flat ₹200 off — built for student resolutions.", "NY27FLEX200", "fixed", 20000, NY_START, NY_END),
        ],
    },
    "Laxmipuri Fitness Hub": {
        "description": "Sleek central city hub with futuristic LED lighting, pin-loaded precision machines, and express lunchtime PT batches.",
        "equipment": ["Digital Resistance Machines", "Dual Pulley Functional Trainer", "Leg Extension / Curl Combo", "Treadmill Bank", "Elliptical Trainers", "Trap Bar", "Hyperextension Bench"],
        "facilities": ["Express 45-Min PT Zone", "Digital Body Check Kiosk", "Central AC Floor", "Keycard Lockers", "Covered Two-Wheeler Bay"],
        "plans": [
            ("City Express Month", 1090, 30, ["All-day central access", "AC floor & digital lockers", "Starter routine card"]),
            ("Hub Momentum 90", 980, 90, ["Full access", "Express PT orientation", "Monthly body metrics"]),
            ("Hub Pro Year", 860, 365, ["365 days unlimited", "3 PT tune-ups", "Free freeze for 15 days", "Priority support"]),
        ],
        "offers": [
            ("Festive Hub Pass", "15% off Laxmipuri Fitness Hub memberships.", "XMASHUB15", "percentage", 1500, XMAS_START, XMAS_END),
            ("2027 City Upgrade", "Flat ₹500 off any quarterly or annual pass.", "NY27HUB500", "fixed", 50000, NY_START, NY_END),
        ],
    },
    "Mahadwar Muscle Factory": {
        "description": "Old-school brick-and-iron bodybuilding factory built for raw volume, heavy supersets, and vintage champion energy.",
        "equipment": ["Cast-Iron Standard Plates", "Fixed Straight & EZ Barbells", "Vertical Leg Press", "Pec Deck Flye", "Seated Calf Raise", "Multi-Grip Chin-Up Bar", "Flat/Decline Presses"],
        "facilities": ["Raw Iron Bodybuilding Pit", "Classic Posing Mirror Wall", "Veteran Coach Mentorship", "Open Early 5 AM", "Chalk & Belt Hooks"],
        "plans": [
            ("Factory Iron Month", 690, 30, ["Full iron pit access", "Veteran trainer tips", "5 AM early entry"]),
            ("Bulk Season 90", 620, 90, ["Full access", "Hypertrophy split chart", "Monthly arm & waist log"]),
            ("Legend Annual", 540, 365, ["Unlimited raw iron", "Custom bulking/cutting guide", "Factory tank top perk"]),
        ],
        "offers": [
            ("Xmas Heavy Metal", "Flat ₹250 off for lifters joining this December.", "XMASIRON250", "fixed", 25000, XMAS_START, XMAS_END),
            ("New Year Mass 2027", "24% off Mahadwar Muscle Factory passes.", "NY27FACTORY", "percentage", 2400, NY_START, NY_END),
        ],
    },
    "Sambhajinagar Strength Club": {
        "description": "High-grit CrossFit-style strength & conditioning box featuring astro-turf sled lanes, Olympic platforms, and WOD squads.",
        "equipment": ["Astro-Turf Sled Track", "Prowler Push Sleds", "Olympic Bumper Plates", "Concept2 SkiErg", "Assault Air Bikes", "Wall Balls", "Pull-Up Rig Frame"],
        "facilities": ["Daily Coached WOD Boards", "Outdoor Tire Flip Yard", "Foam Roll Recovery Corner", "Chalk Stations", "Team Leaderboard TV"],
        "plans": [
            ("WOD Rookie Month", 1180, 30, ["Unlimited open box", "12 coached WOD classes", "Foundations drill"]),
            ("Engine Builder 90", 1040, 90, ["Unlimited WOD + open box", "OLY lifting workshop", "Performance tracking"]),
            ("Athlete Annual", 890, 365, ["Unlimited everything", "Competition prep clinic", "Recovery kit access", "2 guest passes/mo"]),
        ],
        "offers": [
            ("12 Days of WODmas", "20% off strength & conditioning club passes.", "WODMAS20", "percentage", 2000, XMAS_START, XMAS_END),
            ("New Year Engine 2027", "Flat ₹600 off to crush 2027 PRs.", "NY27WOD600", "fixed", 60000, NY_START, NY_END),
        ],
    },
    "Nagala Park Fit Studio": {
        "description": "Luxury champagne-gold boutique studio offering silent cardio theatre, guided strength pods, and indulgent post-workout spa recovery.",
        "equipment": ["Cardio Theatre Treadmills", "Technogym Artis Line", "StairMaster Climber", "Seated Chest/Row Dual", "Pilates Barrel", "Kettlebell Designer Set", "Cryo Recovery Sleeves"],
        "facilities": ["Luxury Spa & Sauna Lounge", "Private Shower Suites", "Complimentary Espresso & Tea", "Cardio Cinema Screen", "Air Purification System", "Concierge Desk"],
        "plans": [
            ("Studio Reserve Month", 1790, 30, ["Full boutique floor", "Sauna & spa access", "Espresso bar perk", "Towel service"]),
            ("Reserve Quarterly", 1590, 90, ["All studio access", "2 private PT sessions", "Recovery sleeves booking", "Body scan monthly"]),
            ("Platinum Luxe Annual", 1390, 365, ["VIP concierge access", "Unlimited spa & sauna", "6 PT sessions", "30-day travel freeze"]),
        ],
        "offers": [
            ("Holiday Luxe Drop", "28% off Nagala Park Fit Studio memberships.", "XMASLUXE28", "percentage", 2800, XMAS_START, XMAS_END),
            ("2027 Champagne Pass", "Flat ₹900 off annual or quarterly studio plans.", "NY27LUXE900", "fixed", 90000, NY_START, NY_END),
        ],
    },
    "Ruikar Colony Wellness Gym": {
        "description": "Holistic movement sanctuary combining light strength training, morning yoga flows, Zumba energy batches, and breathwork.",
        "equipment": ["Cork Yoga Mats & Blocks", "Light Dumbbell Sets", "Balance BOSU Balls", "Resistance Tubes", "Step Aerobics Risers", "Treadmills", "Stationary Bikes"],
        "facilities": ["Sunlit Wooden Dance/Zumba Floor", "Guided Meditation Corner", "Herbal Hydration Bar", "Women-Friendly Batches", "Indoor Greenery Lounge"],
        "plans": [
            ("Wellness Mix Month", 960, 30, ["Gym + yoga or Zumba", "Herbal hydration access", "Flexible batch timing"]),
            ("Mind & Move 90", 870, 90, ["Unlimited yoga + Zumba + gym", "Breathwork Sunday session", "Wellness check-in"]),
            ("Balance Year Pass", 760, 365, ["All batches all year", "2 nutrition consultations", "Bring-a-friend Saturdays"]),
        ],
        "offers": [
            ("Merry Zen 2026", "18% off holistic wellness & Zumba memberships.", "XMASZEN18", "percentage", 1800, XMAS_START, XMAS_END),
            ("New Year Balance", "Flat ₹400 off any Ruikar Colony wellness pass.", "NY27ZEN400", "fixed", 40000, NY_START, NY_END),
        ],
    },
    "Kadamwadi Fitness Arena": {
        "description": "Bright, upbeat all-rounder arena engineered for beginners, families, and everyday lifters who love clean energy.",
        "equipment": ["Multi-Station Cable Gym", "Incline/Flat Benches", "Dumbbell Set (2-40 kg)", "Treadmills", "Cross-Trainers", "Leg Curl Machine", "Roman Chair"],
        "facilities": ["Open Arena Floor Plan", "Skylight Natural Lighting", "Friendly Floor Coaches", "Filtered Water Station", "Free Parking"],
        "plans": [
            ("Arena Access Month", 720, 30, ["Full gym floor", "Floor coach guidance", "Locker access"]),
            ("Arena Surge 90", 650, 90, ["Full access", "Starter workout split", "Bi-weekly weight log"]),
            ("Arena Champ Year", 560, 365, ["All-year pass", "1 PT jumpstart pack", "Discounted family add-on"]),
        ],
        "offers": [
            ("Xmas Arena Boost", "Flat ₹200 off your Kadamwadi Arena join fee.", "XMASARENA", "fixed", 20000, XMAS_START, XMAS_END),
            ("NY27 Arena Special", "22% off when you lock in 2027 fitness.", "NY27ARENA22", "percentage", 2200, NY_START, NY_END),
        ],
    },
    "Shivaji Peth Body Works": {
        "description": "Authentic local training studio with concrete aesthetics, heavy punching bag corner, and razor-sharp trainer attention.",
        "equipment": ["Heavy Boxing Bag", "Speed Bag Rig", "Cable Crossover", "Barbell Squat Stand", "Dumbbells (2-35 kg)", "Kettlebells", "Dip & Pull-Up Station"],
        "facilities": ["Boxing Conditioning Corner", "Personal Form Spotters", "Dedicated Ab Zone", "Clean Locker Area", "Morning & Late Evening Slots"],
        "plans": [
            ("Body Works Month", 680, 30, ["Weights + boxing bag", "Coach supervision", "Flexible timings"]),
            ("Grind 90 Days", 610, 90, ["Full floor + bag drills", "Monthly strength test", "Locker included"]),
            ("Built Different Year", 520, 365, ["Unlimited year-round", "Hand-wrap starter perk", "Personal routine updates"]),
        ],
        "offers": [
            ("Noel Knockout", "20% off Body Works plans this holiday season.", "XMASKO20", "percentage", 2000, XMAS_START, XMAS_END),
            ("2027 Round One", "Flat ₹250 off your New Year Body Works pass.", "NY27BOX250", "fixed", 25000, NY_START, NY_END),
        ],
    },
    "Station Road Gold Gym": {
        "description": "Massive 24-cardio-machine flagship hub near the station with double-height ceilings, steam rooms, and dedicated posing deck.",
        "equipment": ["24 Commercial Treadmills", "Olympic Half Racks", "Iso-Lateral Row", "Seated Shoulder Press", "Cable Jungle 8-Stack", "Stair Climber", "Seated Leg Press"],
        "facilities": ["Double-Height Mega Floor", "Separate Men/Women Steam", "Supplement & Shake Counter", "Extended Hours", "Ample Car & Bike Parking", "InBody Analytics"],
        "plans": [
            ("Gold Classic Month", 1590, 30, ["Mega floor + 24 cardio line", "Steam room twice/week", "Digital check-in"]),
            ("Gold Momentum 90", 1420, 90, ["Unlimited steam & floor", "InBody check-in", "2 trainer sessions"]),
            ("Gold Crown Annual", 1240, 365, ["All-access mega club", "Unlimited steam room", "5 PT sessions", "Free parking sticker", "2 guest passes/mo"]),
        ],
        "offers": [
            ("Golden Xmas Drop", "Flat ₹600 off Station Road Gold Gym memberships.", "XMASGOLD600", "fixed", 60000, XMAS_START, XMAS_END),
            ("New Year Gold 2027", "26% off your 2027 flagship membership.", "NY27GOLD26", "percentage", 2600, NY_START, NY_END),
        ],
    },
    "Bapat Camp Fitness Point": {
        "description": "Crisp emerald-and-slate functional training zone crafted for athletic mobility, core power, and hybrid fitness lovers.",
        "equipment": ["Black Turf Sled Lane", "Battle Ropes", "Wall Ball Targets", "Competition Kettlebells", "Wooden Plyo Boxes", "Power Rack", "Air Rower"],
        "facilities": ["Functional Turf Zone", "Small-Group Hybrid Classes", "Mobility Recovery Wall", "Filtered Chilled Water", "Clean Restrooms"],
        "plans": [
            ("Point Hybrid Month", 990, 30, ["Turf + strength zone", "4 hybrid classes", "Locker access"]),
            ("Hybrid Quarter", 890, 90, ["Unlimited turf & gym", "Weekly metabolic finisher", "Movement screen"]),
            ("Apex Point Year", 770, 365, ["Full access + all classes", "Quarterly movement screen", "2 PT workshops"]),
        ],
        "offers": [
            ("Xmas Turf Sprint", "19% off functional training memberships.", "XMASTURF19", "percentage", 1900, XMAS_START, XMAS_END),
            ("NY27 Hybrid Mode", "Flat ₹400 off any Bapat Camp pass.", "NY27POINT400", "fixed", 40000, NY_START, NY_END),
        ],
    },
    "Uchgaon Power Gym": {
        "description": "Community-powered combat & strength gym featuring a boxing ring corner, kettlebell wall, and red-rubber athletic flooring.",
        "equipment": ["Kettlebell Wall", "Boxing Corner & Bags", "Barbell Sets", "Heavy Tractor Tire", "Sledgehammer Station", "Bench Press Rack", "Jump Boxes"],
        "facilities": ["Boxing Ring Corner", "Community Team Challenges", "Shock-Absorbing Red Flooring", "Outdoor Sprint Lane", "Free Parking"],
        "plans": [
            ("Community Month", 650, 30, ["Full gym + boxing corner", "Team Saturday challenge", "Water refill"]),
            ("Warrior 90 Days", 590, 90, ["Unlimited access", "Combat conditioning drills", "Strength scorecard"]),
            ("Uchgaon Strong Year", 510, 365, ["All-year pass", "Free boxing wraps", "Challenge trophy entry"]),
        ],
        "offers": [
            ("Jingle Grit Sale", "Flat ₹200 off Uchgaon Power Gym plans.", "XMASGRIT200", "fixed", 20000, XMAS_START, XMAS_END),
            ("2027 Fighter Pass", "21% off your New Year athletic membership.", "NY27FIGHT21", "percentage", 2100, NY_START, NY_END),
        ],
    },
    "Phulewadi Flex Zone": {
        "description": "Zero-intimidation beginner-first studio with guided zone markers, friendly mentors, and bright mint-and-charcoal design.",
        "equipment": ["Guided Pin Machines", "Beginner Dumbbell Set", "Dual Treadmills", "Recumbent Bike", "TRX Straps", "Stretch Mats", "Stability Balls"],
        "facilities": ["Color-Coded Beginner Zones", "Dedicated Orientation Coach", "Bright AC Interior", "Drinking Water & Lockers", "Calm Music Volume"],
        "plans": [
            ("First Step Month", 690, 30, ["Guided zone access", "Day-1 machine walkthrough", "Starter card"]),
            ("Confidence 90", 610, 90, ["Full floor access", "Monthly form refresh", "Beginner Q&A check"]),
            ("Flex Habit Year", 530, 365, ["Full year unlimited", "3 guided check-ins", "Habit tracking sheet"]),
        ],
        "offers": [
            ("Xmas First Step", "25% off for new members starting this Christmas.", "XMASSTART25", "percentage", 2500, XMAS_START, XMAS_END),
            ("New Year Habit 2027", "Flat ₹220 off your beginner-friendly pass.", "NY27HABIT", "fixed", 22000, NY_START, NY_END),
        ],
    },
    "Kawala Naka Fitness Club": {
        "description": "Spacious highway-side club with floor-to-ceiling glass walls, golden-hour cardio deck, and stress-free parking.",
        "equipment": ["Glass-View Treadmills", "Elliptical Bank", "Seated Cable Row", "Multi-Angle Bench Press", "Smith Machine", "Leg Press", "Dual Pulley Stack"],
        "facilities": ["Ample Four-Wheeler Parking", "Panoramic Glass Cardio Deck", "Executive Changing Rooms", "AC Strength Floor", "Early Commuter Hours"],
        "plans": [
            ("Drive-In Month", 1120, 30, ["Gym + glass cardio deck", "Reserved parking access", "Locker use"]),
            ("Highway 90 Pass", 990, 90, ["Unlimited access", "Commuter quick-plan", "Body fat check monthly"]),
            ("Club Horizon Year", 870, 365, ["Full access 365 days", "3 PT sessions", "15-day travel pause"]),
        ],
        "offers": [
            ("Holiday Drive-In", "Flat ₹350 off Kawala Naka memberships.", "XMASDRIVE350", "fixed", 35000, XMAS_START, XMAS_END),
            ("NY27 Horizon Pass", "20% off your New Year club membership.", "NY27HORIZON", "percentage", 2000, NY_START, NY_END),
        ],
    },
    "Shiye Fit Life": {
        "description": "Cozy, bright morning-batch fitness loft loved by locals for rowing intervals, tidy racks, and personal encouragement.",
        "equipment": ["Water Rowing Machines", "Compact Dumbbell Tower", "Bench Press", "Ab Roller Station", "Spin Cycle", "Kettlebells", "Resistance Bands"],
        "facilities": ["Sunlit Loft Vibes", "Small Morning & Evening Batches", "Indoor Plant Decor", "Clean Drinking Water", "Personal Check-In Book"],
        "plans": [
            ("Loft Morning Month", 640, 30, ["Choice of morning/evening batch", "Rowing + weights", "Basic guidance"]),
            ("Steady Life 90", 580, 90, ["All batches", "Rowing interval plan", "Monthly weigh-in"]),
            ("Fit Life Annual", 495, 365, ["Full year loft access", "Custom home-day routine", "Festive merch perk"]),
        ],
        "offers": [
            ("Cozy Xmas 2026", "17% off Shiye Fit Life batches.", "XMASLOFT17", "percentage", 1700, XMAS_START, XMAS_END),
            ("NY27 Fresh Morning", "Flat ₹200 off any Shiye Fit Life plan.", "NY27SHIYE200", "fixed", 20000, NY_START, NY_END),
        ],
    },
    "Gokul Shirgaon Iron House": {
        "description": "Industrial-chic steel-beam gym engineered for early-shift professionals and serious lifters who train at dawn.",
        "equipment": ["Power Rack Duo", "Industrial Dumbbell Bank", "Deadlift Platform", "Chest-Supported Row", "Heavy Cable Machine", "Fan Bike", "Dip Station"],
        "facilities": ["Early Shift 5 AM Opening", "Tall Window Ventilation", "Lockers for Shift Bags", "Quick Rinse Showers", "Two-Wheeler & Car Parking"],
        "plans": [
            ("Early Shift Month", 940, 30, ["5 AM access unlocked", "Shift-bag lockers", "All strength zones"]),
            ("Steel Quarter 90", 850, 90, ["Full access", "Shift-friendly meal guide", "1 form session"]),
            ("Iron Foundry Year", 740, 365, ["All-year industrial iron", "3 PT sessions", "Free shift freeze (14 days)"]),
        ],
        "offers": [
            ("Dawn Xmas Deal", "Flat ₹300 off early-shift iron passes.", "XMASDAWN300", "fixed", 30000, XMAS_START, XMAS_END),
            ("NY27 Steel Year", "22% off Gokul Shirgaon Iron House.", "NY27STEEL22", "percentage", 2200, NY_START, NY_END),
        ],
    },
    "Pachgaon Health Club": {
        "description": "Peaceful eco-inspired health club surrounded by Pachgaon hill views, bamboo accents, and open-air mobility sessions.",
        "equipment": ["Bamboo Stretch Bars", "Rowing Machine", "Light-to-Mid Dumbbells", "Cable Tower", "Exercise Bikes", "Yoga Props", "Foam Rollers"],
        "facilities": ["Panoramic Hill-View Deck", "Open-Air Breathing Patio", "Eco-Timber Interiors", "Herbal Water Infusion", "Calm Crowd Guarantee"],
        "plans": [
            ("Hill View Month", 730, 30, ["Indoor + open-air deck", "Sunday hill stretch", "Bag locker"]),
            ("Eco Wellness 90", 660, 90, ["Full access", "Mobility flow guide", "Stress-relief workshop"]),
            ("Nature Club Year", 570, 365, ["All-year peaceful access", "2 wellness reviews", "Guest pass each quarter"]),
        ],
        "offers": [
            ("Winter Hills Xmas", "20% off peaceful hill-view memberships.", "XMASHILL20", "percentage", 2000, XMAS_START, XMAS_END),
            ("NY27 Fresh Air", "Flat ₹260 off your 2027 wellness start.", "NY27HILLS260", "fixed", 26000, NY_START, NY_END),
        ],
    },
    "Mangalwar Peth Fitness Lab": {
        "description": "Science-driven performance lab built for technique mastery, small-group coaching, and measurable strength metrics.",
        "equipment": ["Velocity Tracking Bars", "Force-Plate Squat Station", "Calibrated Dumbbells", "Adjustable Cable Columns", "Glute-Ham Developer", "Concept2 Rower", "Nordic Curl Bench"],
        "facilities": ["Technique Analysis Mirror Bay", "Small-Batch Coaching (Max 6)", "Whiteboard Progress Tracking", "Recovery Foam Zone", "AC Lab Environment"],
        "plans": [
            ("Lab Diagnostic Month", 1220, 30, ["Movement assessment", "Small-batch floor access", "Technique notes"]),
            ("Performance Lab 90", 1090, 90, ["Bi-weekly video form check", "Custom strength metrics", "Lab access"]),
            ("Data Athlete Year", 940, 365, ["Full year diagnostics", "Quarterly force-plate test", "Periodized annual plan"]),
        ],
        "offers": [
            ("Xmas Lab Code", "18% off science-backed training plans.", "XMASLAB18", "percentage", 1800, XMAS_START, XMAS_END),
            ("NY27 Precision Pass", "Flat ₹500 off your 2027 performance lab plan.", "NY27LAB500", "fixed", 50000, NY_START, NY_END),
        ],
    },
    "Dasara Chowk Muscle Hub": {
        "description": "Dedicated powerlifting & raw strength hub featuring combo racks, competition kilo plates, and roaring lifting energy.",
        "equipment": ["IPF-Spec Combo Racks", "Competition Kilo Plates", "Deadlift Jack & Platform", "Safety Squat Bar", "Hex Trap Bar", "Belt Squat Machine", "Chalk Bowl Stand"],
        "facilities": ["Platform Booking System", "Belt & Wrap Loaner Rack", "Loud Bass Sound Zone", "Meet-Prep Coaching", "Hydration Station"],
        "plans": [
            ("Lifter Month", 810, 30, ["Platform + rack access", "Chalk & belt loaner", "Strength log"]),
            ("Meet Prep 90", 740, 90, ["Unlimited platform access", "12-week peaking spreadsheet", "Max-out Saturday"]),
            ("Total Beast Year", 640, 365, ["All-year powerlifting hub", "2 mock-meet entries", "Technique coaching check"]),
        ],
        "offers": [
            ("Santa PR Drop", "Flat ₹280 off Dasara Chowk powerlifting passes.", "XMASPR280", "fixed", 28000, XMAS_START, XMAS_END),
            ("NY27 Heavy Total", "25% off New Year strength hub plans.", "NY27PR25", "percentage", 2500, NY_START, NY_END),
        ],
    },
    "Sane Guruji Active Gym": {
        "description": "Warm, family-first fitness center with dedicated women's timings, bright skylights, and encouraging community trainers.",
        "equipment": ["Treadmills with Cushion Deck", "Upright & Recumbent Bikes", "All-In-One Multi Gym", "Free Weights Zone", "Stretch & Core Mats", "Vibration Massager"],
        "facilities": ["Dedicated Women's Hours", "Bright Skylight Hall", "Family Membership Desk", "Safe CCTV Premises", "Easy Ground-Floor Entry"],
        "plans": [
            ("Family Active Month", 920, 30, ["Full gym + women's slots", "Friendly floor trainers", "Locker access"]),
            ("Wellness Family 90", 830, 90, ["All timings included", "Posture & mobility check", "Nutrition tips sheet"]),
            ("Active Home Year", 720, 365, ["Best value for families", "Free 10-day family guest pass", "Quarterly check-up"]),
        ],
        "offers": [
            ("Family Xmas Joy", "20% off family & women's-hour memberships.", "XMASFAM20", "percentage", 2000, XMAS_START, XMAS_END),
            ("NY27 Family Move", "Flat ₹400 off your 2027 family fitness start.", "NY27FAM400", "fixed", 40000, NY_START, NY_END),
        ],
    },
    "New Shahupuri Cardio Club": {
        "description": "Electric neon HIIT & cycling rave studio engineered for high-sweat calorie burns, live DJ playlists, and squad rides.",
        "equipment": ["Magnetic Spin Bikes (20)", "Assault AirBikes", "Curved Sprint Treadmills", "Concept2 Rowers", "Battle Ropes", "Slam Balls", "Heart-Rate Display Wall"],
        "facilities": ["Neon Laser Cycle Studio", "Live Beat DJ Weekends", "Heart-Rate Zone Leaderboard", "Cool Eucalyptus Towels", "Electrolyte Hydration Bar"],
        "plans": [
            ("Sweat Drop Month", 1520, 30, ["Unlimited HIIT + spin rides", "Heart-rate strap loan", "Electrolyte bar perk"]),
            ("Rave Cardio 90", 1360, 90, ["Unlimited classes + floor", "2 buddy ride passes", "Body-comp tracking"]),
            ("Pulse Unlimited Year", 1180, 365, ["VIP bike booking", "Unlimited towel + hydration", "Special DJ event access", "3 PT sessions"]),
        ],
        "offers": [
            ("Xmas Beat Drop", "30% off HIIT & spin rave passes this Christmas!", "XMASBEAT30", "percentage", 3000, XMAS_START, XMAS_END),
            ("NY27 Midnight Ride", "Flat ₹750 off annual & quarterly Pulse passes.", "NY27PULSE", "fixed", 75000, NY_START, NY_END),
        ],
    },
    "Kalamba Road Fitness Pro": {
        "description": "Clean, sunlight-filled budget-pro gym boasting Kolhapur's best dedicated stretching, mobility, and foam-rolling deck.",
        "equipment": ["Dedicated Mobility Mats", "Pro Foam Rollers & Lacrosse Balls", "Colorful Loop Bands", "Selectorized Cardio Pair", "Adjustable Dumbbells", "Lat/Row Cable", "Leg Extension"],
        "facilities": ["Sunlit Stretching & Mobility Deck", "Post-Run Recovery Corner", "Tidy Airy Layout", "Filtered Drinking Water", "Budget Pro Desk"],
        "plans": [
            ("Pro Stretch Month", 630, 30, ["Gym + mobility deck", "Guided daily stretch sheet", "Bag cubbies"]),
            ("Mobility Plus 90", 560, 90, ["Full access", "Foam-roll recovery workshop", "Posture check"]),
            ("Kalamba Pro Year", 480, 365, ["Most affordable annual pass", "2 posture updates", "1 free friend pass/quarter"]),
        ],
        "offers": [
            ("Xmas Flex & Stretch", "Flat ₹180 off Kalamba Road Fitness Pro.", "XMASPRO180", "fixed", 18000, XMAS_START, XMAS_END),
            ("NY27 Pain-Free Move", "23% off your New Year mobility + gym plan.", "NY27PRO23", "percentage", 2300, NY_START, NY_END),
        ],
    },
}


def main():
    db = SessionLocal()
    try:
        gyms = db.query(Gym).order_by(Gym.name).all()
        updated_gyms = 0
        created_plans = 0
        created_campaigns = 0
        created_offers = 0

        for gym in gyms:
            profile = GYM_PROFILES.get(gym.name)
            if not profile:
                print(f"SKIP (no profile map): {gym.name}")
                continue

            # 1. Unique description, equipment, facilities
            gym.description = profile["description"]
            gym.equipment = profile["equipment"]
            gym.facilities = profile["facilities"]
            updated_gyms += 1

            # 2. Unique custom plans (deactivate old generic plans safely, upsert custom plans)
            existing_plans = {
                p.name: p
                for p in db.query(GymPlan).filter(GymPlan.gym_id == gym.gym_id).all()
            }
            target_names = {p[0] for p in profile["plans"]}
            for old_name, old_plan in existing_plans.items():
                if old_name not in target_names and old_plan.is_active:
                    old_plan.is_active = False

            for name, price, days, feats in profile["plans"]:
                if name in existing_plans:
                    p = existing_plans[name]
                    p.price_monthly = price
                    p.duration_days = days
                    p.features = feats
                    p.is_active = True
                else:
                    db.add(
                        GymPlan(
                            gym_id=gym.gym_id,
                            name=name,
                            price_monthly=price,
                            duration_days=days,
                            features=feats,
                            is_active=True,
                            is_demo=bool(gym.is_demo),
                        )
                    )
                    created_plans += 1

            # 3. Unique Christmas & New Year 2027 campaigns + offers
            existing_campaigns = {
                c.name: c
                for c in db.query(GymCampaign).filter(GymCampaign.gym_id == gym.gym_id).all()
            }
            existing_offers = {
                o.code: o
                for o in db.query(GymOffer).filter(GymOffer.gym_id == gym.gym_id).all()
            }

            for camp_name, camp_desc, code, dtype, dval, starts_at, ends_at in profile["offers"]:
                camp = existing_campaigns.get(camp_name)
                if not camp:
                    camp = GymCampaign(
                        gym_id=gym.gym_id,
                        created_by=gym.owner_id,
                        name=camp_name,
                        description=camp_desc,
                        is_active=True,
                        is_demo=bool(gym.is_demo),
                    )
                    db.add(camp)
                    db.flush()
                    existing_campaigns[camp_name] = camp
                    created_campaigns += 1
                else:
                    camp.description = camp_desc
                    camp.is_active = True

                offer = existing_offers.get(code)
                if not offer:
                    db.add(
                        GymOffer(
                            campaign_id=camp.campaign_id,
                            gym_id=gym.gym_id,
                            code=code,
                            discount_type=dtype,
                            discount_value=dval,
                            starts_at=starts_at,
                            ends_at=ends_at,
                            is_active=True,
                            is_demo=bool(gym.is_demo),
                        )
                    )
                    created_offers += 1
                else:
                    offer.discount_type = dtype
                    offer.discount_value = dval
                    offer.starts_at = starts_at
                    offer.ends_at = ends_at
                    offer.is_active = True

        db.commit()
        print(
            f"SUCCESS: updated {updated_gyms} gyms, created {created_plans} plans, "
            f"{created_campaigns} campaigns, {created_offers} offers."
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
