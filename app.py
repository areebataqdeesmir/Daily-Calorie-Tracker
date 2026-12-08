"""Simple Calorie Tracker - Streamlit + Gemini (free model)."""
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone

from pathlib import Path

import pandas as pd
import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="Calorie Tracker", page_icon="🥗")

# ------------------------------------------------------------------ settings
MODEL = "gemini-2.5-flash-lite"  # free Gemini model (change here if Google renames it)
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)
PKT = timezone(timedelta(hours=5))  # Pakistan time, so "today" is correct on the cloud

MEALS = ["Breakfast", "Lunch", "Dinner", "Snacks"]
ACTIVITY = {
    "Sedentary (desk job, little exercise)": 1.2,
    "Lightly active (exercise 1-3 days/week)": 1.375,
    "Moderately active (exercise 3-5 days/week)": 1.55,
    "Very active (hard exercise 6-7 days/week)": 1.725,
}
GOALS = {"Maintain weight": 0, "Gradual weight loss": -500, "Gradual weight gain": 300}
MIN_KCAL = {"Male": 1500, "Female": 1200}  # never go below this
SPLIT = {"protein": 0.20, "carbs": 0.50, "fat": 0.30}  # share of daily calories
KCAL_PER_G = {"protein": 4, "carbs": 4, "fat": 9}

# name, portion, grams, kcal, protein g, carbs g, fat g  (average home-cooked values)
FOODS = [
    ("Roti (chapati)", "1 medium", 40, 110, 3.5, 21, 1.5),
    ("Phulka", "1 small", 30, 80, 2.7, 16, 0.5),
    ("Paratha (plain)", "1 medium", 80, 260, 5, 32, 12),
    ("Aloo paratha", "1 medium", 120, 300, 6, 40, 13),
    ("Naan", "1 piece", 90, 260, 8, 45, 5),
    ("Puri", "1 piece", 40, 150, 3, 17, 8),
    ("Bread (white)", "1 slice", 30, 80, 2.5, 15, 1),
    ("Chawal (boiled white rice)", "1 cup", 160, 205, 4.3, 45, 0.4),
    ("Chicken biryani", "1 plate", 300, 490, 22, 60, 17),
    ("Chicken pulao", "1 plate", 250, 380, 17, 50, 12),
    ("Vegetable pulao", "1 plate", 250, 330, 6, 52, 10),
    ("Daal masoor", "1 bowl", 200, 190, 11, 27, 4.5),
    ("Daal chana", "1 bowl", 200, 240, 12, 30, 8),
    ("Daal mash", "1 bowl", 200, 220, 12, 26, 8),
    ("Chana (chole) salan", "1 bowl", 200, 280, 12, 35, 10),
    ("Chicken salan", "1 bowl", 200, 300, 24, 6, 20),
    ("Chicken karahi", "1 bowl", 200, 330, 26, 7, 22),
    ("Beef salan", "1 bowl", 200, 380, 26, 6, 28),
    ("Qeema", "1 bowl", 200, 360, 24, 8, 26),
    ("Aloo gobi", "1 bowl", 200, 180, 4, 22, 9),
    ("Aloo salan", "1 bowl", 200, 200, 3, 26, 10),
    ("Bhindi", "1 bowl", 150, 130, 3, 12, 8),
    ("Saag (sarson / palak)", "1 bowl", 200, 200, 8, 10, 14),
    ("Mixed sabzi", "1 bowl", 200, 150, 4, 16, 8),
    ("Dahi (yogurt)", "1 bowl", 100, 65, 3.5, 4.7, 3.5),
    ("Raita", "1 bowl", 100, 55, 3, 5, 2.5),
    ("Chai (doodh patti, with sugar)", "1 cup", 200, 110, 5, 12, 4),
    ("Chai (milk, no sugar)", "1 cup", 200, 70, 4, 6, 3.5),
    ("Lassi (sweet)", "1 glass", 250, 190, 6, 30, 5),
    ("Lassi (salty)", "1 glass", 250, 100, 6, 8, 4),
    ("Milk (full cream)", "1 glass", 250, 160, 8, 12, 8.5),
    ("Boiled egg", "1 egg", 50, 78, 6.3, 0.6, 5.3),
    ("Omelette (2 eggs)", "1 serving", 120, 200, 13, 2, 15),
    ("Halwa (suji)", "1 small bowl", 100, 280, 3, 40, 12),
    ("Chana chaat", "1 plate", 150, 220, 9, 32, 6),
    ("Samosa (aloo)", "1 piece", 60, 170, 3, 18, 10),
    ("Pakora", "4 pieces", 80, 200, 5, 18, 12),
    ("Seekh kabab", "1 piece", 60, 120, 9, 2, 8),
    ("Chapli kabab", "1 piece", 100, 240, 14, 8, 17),
    ("Shami kabab", "1 piece", 50, 100, 7, 6, 5),
    ("Chicken tikka", "2 pieces", 100, 150, 20, 3, 6),
    ("Nihari", "1 bowl", 250, 450, 28, 8, 34),
    ("Haleem", "1 bowl", 250, 330, 20, 30, 14),
    ("Banana", "1 medium", 120, 105, 1.3, 27, 0.4),
    ("Apple", "1 medium", 180, 95, 0.5, 25, 0.3),
    ("Mango", "1 cup sliced", 165, 100, 1.4, 25, 0.6),
    ("Dates (khajoor)", "3 pieces", 24, 66, 0.6, 18, 0.1),
    ("Almonds", "10 pieces", 12, 70, 2.5, 2.6, 6),
    ("Rusk", "1 piece", 12, 50, 1.2, 9, 1),
    ("Biscuit (plain)", "2 pieces", 16, 70, 1, 12, 2),
    ("Cola", "1 glass", 250, 105, 0, 27, 0),
    ("Jalebi", "2 pieces", 60, 220, 2, 40, 6),
    ("Gulab jamun", "1 piece", 40, 140, 2, 21, 6),
    ("Kheer", "1 bowl", 150, 230, 6, 35, 7),
    ("Cucumber salad", "1 plate", 100, 15, 0.7, 3.6, 0.1),
    ("Ghee", "1 teaspoon", 5, 45, 0, 0, 5),
    ("Cooking oil", "1 teaspoon", 5, 40, 0, 0, 4.5),
]
COLS = ["name", "portion", "grams", "kcal", "protein", "carbs", "fat"]
DB = [dict(zip(COLS, f)) for f in FOODS]

