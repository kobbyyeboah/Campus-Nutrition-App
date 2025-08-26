# Campus Nutrition Planner

A Streamlit app that builds balanced, cuisine-aware weekly plans for busy students. 
Personalized by age/sex/height/weight/activity/goal, cuisine preferences (mix & match), diet presets (Vegetarian/Vegan/Halal/Kosher), and meal slots.

> **Live demo (after you deploy):** https://YOUR-APP-NAME-YOUR-USER.streamlit.app

---

## ✨ Features
- Evidence-based calorie target (Mifflin–St Jeor) and macro goals
- Mix cuisines freely or **evenly rotate per meal type** (e.g., West African → American → Brazilian → …)
- **No dish repeats** more than 2× in 14 days (configurable in code)
- Large starter dataset (**~875 meals**) with calories/macros & diet tags
- CSV export for your plan

---

## 🧪 Run locally

**Option A – Conda**
```bash
conda create -n campus-nutrition python=3.11 -y
conda activate campus-nutrition
pip install -r requirements.txt
python -m streamlit run app.py
```

**Option B – venv**
```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m streamlit run app.py
```

---

## ☁️ Deploy on Streamlit Community Cloud (recommended)
1. Push these files to a new **public GitHub repo** (e.g., `campus-nutrition-app`).  
   Required files: `app.py`, `requirements.txt`, `meals_large.csv` (and `meals.csv`), `README.md`.
2. Go to **https://streamlit.io → Community Cloud → Deploy an app**.
3. Select your repo/branch. Set **Main file path** to `app.py` → **Deploy**.
4. Share your app URL (looks like `https://your-app-name-your-user.streamlit.app`).

> Tip: Whenever you push code to the repo, click **Manage app → Rerun** to redeploy.

---

## 📂 Repo structure
```
.
├── app.py
├── meals_large.csv      # ~875 meals (auto-loaded if present)
├── meals.csv            # smaller curated set
├── requirements.txt
└── README.md
```

---

## 🔒 Notes
- Halal/Kosher tags are **ingredient-level guidance**, not certification of preparation or supervision.
- This app is **educational** and not medical advice.

---

## 📝 License
MIT © 2025
