# DEVLOG

## 2026-12-02
- Chose stack: Python 3.12, Django 5.2 LTS, MySQL 8.4 (already installed locally), Bootstrap + Chart.js.
- Repo connected to GitHub; README and system diagram published.
- Project files live on drive D (drive C is nearly full).
- Added .gitignore, .env.example and docs skeleton (M0).
- M1 (in progress, not committed): settings read from .env (empty DB_NAME -> SQLite preview, else MySQL), BodyProfile model, `services/nutrition.py` (BMR, TDEE, targets in Decimal), register/login/logout, profile form, dashboard, 14 unit tests.
- Decision (user request): removed register/login/logout screens; `LocalUserMiddleware` signs every visitor in as the built-in `local` user so queries still filter by user. Background changed to warm cream (#fbefdc). F1 (accounts) is therefore deferred; it can be restored later.
- UI redesign (user-approved): brown navbar on warm cream background, Manrope font, rounded cards with icons, macro share bars; site name shown in navbar; local hostname `nutrition-recovery-baodd-bk.test` allowed (needs a hosts-file entry on the dev machine).
- M2 (in progress): added `Food`/`FoodUnit` models, `scripts/build_food_csv.py` (filters USDA SR Legacy to 306 everyday ingredients, 775 units; all numbers copied from USDA), `import_foods` command (idempotent), food list/detail pages, 11 new tests. Added Vietnamese ingredient names (`data/food_names_vi.csv`, project translation) with accent-insensitive search; users enter ingredients, not dishes (dishes like thịt kho tàu are out of scope for the USDA data). Known gap: rau muống is not in SR Legacy. License checked on fdc.nal.usda.gov (CC0 1.0, attribution requested). README section 5 documents source, license, edits and verification. Importing into MySQL waits for the DB password in `.env`.
- Decision: scope follows the project requirements (exercise log, monthly view, Vietnamese dishes are extensions); README to be aligned later.
- Data: USDA SR Legacy CSV kept outside the repo (not committed).
