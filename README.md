# WikiFakeFact: AI-Powered Quiz Game

WikiFakeFact is an AI-powered quiz game designed to test players' knowledge with a mix of real and fake facts. The game features multiple difficulty levels, multilingual support, and an AI-powered insights dashboard.

## Features

*   **AI-Powered Quiz Generation**: Utilizes OpenAI's GPT models to generate quizzes with structured outputs.
*   **RAG Fallback**: When Wikipedia is unavailable, a Retrieval-Augmented Generation (RAG) search over a saved copy of every topic's article (LangChain text splitting, OpenAI `text-embedding-3-small` embeddings stored in the database) picks the passages the quiz is built from.
*   **Multilingual Support**: Quizzes available in English, Spanish, French, German, Italian, Portuguese and Arabic (with a right-to-left layout).
*   **Difficulty Levels**: Caters to audiences from Ages 7-99.
*   **My Progress Dashboard**: Provides AI-powered insights into player performance.
*   **Players Directory**: Public profiles for players with their photo, favorite topic, stats and badges. Players can upload a photo, pick a favorite topic and change their name from the Profile and account page.
*   **Knowledge Base**: A saved copy of the Wikipedia article for each of the 140 built-in topics across seven categories: Sports, Animals, Countries, Fruits, Planets/Space, Technologies, Musical Instruments.

## Project Structure

```
WikiFakeFacts/
├── app.py                  # Flask application: routes, accounts, admin commands
├── serve.py                # Production server (waitress)
├── data.py                 # AI quiz generation and analysis, Wikipedia / knowledge-base lookup
├── badges.py               # Badge rules and daily streaks
├── translations.py         # UI translation helpers; catalogs in locales/
├── models.py               # SQLAlchemy models
├── migrations/             # Database migrations (Flask-Migrate / Alembic)
├── templates/              # HTML templates
├── public/static/          # CSS and JavaScript (served by Vercel's CDN)
├── locales/                # Translations (es, fr, de, it, pt, ar)
├── tests/                  # pytest suite
├── knowledge_base.json     # Saved Wikipedia article per built-in topic, for the fallback
├── build_knowledge_base.py # Refreshes knowledge_base.json from Wikipedia
├── rag_indexer.py          # Embeds the saved articles into the knowledge_chunk table for the RAG search
├── requirements.txt        # Pinned app dependencies
└── requirements-dev.txt    # + test tools
```

## Setup and Installation

### 1. Clone the Repository

```bash
git clone https://github.com/MohammedAttar002997/WikiFakeFacts.git
cd WikiFakeFacts
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # macOS / Linux
```

### 3. Install Dependencies

Versions are pinned so every install gets the same, tested set:

```bash
pip install -r requirements.txt       # to run the app
pip install -r requirements-dev.txt   # to also run the tests
```

