import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import random
from itertools import cycle
from collections import defaultdict
from math import floor

st.set_page_config(page_title="Campus Nutrition Planner", page_icon="🥗", layout="wide")

# -------------------- Styles --------------------
st.markdown(
    """
    <style>
    .big-metric {font-size: 1.4rem; font-weight: 600; margin-top: 0.25rem;}
    .subtle {color: #666; font-size: 0.9rem;}
    .card {padding: 1rem; border-radius: 1rem; border: 1px solid #eee; background: #fafafa; margin-bottom: 1rem;}
    </style>
    """,
    unsafe_allow_html=True
)

# -------------------- Data --------------------
@st.cache_data
def load_meals():
    import os
    path = "meals_large.csv" if os.path.exists("meals_large.csv") else "meals.csv"
    df = pd.read_csv(path)
    df["cuisine_tag"] = df["cuisine"]
    return df

meals_df = load_meals()

ALL_CUISINES = sorted(meals_df["cuisine"].unique().tolist())
ALL_MEAL_TYPES = ["breakfast", "brunch", "lunch", "dinner", "snack"]

# -------------------- Helpers --------------------
def kg_lb_convert(weight, unit):
    return weight if unit == "kg" else weight * 0.45359237

def to_cm(height, unit):
    if unit == "cm":
        return float(height)
    if unit == "in":
        return float(height) * 2.54
    if unit == "m":
        return float(height) * 100
    return float(height)

def calc_bmr(sex, weight_kg, height_cm, age):
    # Mifflin–St Jeor
    if sex == "Male":
        return 10*weight_kg + 6.25*height_cm - 5*age + 5
    else:
        return 10*weight_kg + 6.25*height_cm - 5*age - 161

ACTIVITY_FACTORS = {
    "Sedentary (office/desk)": 1.2,
    "Lightly Active (1–3x/wk)": 1.375,
    "Moderately Active (3–5x/wk)": 1.55,
    "Very Active (6–7x/wk)": 1.725,
}

GOAL_CAL_ADJ = {
    "Lose (gentle)": -250,
    "Lose (moderate)": -400,
    "Maintain": 0,
    "Gain (gentle)": 200,
    "Gain (moderate)": 350,
}

def macro_targets(weight_kg, daily_cal, goal):
    # Protein g/kg by goal
    if "Lose" in goal:
        prot_g = 1.6 * weight_kg
        fat_frac = 0.30
    elif "Gain" in goal:
        prot_g = 1.8 * weight_kg
        fat_frac = 0.30
    else:
        prot_g = 1.4 * weight_kg
        fat_frac = 0.28
    prot_cal = prot_g * 4
    fat_cal = daily_cal * fat_frac
    carb_cal = max(daily_cal - prot_cal - fat_cal, 0)
    carbs_g = carb_cal / 4
    fat_g = fat_cal / 9
    return round(prot_g), round(carbs_g), round(fat_g)

def meal_slot_fractions(include_breakfast, include_brunch, include_lunch, include_dinner, include_snack):
    slots = []
    if include_breakfast: slots.append(("breakfast", 0.25))
    if include_brunch:    slots.append(("brunch",    0.30))
    if include_lunch:     slots.append(("lunch",     0.30))
    if include_dinner:    slots.append(("dinner",    0.30))
    if include_snack:     slots.append(("snack",     0.15))
    total = sum(frac for _, frac in slots)
    if total == 0:
        return []
    slots = [(name, frac/total) for name, frac in slots]
    return slots