# ------------------------------------------------------------------ styling
# Colours are not hard-coded, so Streamlit's Light / Dark theme works automatically
# (top-right menu -> Settings -> Theme).
st.markdown(
    """
    <style>
    .stButton > button, .stDownloadButton > button {
        width: 100%; padding: 0.8rem 1rem; font-size: 1.1rem;
        font-weight: 600; border-radius: 12px;
    }
    [data-testid="stMetricValue"] { font-size: 1.9rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ------------------------------------------------------------------ storage
def load_data(user):
    path = DATA_DIR / f"{user}.json"
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            pass
    return {"profile": {}, "custom_foods": [], "log": {}}


def save():
    path = DATA_DIR / f"{st.session_state.user}.json"
    path.write_text(json.dumps(st.session_state.data, indent=2))


def flash(msg):
    st.session_state.flash = msg


# ------------------------------------------------------------------ maths
def restricted(p):
    """No calorie targets for under 18s, or during pregnancy / breastfeeding."""
    return p["age"] < 18 or p.get("pregnant", False)


def get_target(p):
    """Mifflin-St Jeor BMR x activity factor, then goal adjustment and safety floor."""
    if not p or restricted(p):
        return None
    sex_term = 5 if p["sex"] == "Male" else -161
    bmr = 10 * p["weight"] + 6.25 * p["height"] - 5 * p["age"] + sex_term
    factor = ACTIVITY[p["activity"]]
    tdee = bmr * factor
    adj = GOALS[p["goal"]]
    capped = False
    if adj < 0 and -adj > 0.2 * tdee:  # never cut more than 20%
        adj, capped = -0.2 * tdee, True
    raw = tdee + adj
    floor = MIN_KCAL[p["sex"]]
    return {
        "bmr": bmr, "factor": factor, "tdee": tdee, "adj": adj, "capped": capped,
        "raw": raw, "floor": floor, "floored": raw < floor,
        "target": int(round(max(raw, floor))),
    }


def show_calculation(p, t):
    sex_text = "+ 5" if p["sex"] == "Male" else "− 161"
    lines = [
        "**Step 1 – BMR (Mifflin-St Jeor)**",
        f"10 × {p['weight']:g} kg + 6.25 × {p['height']:.0f} cm − 5 × {p['age']} years "
        f"{sex_text} = **{t['bmr']:.0f} kcal**",
        "**Step 2 – Activity factor (maintenance calories)**",
        f"{t['bmr']:.0f} × {t['factor']} = **{t['tdee']:.0f} kcal**",
        "**Step 3 – Your goal**",
    ]
    if t["adj"] == 0:
        lines.append("Maintain weight: no change.")
    else:
        note = " (limited to 20% of maintenance to keep it gradual)" if t["capped"] else ""
        lines.append(f"{t['tdee']:.0f} {t['adj']:+.0f} kcal{note} = **{t['raw']:.0f} kcal**")
    lines.append("**Step 4 – Safe minimum check**")
    if t["floored"]:
        lines.append(f"{t['raw']:.0f} is below the safe minimum of {t['floor']} kcal for adults, "
                     f"so your target is set to **{t['target']} kcal**.")
    else:
        lines.append(f"Above the safe minimum of {t['floor']} kcal ✓ "
                     f"→ **Daily target: {t['target']} kcal**")
    st.markdown("\n\n".join(lines))


def day_totals(day_key):
    totals = {"kcal": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}
    for e in st.session_state.data["log"].get(day_key, []):
        for k in totals:
            totals[k] += e[k] * e["servings"]
    return totals


# ------------------------------------------------------------------ Gemini (AI)
def ask_ai(system, user_msg, json_mode=False):
    try:
        key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it in the app's Secrets.")
    config = types.GenerateContentConfig(
        system_instruction=system, temperature=0.3, max_output_tokens=300,
        response_mime_type="application/json" if json_mode else None,
    )
    reply = genai.Client(api_key=key).models.generate_content(
        model=MODEL, contents=user_msg, config=config)
    return reply.text


def ai_fill():
    """Button callback: ask Gemini to estimate one portion of a custom food."""
    s = st.session_state
    if not s.cf_name.strip():
        s.cf_msg = ("warning", "Type the food name first.")
        return
    try:
        text = ask_ai(
            "You are a nutrition database for Pakistani home food. Reply ONLY with JSON: "
            '{"grams": number, "kcal": number, "protein": number, "carbs": number, "fat": number}',
            f"One portion of: {s.cf_name} ({s.cf_portion or 'typical household portion'}).",
            json_mode=True,
        )
        d = json.loads(text)
        s.cf_grams = min(max(float(d["grams"]), 1.0), 2000.0)
        s.cf_kcal = min(max(float(d["kcal"]), 0.0), 5000.0)
        s.cf_protein = min(max(float(d["protein"]), 0.0), 500.0)
        s.cf_carbs = min(max(float(d["carbs"]), 0.0), 1000.0)
        s.cf_fat = min(max(float(d["fat"]), 0.0), 500.0)
        s.cf_msg = ("info", "AI estimate filled in. It is only a guess, so please check the numbers.")
    except Exception as err:
        s.cf_msg = ("error", f"Could not get an AI estimate: {err}")


def add_custom_food():
    """Button callback: save the custom food and clear the form."""
    s = st.session_state
    if not s.cf_name.strip() or s.cf_kcal <= 0:
        s.cf_msg = ("warning", "Please enter a food name and calories above 0.")
        return
    s.data["custom_foods"].append({
        "name": s.cf_name.strip(), "portion": s.cf_portion.strip() or "1 portion",
        "grams": s.cf_grams, "kcal": s.cf_kcal, "protein": s.cf_protein,
        "carbs": s.cf_carbs, "fat": s.cf_fat,
    })
    save()
    s.cf_msg = ("success", f"'{s.cf_name.strip()}' added to your foods ✅")
    s.cf_name, s.cf_portion = "", ""
    s.cf_grams, s.cf_kcal, s.cf_protein, s.cf_carbs, s.cf_fat = 100.0, 0.0, 0.0, 0.0, 0.0


# ------------------------------------------------------------------ page start
st.title("🥗 Calorie Tracker")
name = st.text_input("Your name (this keeps your data separate)", placeholder="e.g. areeba")
user = re.sub(r"[^a-z0-9_-]", "", name.strip().lower().replace(" ", "_"))
if not user:
    st.info("Type your name above to begin.")
    st.stop()

if st.session_state.get("user") != user:
    st.session_state.user = user
    st.session_state.data = load_data(user)
    st.session_state.pop("tip", None)

data = st.session_state.data
profile = data["profile"]
today = datetime.now(PKT).date()

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

tab_dash, tab_log, tab_custom, tab_profile, tab_backup = st.tabs(
    ["📊 Dashboard", "🍽️ Food log", "➕ My foods", "👤 Profile", "💾 Backup"]
)

# ------------------------------------------------------------------ Dashboard
with tab_dash:
    target = get_target(profile)
    totals = day_totals(today.isoformat())
    st.subheader(f"Today, {today:%d %b %Y}")

    if not profile:
        st.info("Set up your profile (Profile tab) to get a daily target.")
    elif target is None:
        st.info("Daily calorie targets are not provided for people under 18 or during "
                "pregnancy or breastfeeding, because needs are different. Please speak "
                "with a registered dietitian or your doctor. You can still log your food here.")

    if target:
        goal_kcal = target["target"]
        left = goal_kcal - totals["kcal"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Target", f"{goal_kcal:,}")
        c2.metric("Eaten", f"{totals['kcal']:,.0f}")
        c3.metric("Remaining", f"{max(left, 0):,.0f}")
        st.progress(min(totals["kcal"] / goal_kcal, 1.0))
        if left < 0:
            st.caption(f"You are {-left:,.0f} kcal above today's target. That's okay – "
                       "one day does not define your progress.")
        with st.expander("How is my target calculated?"):
            show_calculation(profile, target)
    else:
        st.metric("Eaten today (kcal)", f"{totals['kcal']:,.0f}")

    st.subheader("Macros")
    for col, (key, label) in zip(st.columns(3), [("protein", "Protein"), ("carbs", "Carbs"), ("fat", "Fat")]):
        if target:
            goal_g = target["target"] * SPLIT[key] / KCAL_PER_G[key]
            col.metric(label, f"{totals[key]:.0f} / {goal_g:.0f} g")
            col.progress(min(totals[key] / goal_g, 1.0))
        else:
            col.metric(label, f"{totals[key]:.0f} g")
    if target:
        st.caption("Macro goals use a 20% protein / 50% carbs / 30% fat split of your target.")

    st.subheader("Last 7 days")
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    trend = pd.DataFrame(
        {"Calories eaten": [day_totals(d.isoformat())["kcal"] for d in days]},
        index=pd.to_datetime(days),
    )
    if target:
        trend["Target"] = target["target"]
    st.line_chart(trend)
    st.caption("Days with nothing logged show as 0.")

    if st.button("💬 Get a friendly tip"):
        summary = (f"Today I ate {totals['kcal']:.0f} kcal, {totals['protein']:.0f} g protein, "
                   f"{totals['carbs']:.0f} g carbs, {totals['fat']:.0f} g fat. "
                   + (f"My daily target is {target['target']} kcal." if target else "I have no calorie target."))
        try:
            with st.spinner("Thinking..."):
                st.session_state.tip = ask_ai(
                    "You are a kind nutrition coach for Pakistani adults. Give ONE short, "
                    "encouraging tip (max 60 words) with a practical Pakistani food idea. "
                    "Never shame, never use guilt, no medical advice, simple English.",
                    summary,
                )
        except Exception as err:
            st.session_state.tip = f"Could not get a tip right now: {err}"
    if "tip" in st.session_state:
        st.info(st.session_state.tip)

# ------------------------------------------------------------------ Food log
with tab_log:
    day = st.date_input("Date", today)
    day_key = day.isoformat()

    st.subheader("Add food")
    foods = DB + data["custom_foods"]
    meal = st.selectbox("Meal", MEALS)
    idx = st.selectbox(
        "Food (type to search)", range(len(foods)),
        format_func=lambda i: f"{foods[i]['name']} – {foods[i]['portion']} ({foods[i]['grams']:g} g)",
    )
    food = foods[idx]
    servings = st.number_input("Number of portions", 0.25, 20.0, 1.0, step=0.25)
    st.caption(f"= {food['kcal'] * servings:.0f} kcal · protein {food['protein'] * servings:.1f} g · "
               f"carbs {food['carbs'] * servings:.1f} g · fat {food['fat'] * servings:.1f} g")
    if st.button("➕ Add to log"):
        entry = {"id": uuid.uuid4().hex[:8], "meal": meal, "food": food["name"],
                 "portion": food["portion"], "servings": servings}
        entry.update({k: food[k] for k in ("kcal", "protein", "carbs", "fat")})
        data["log"].setdefault(day_key, []).append(entry)
        save()
        flash(f"{food['name']} added ✅")
        st.rerun()

    st.subheader(f"Log for {day:%d %b %Y}")
    entries = data["log"].get(day_key, [])
    for m in MEALS:
        items = [e for e in entries if e["meal"] == m]
        st.markdown(f"#### {m} — {sum(e['kcal'] * e['servings'] for e in items):.0f} kcal")
        if not items:
            st.caption("Nothing logged yet.")
        for e in items:
            title = f"{e['food']} × {e['servings']:g} — {e['kcal'] * e['servings']:.0f} kcal"
            with st.expander(title):
                new_servings = st.number_input("Portions", 0.25, 20.0, max(float(e["servings"]), 0.25),
                                               step=0.25, key=f"s_{e['id']}")
                new_meal = st.selectbox("Meal", MEALS, index=MEALS.index(e["meal"]), key=f"m_{e['id']}")
                b1, b2 = st.columns(2)
                if b1.button("💾 Save changes", key=f"save_{e['id']}"):
                    e["servings"], e["meal"] = new_servings, new_meal
                    save()
                    flash("Changes saved ✅")
                    st.rerun()
                if b2.button("🗑️ Delete", key=f"del_{e['id']}"):
                    data["log"][day_key] = [x for x in entries if x["id"] != e["id"]]
                    save()
                    flash("Entry deleted.")
                    st.rerun()

# ------------------------------------------------------------------ My foods
with tab_custom:
    s = st.session_state
    for key, default in [("cf_name", ""), ("cf_portion", ""), ("cf_grams", 100.0), ("cf_kcal", 0.0),
                         ("cf_protein", 0.0), ("cf_carbs", 0.0), ("cf_fat", 0.0)]:
        s.setdefault(key, default)

    st.subheader("Add your own food")
    st.text_input("Food name", key="cf_name")
    st.text_input("Portion (e.g. 1 bowl, 1 piece)", key="cf_portion")
    st.button("✨ Estimate nutrition with AI", on_click=ai_fill)
    st.number_input("Grams per portion", 1.0, 2000.0, step=5.0, key="cf_grams")
    st.number_input("Calories (kcal)", 0.0, 5000.0, step=5.0, key="cf_kcal")
    st.number_input("Protein (g)", 0.0, 500.0, step=0.5, key="cf_protein")
    st.number_input("Carbs (g)", 0.0, 1000.0, step=0.5, key="cf_carbs")
    st.number_input("Fat (g)", 0.0, 500.0, step=0.5, key="cf_fat")
    st.button("💾 Save this food", on_click=add_custom_food)

    if "cf_msg" in s:
        kind, text = s.pop("cf_msg")
        getattr(st, kind)(text)
    check = 4 * s.cf_protein + 4 * s.cf_carbs + 9 * s.cf_fat
    if s.cf_kcal > 0 and check > 0 and abs(check - s.cf_kcal) / s.cf_kcal > 0.25:
        st.warning(f"Heads up: your protein, carbs and fat add up to about {check:.0f} kcal, "
                   "which differs from the calories you entered. Please double-check.")

    st.subheader("Your saved foods")
    if not data["custom_foods"]:
        st.caption("No custom foods yet.")
    for i, f in enumerate(data["custom_foods"]):
        c1, c2 = st.columns([4, 1])
        c1.write(f"**{f['name']}** – {f['portion']} · {f['kcal']:.0f} kcal")
        if c2.button("🗑️", key=f"delfood_{i}"):
            data["custom_foods"].pop(i)
            save()
            st.rerun()

# ------------------------------------------------------------------ Profile
with tab_profile:
    st.subheader("Your profile")
    age = st.number_input("Age (years)", 1, 100, int(profile.get("age", 25)))
    sexes = ["Female", "Male"]
    sex = st.radio("Sex", sexes, index=sexes.index(profile.get("sex", "Female")), horizontal=True)
    pregnant = False
    if sex == "Female":
        pregnant = st.checkbox("I am pregnant or breastfeeding", value=profile.get("pregnant", False))

    saved_cm = float(profile.get("height", 160))
    unit = st.radio("Height unit", ["cm", "ft / in"], horizontal=True)
    if unit == "cm":
        height = st.number_input("Height (cm)", 100.0, 250.0, saved_cm, step=1.0)
    else:
        total_in = saved_cm / 2.54
        f_col, i_col = st.columns(2)
        feet = f_col.number_input("Feet", 3, 8, int(total_in // 12))
        inches = i_col.number_input("Inches", 0.0, 11.9, min(round(total_in % 12, 1), 11.9), step=0.5)
        height = (feet * 12 + inches) * 2.54

    weight = st.number_input("Weight (kg)", 25.0, 300.0, float(profile.get("weight", 60.0)), step=0.5)
    acts = list(ACTIVITY)
    activity = st.selectbox("Activity level", acts, index=acts.index(profile.get("activity", acts[0])))
    goals = list(GOALS)
    goal = st.selectbox("Goal", goals, index=goals.index(profile.get("goal", goals[0])))

    if st.button("💾 Save profile"):
        data["profile"] = {"age": age, "sex": sex, "pregnant": pregnant, "height": round(height, 1),
                           "weight": weight, "activity": activity, "goal": goal}
        save()
        if restricted(data["profile"]):
            flash("Profile saved. Calorie targets are not provided for people under 18 or during "
                  "pregnancy or breastfeeding. Please speak with a registered dietitian or doctor.")
        else:
            flash("Profile saved ✅")
        st.rerun()

    target = get_target(profile)
    if target:
        st.subheader("How your target is calculated")
        show_calculation(profile, target)

# ------------------------------------------------------------------ Backup
with tab_backup:
    st.subheader("Backup and restore")
    st.caption("Your data is saved in a file on the server. On Streamlit Cloud, that file can be "
               "reset when the app restarts or is redeployed, so download a backup now and then.")
    st.download_button("⬇️ Download my data", json.dumps(data, indent=2),
                       file_name=f"calorie_tracker_{user}.json", mime="application/json")
    upload = st.file_uploader("Restore from a backup file", type="json")
    if upload and st.button("♻️ Restore this backup"):
        try:
            restored = json.load(upload)
            if not {"profile", "custom_foods", "log"} <= set(restored):
                raise ValueError("missing keys")
            st.session_state.data = restored
            save()
            flash("Backup restored ✅")
            st.rerun()
        except Exception:
            st.error("That does not look like a valid backup file.")

st.caption("General information only, not medical advice. Food values are averages and will "
           "vary with your recipe.")