On Windows, if starting the app fails with *"An Application Control policy has blocked this file"*, see [Troubleshooting](#troubleshooting).

### 4. Configure the Environment

Create a `.env` file next to `app.py`:

```
OPENAI_API_KEY="your_openai_api_key_here"
SECRET_KEY="a long random string"   # signs login cookies; generate one with: python -c "import secrets; print(secrets.token_hex(32))"
FLASK_DEBUG=1                       # development only: auto-reload and in-browser debugger
# Optional: a custom OpenAI base URL
# OPENAI_BASE_URL="https://api.openai.com/v1"
# Optional: who can make custom quizzes: soon (default, "coming soon" page), plus (Plus players) or open (everyone)
# CUSTOM_QUIZ="open"
# Optional: which OpenAI models to use (these are the defaults)
# OPENAI_QUIZ_MODEL="gpt-6-luna"
# OPENAI_ANALYSIS_MODEL="gpt-6-luna"
# OPENAI_CHAT_MODEL="gpt-6-luna"
# OPENAI_EMBEDDING_MODEL="text-embedding-3-small"
```

### 5. Optional: Index the Knowledge Base

When Wikipedia is unavailable, quizzes for the built-in topics use the saved article in `knowledge_base.json`. To have the RAG search pick the most relevant passages instead of sending the whole article, embed the articles once (a few cents of OpenAI usage):

```bash
python rag_indexer.py                # your local database
python rag_indexer.py --production   # the hosted database (after vercel env pull, see below)
```

Run it again after changing `OPENAI_EMBEDDING_MODEL`. To refresh the saved articles themselves (for example after changing the topic list), run `python build_knowledge_base.py` first. Topics without a saved article, like custom quizzes, fall back to the AI model's own knowledge.

### 6. Run the Flask Application

```bash
python app.py
```

The application should now be running at `http://127.0.0.1:5003/`. On startup it creates `quiz.sqlite` if needed and applies any pending database migrations. Set `FLASK_DEBUG=1` in `.env` while developing to get auto-reload and the in-browser debugger.

## Running it for other people

`python app.py` uses Flask's development server. To let others play, use the production server instead:

```bash
python serve.py                # http://127.0.0.1:8000
```

- Set `HOST=0.0.0.0` to accept connections from other machines and `PORT` to change the port.
- It won't start without a real `SECRET_KEY` or with `FLASK_DEBUG=1`, since either would let people take over accounts or run code on the server.
- If the site is served over HTTPS, also set `SESSION_COOKIE_SECURE=1`.
- To show a "Support this project" link in the footer, set `DONATION_URL` to your donation page (Ko-fi, Buy Me a Coffee, ...). It must start with `https://`; without it there's no link.

### On Vercel

Vercel runs `app.py` as a serverless function. Its disk isn't kept between requests, so the app needs a hosted Postgres database instead of `quiz.sqlite`.

1. Add Neon Postgres to the project from the Vercel Marketplace (Storage tab); it sets `DATABASE_URL`.
2. In the project's environment variables, set `SECRET_KEY` (the app refuses to start on Vercel without it), `OPENAI_API_KEY` and `SESSION_COOKIE_SECURE=1`.
3. Apply the migrations from your machine (with `requirements-dev.txt` installed). Migrations don't run on Vercel:

   ```bash
   vercel env pull .env.production.local --environment=production
   python migrate_production.py
   ```

   It never prints the database password. On Windows, if Smart App Control blocks psycopg, it uses the pure-Python pg8000 driver instead.

4. Optional, so most games start at once instead of waiting for the AI: set `CRON_SECRET` to a long random value (for example the output of `python -c "import secrets; print(secrets.token_urlsafe(32))"`) in Vercel's environment variables **and** as a repository secret in GitHub (Settings → Secrets and variables → Actions). Vercel then calls `/cron/refill` once a day and the `Refill ready quizzes` workflow every 30 minutes; each call makes a few quizzes of the kinds players asked for in the last 7 days (at most 20 a day, see `ready_pool.py`). Without the secret, nothing is made ahead and every quiz is generated when it's started.
   Vercel also calls `/cron/daily-case` every 6 hours with the same secret: it writes the daily case (`/case`) for today and the next two days. Without the secret that page says the case isn't ready.
5. Optional, for daily-challenge reminders (push notifications): run `python make_vapid_keys.py` once and put the two lines it prints, `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY`, in Vercel's environment variables. Keep them: a new pair silences every existing subscription. `CRON_SECRET` (step 4) is needed too: Vercel calls `/cron/daily-reminder` at 16:00 UTC, and players who switched reminders on and haven't played that day get one notification. Without the keys the daily page doesn't offer reminders.
6. The project is connected to GitHub, so every merge to `main` deploys to production and every pushed branch gets a preview. `.vercelignore` keeps your local database, uploads and `.env` out of deployments.

When a pull request adds a migration, run `python migrate_production.py` from that branch **before** merging it, so the database is ready when the new code goes live. The pull request's **Migration applied** check enforces this: it asks the live site's `/health` which migration the database is at and stays red until it's the branch's newest one (re-run it after migrating). If one slips through anyway, `/admin` shows a red banner. Keep migrations additive (new tables or nullable columns), so the code that's live in the meantime keeps working.

**Preview deployments and the database.** Out of the box, the Neon integration gives preview deployments the production database, so testing a pull request reads and writes real players' data. To give each preview its own copy, open the project's **Storage** tab in Vercel, select the Neon database, and connect the project again with **Create database branch for deployment** ticked for **Preview** only (never Production). Each branch is copied from production when the preview is created, so migrations already applied there are included. Branches are removed with their deployments under Vercel's retention policy, so delete old ones in the Neon console if you reach the free plan's branch limit.

**Errors on the live site.** Vercel's Hobby plan keeps runtime logs for only 30 minutes, so the app also saves its newest 500 unexpected errors (failed quiz creation, AI analysis or help chat, and server errors) in the `error_log` table: the time, page, error and traceback, but nothing about the player. To read them:

```bash
vercel env pull .env.production.local --environment=production
python production_errors.py              # the newest 20
python production_errors.py -n 50 --full # more, with tracebacks
```

Locally, `flask --app app errors` shows the same for your own database.

## Database migrations

The schema is managed with [Flask-Migrate](https://flask-migrate.readthedocs.io/) (Alembic); migration scripts live in `migrations/versions/`.

- **Applying migrations** happens automatically when you start the app with `python app.py`. To apply them by hand: `flask --app app db upgrade`.
- **Changing the schema:** edit the models in `models.py`, then generate a migration and review it before committing:

  ```bash
  flask --app app db migrate -m "describe the change"
  ```

- **Checking** that the database matches the models: `flask --app app db check`.

Databases created before migrations were added are detected on startup, brought up to the baseline schema, and stamped, so existing data is kept.

Set `DATABASE_URL` to use a different database (for example `sqlite:///other.sqlite`); it defaults to `quiz.sqlite` next to `app.py`.

## Player accounts

Players sign in with a name and a 4-digit PIN. On the **Account** page (linked from the home page and My Progress) they can change their PIN or delete their account, which removes their scores, quizzes, uploads, badges, saved analysis and help chat.

For whoever runs the game:

```bash
flask --app app reset-pin "Phoenix"              # sets and prints a random new PIN
flask --app app reset-pin "Phoenix" --pin 1234   # or a PIN you choose
flask --app app delete-player "Phoenix"          # removes the player and all their data
```

## Running the tests

```bash
python -m pytest            # everything (about 10 seconds)
python -m pytest -m "not slow"   # skip the migration tests, which start the app in a subprocess
```

The tests use a throwaway database and stub every OpenAI, Wikipedia and web request, so they're free and run offline.

GitHub Actions runs the suite on every push and pull request (`.github/workflows/tests.yml`).

## Translations

The interface is available in English, Spanish, French, German, Italian, Portuguese and Arabic (shown right to left); players switch with the language menu in the navbar (it also sets the default quiz language).

- Write UI text in English and wrap it: `{{ _('Play now') }}` in templates, `_("…")` in `app.py`. Use `{{ _n('{n} game', '{n} games', count) }}` for plurals and `.format(name=…)` for values.
- Translations live in `locales/<lang>.json`, keyed by the English text. Missing strings fall back to English.
- Run `python translations.py` to list strings that still need translating. Translations must not contain HTML or ASCII double quotes; `tests/test_i18n.py` checks this and that every string is translated.

## Troubleshooting

**Windows: "DLL load failed … An Application Control policy has blocked this file" when starting the app.**
Smart App Control blocks SQLAlchemy's optional compiled speed-ups. Reinstall SQLAlchemy without them (it then uses its pure-Python code, which is plenty fast for this app). In PowerShell:

```powershell
$env:DISABLE_SQLALCHEMY_CEXT = "1"
pip install --force-reinstall --no-deps --no-binary sqlalchemy sqlalchemy==2.1.5
```

Run this again after anything reinstalls or upgrades SQLAlchemy.

## Usage

Navigate to the application in your web browser, select a category, difficulty, and language to start playing. Explore the 'My Progress' dashboard for AI-powered insights into your quiz performance.