def choose_meal(df, meal_type, cuisines, cal_target, tol=0.20, used_ids=None, dietary_filter=None):
    d = df[df["meal_type"] == meal_type].copy()

    # Cuisine filter (fallback to all if empty)
    if cuisines:
        d_c = d[d["cuisine"].isin(cuisines)]
        if not d_c.empty:
            d = d_c

    # Diet filters (tags must include all selected)
    if dietary_filter:
        d_f = d.copy()
        for tag in dietary_filter:
            d_f = d_f[d_f["dietary_tags"].str.contains(tag, case=False, na=False)]
            if d_f.empty:
                break
        if not d_f.empty:
            d = d_f

    # Avoid recently used meals (fallback to original if it wipes out all rows)
    if used_ids is not None and not d.empty:
        d2 = d[~d["meal_id"].isin(used_ids)]
        if not d2.empty:
            d = d2

    if d.empty:
        return None

    # Pick item within tolerance closest to target kcal
    lower = cal_target * (1 - tol)
    upper = cal_target * (1 + tol)
    within = d[(d["calories"] >= lower) & (d["calories"] <= upper)]
    pick_pool = within if not within.empty else d
    pick_pool = pick_pool.iloc[(pick_pool["calories"] - cal_target).abs().argsort()]
    return pick_pool.iloc[0]


# -------------------- Sidebar (Inputs) --------------------
with st.sidebar:
    st.header("Your Profile")
    col1, col2 = st.columns(2)
    age = col1.number_input("Age", min_value=16, max_value=80, value=22, step=1)
    sex = col2.selectbox("Sex", ["Male", "Female"])

    col3, col4 = st.columns(2)
    w_unit = col3.selectbox("Weight Unit", ["kg","lb"], index=1)
    weight = col4.number_input(f"Weight ({w_unit})", min_value=35.0, max_value=400.0, value=160.0, step=0.5)

    col5, col6 = st.columns(2)
    h_unit = col5.selectbox("Height Unit", ["cm","in","m"], index=1)
    height = col6.number_input(
        f"Height ({h_unit})",
        min_value=1.2 if h_unit=="m" else (120.0 if h_unit=="cm" else 48.0),
        max_value=2.2 if h_unit=="m" else (220.0 if h_unit=="cm" else 86.0),
        value=1.75 if h_unit=="m" else (170.0 if h_unit=="cm" else 70.0),
        step=0.01 if h_unit=="m" else 0.5
    )

    activity = st.selectbox("Activity Level", list(ACTIVITY_FACTORS.keys()), index=1)
    goal = st.selectbox("Goal", list(GOAL_CAL_ADJ.keys()), index=1)

    st.header("Plan Settings")
    days = st.slider("Plan Length (days)", 3, 14, 7, step=1)
    # Cuisines: dynamic defaults + Select All
    ALL_CUISINES = sorted(meals_df["cuisine"].dropna().unique().tolist())
    desired_defaults = ["American","African","Japanese","Brazilian","French"]
    fallback_defaults = [c for c in desired_defaults if c in ALL_CUISINES]
    if not fallback_defaults:
        fallback_defaults = ALL_CUISINES[:5] if ALL_CUISINES else []
    select_all = st.checkbox("Select all cuisines", value=False)
    default_pick = ALL_CUISINES if select_all else fallback_defaults
    cuisines = st.multiselect("Cuisine Preferences (choose 1+)", ALL_CUISINES, default=default_pick)
    if not cuisines:
        cuisines = fallback_defaults
    st.caption("Tip: Choose a single cuisine for a themed week, e.g., only Brazilian.")

    mix_mode = st.selectbox(
        "Cuisine mixing mode",
        ["Allow any mix (default)", "Even mix across selected cuisines", "Random mix each meal"],
        index=0,
        help="Control how meals are pulled from your selected cuisines: free mix, even rotation, or random per meal."
    )


    st.subheader("Meal Slots")
    c1, c2, c3 = st.columns(3)
    include_breakfast = c1.checkbox("Breakfast", value=True)
    include_brunch = c1.checkbox("Brunch", value=False)
    include_lunch = c2.checkbox("Lunch", value=True)
    include_dinner = c2.checkbox("Dinner", value=True)
    include_snack = c3.checkbox("Snack", value=True)

    st.subheader("Diet Preset (hard filter)")
    preset = st.selectbox("Diet Preset", ["None","Vegetarian","Vegan","Halal","Kosher"], index=0,
                          help="Applies a strict filter so that all meals match this preset. You can still add extra filters below.")
    st.subheader("Extra Filters (optional)")
    dietary_filter = st.multiselect("Apply all selected filters", ["vegetarian","vegan","halal","kosher","gluten-free"])
    preset_map = {"Vegetarian": ["vegetarian"], "Vegan": ["vegan"], "Halal": ["halal"], "Kosher": ["kosher"]}
    if preset != "None":
        dietary_filter = sorted(list(set((dietary_filter or []) + preset_map[preset])))
# -------------------- Compute Targets --------------------
def compute_bmi(weight_kg, height_cm):
    return weight_kg / ((height_cm/100)**2)

def compute_targets(age, sex, weight, weight_unit, height, height_unit, activity, goal):
    weight_kg = weight if weight_unit == "kg" else weight * 0.45359237
    height_cm = to_cm(height, height_unit)
    bmr = calc_bmr(sex, weight_kg, height_cm, age)
    tdee = bmr * ACTIVITY_FACTORS[activity]
    daily_target = max(1200, floor(tdee + GOAL_CAL_ADJ[goal]))
    prot_g, carbs_g, fat_g = macro_targets(weight_kg, daily_target, goal)
    return weight_kg, height_cm, bmr, tdee, daily_target, prot_g, carbs_g, fat_g

weight_kg, height_cm, bmr, tdee, daily_target, prot_g, carbs_g, fat_g = compute_targets(
    age, sex, weight, w_unit, height, h_unit, activity, goal
)
bmi = compute_bmi(weight_kg, height_cm)

st.title("🥗 Campus Nutrition Planner")
st.write("Build a balanced, cuisine‑aware weekly plan that fits your schedule and goals.")

# Metrics
cA, cB, cC, cD = st.columns(4)
cA.markdown("**Daily Calorie Target**")
cA.markdown(f"<div class='big-metric'>{daily_target} kcal</div>", unsafe_allow_html=True)

cB.markdown("**Macros (g / day)**")
cB.markdown(f"<div class='big-metric'>Protein {prot_g} • Carbs {carbs_g} • Fat {fat_g}</div>", unsafe_allow_html=True)

cC.markdown("**BMI**")
cC.markdown(f"<div class='big-metric'>{bmi:.1f}</div>", unsafe_allow_html=True)
cC.caption("FYI only—not a diagnosis.")

cD.markdown("**TDEE (est.)**")
cD.markdown(f"<div class='big-metric'>{int(tdee)} kcal</div>", unsafe_allow_html=True)
cD.caption("Based on activity.")

# Info box about data ethics
with st.expander("About personal data & safety"):
    st.markdown("\n> **Note:** Halal/Kosher tags indicate ingredient-level suitability but **do not certify preparation**, cross-contact, or supervision. Students with strict dietary laws should verify with vendors or use certified products.\n")
    
    st.markdown("""
    - We use **age, sex, height, weight, activity** to estimate calorie needs with the Mifflin–St Jeor equation.
    - **Race/ethnicity is not used**—it isn't needed for calorie targets. Choose cuisines by preference only.
    - If you have medical conditions (e.g., diabetes), talk to a clinician before making dietary changes.
    """)

def build_plan(df, days, cuisines, daily_cal, slot_fracs, dietary_filter, variety_window=6, mix_mode='Allow any mix (default)', max_repeats=2):
    """
    Variety-first planner:
      - Per-meal-type rotation for "Even mix" mode
      - Random mix mode
      - Hard cap on repeats per meal_id
      - Rolling recent window to avoid back-to-back repeats
    """
    from itertools import cycle
    from collections import defaultdict
    import random

    plan_rows = []
    recent_ids = []
    counts = defaultdict(int)

    # Per-slot rotators if needed
    slot_rotators = {slot: cycle(cuisines)} if (cuisines and mix_mode == 'Even mix across selected cuisines') else {}

    for day in range(1, days + 1):
        for slot, frac in slot_fracs:
            cal_target = daily_cal * frac

            # Decide cuisine(s) for this meal
            if mix_mode == 'Even mix across selected cuisines' and cuisines:
                rot = slot_rotators.get(slot)
                if rot is None:
                    rot = cycle(cuisines)
                    slot_rotators[slot] = rot
                chosen_cuisines = [next(rot)]
            elif mix_mode == 'Random mix each meal' and cuisines:
                chosen_cuisines = [random.choice(cuisines)]
            else:
                chosen_cuisines = cuisines

            # Try to pick a meal under constraints
            attempts = 0
            candidate = None
            while attempts < 20:
                banned_ids = {mid for mid, cnt in counts.items() if cnt >= max_repeats}
                combined_used = list(set(recent_ids) | banned_ids)
                candidate = choose_meal(df, slot, chosen_cuisines, cal_target, used_ids=combined_used, dietary_filter=dietary_filter)
                if candidate is None:
                    break
                cid = candidate["meal_id"]
                if counts[cid] < max_repeats:
                    break  # acceptable candidate
                candidate = None
                attempts += 1

            # Fallback: broaden cuisine if none found
            if candidate is None:
                broader = cuisines if chosen_cuisines != cuisines else df["cuisine"].dropna().unique().tolist()
                banned_ids = {mid for mid, cnt in counts.items() if cnt >= max_repeats}
                combined_used = list(set(recent_ids) | banned_ids)
                candidate = choose_meal(df, slot, broader, cal_target, used_ids=combined_used, dietary_filter=dietary_filter)
                if candidate is None:
                    # As a last resort, allow any meal of this slot ignoring used_ids (still respects max_repeats)
                    pool = df[df["meal_type"] == slot]
                    pool = pool.sort_values(by="calories", key=lambda s: (s - cal_target).abs())
                    for _, row in pool.iterrows():
                        if counts[row["meal_id"]] < max_repeats:
                            candidate = row
                            break
                    if candidate is None:
                        # Give up on this slot gracefully
                        continue

            plan_rows.append({
                "day": day,
                "meal_type": slot,
                "meal_id": candidate["meal_id"],
                "meal": candidate["name"],
                "cuisine": candidate["cuisine"],
                "calories": int(candidate["calories"]),
                "protein_g": int(candidate["protein_g"]),
                "carbs_g": int(candidate["carbs_g"]),
                "fat_g": int(candidate["fat_g"]),
                "tags": candidate["dietary_tags"],
            })

            cid = candidate["meal_id"]
            counts[cid] += 1
            recent_ids.append(cid)
            if len(recent_ids) > variety_window:
                recent_ids.pop(0)

    return pd.DataFrame(plan_rows)


# -------------------- Build Plan --------------------
slots = meal_slot_fractions(include_breakfast, include_brunch, include_lunch, include_dinner, include_snack)
if not slots:
    st.warning("Please select at least one meal slot.")
    st.stop()

plan_df = build_plan(meals_df, days, cuisines, daily_target, slots, dietary_filter, mix_mode=mix_mode)

if plan_df.empty:
    st.error("No meals matched your filters. Try removing some filters or adding cuisines.")
    st.stop()

# Daily totals
totals = plan_df.groupby("day")[["calories","protein_g","carbs_g","fat_g"]].sum().reset_index()

# -------------------- Charts --------------------
st.subheader("Weekly Overview")
if not totals.empty:
    fig1, ax1 = plt.subplots()
    ax1.plot(totals["day"], totals["calories"], marker="o")
    ax1.axhline(daily_target, linestyle="--")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Calories")
    ax1.set_title("Daily Calories vs Target")
    st.pyplot(fig1)

    fig2, ax2 = plt.subplots()
    ax2.plot(totals["day"], totals["protein_g"], marker="o", label="Protein (g)")
    ax2.plot(totals["day"], totals["carbs_g"], marker="o", label="Carbs (g)")
    ax2.plot(totals["day"], totals["fat_g"], marker="o", label="Fat (g)")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Grams")
    ax2.set_title("Daily Macros")
    ax2.legend()
    st.pyplot(fig2)
else:
    st.info("No meals to chart yet—adjust filters or add cuisines.")

# -------------------- Plan Table --------------------
st.subheader("Your Plan")
st.dataframe(plan_df, use_container_width=True)

# -------------------- Downloads --------------------
csv = plan_df.to_csv(index=False).encode("utf-8")
st.download_button("Download Plan as CSV", csv, file_name="nutrition_plan.csv", mime="text/csv")

st.markdown("---")
st.caption("This is an educational tool and not a substitute for professional medical advice.")

