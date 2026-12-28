# AquaVista Water Park -- Booking Website

A water-park and marine-life website built with **Flask + PostgreSQL**,
bilingual (Arabic/English) front end, and an admin dashboard. Ticket
prices, discount rules, attractions, events, and marine-life content are
managed from the database so they can be updated without touching code.
There is no online payment: bookings are confirmed on the site and paid
at the park entrance.

## Tech stack

- **Backend:** Flask (Python), plain `psycopg2` SQL -- no ORM, so every
  query is easy to read and explain.
- **Database:** PostgreSQL.
- **Frontend:** server-rendered Jinja templates, vanilla CSS and JS
  (no build step, no frontend framework). Bilingual UI via a static
  JS dictionary (`static/js/translations.js`), no external translation API.
- **Email:** Gmail SMTP for booking confirmation emails.
- **Charts:** [Chart.js](https://www.chartjs.org/) v4, loaded from the
  `jsdelivr` CDN only on `/admin/dashboard`
  (`https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js`).
  If that CDN is unreachable (offline environment), the dashboard's
  KPI cards, bookings table, and reports still work normally -- the
  charts script checks `window.Chart` and simply skips itself instead
  of throwing an error.
- **Images:** photos live under `static/images/` locally. The binary
  photo files are not included in this GitHub repository (to keep it
  lightweight); only the SVG fallbacks are committed. Add your own
  images under `static/images/` (hero, attractions, gallery, marine,
  about) or the site will use the fallback visuals.

## Project structure

```
AquaVista/
├── app.py                  # Routes, validation, booking + email logic
├── auth.py                 # Admin login helpers (password hashing)
├── database.py             # All SQL lives here
├── database/database.sql   # Schema + seed data (set your own admin hash)
├── static/
│   ├── css/style.css       # Site-wide styles + design tokens
│   ├── css/admin.css       # Admin dashboard styles
│   ├── js/main.js          # Nav, modals, lightbox, reveal animations, admin search/filter
│   ├── js/booking.js       # Booking form client-side validation + UX
│   ├── js/translations.js  # AR/EN dictionary + language switching
│   └── images/             # Locally generated placeholder visuals
└── templates/              # Jinja templates (one per page)
```

## Setup

1. **Create a virtual environment and install dependencies**
   ```bash
   python -m venv venv
   source venv/bin/activate   # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Create the database**
   ```bash
   createdb aquavista_db
   psql -d aquavista_db -f database/database.sql
   ```

3. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```
   Then edit `.env` and fill in:
   - `DB_*` -- your local PostgreSQL credentials.
   - `SMTP_EMAIL` / `SMTP_PASSWORD` -- a Gmail address and an
     [App Password](https://support.google.com/accounts/answer/185833)
     (not your normal Gmail password).
   - `SECRET_KEY` -- **required**, the app refuses to start without it.
     Generate one with:
     ```bash
     python -c "import secrets; print(secrets.token_hex(32))"
     ```

4. **Run the app**
   ```bash
   python app.py
   ```
   Visit `http://localhost:5000`.

## Admin dashboard

- URL: `/admin/login`
- No demo credentials are published with this repository. Before first
  use, create your own admin account by generating a Werkzeug password
  hash and putting it in `database/database.sql` in place of
  `REPLACE_WITH_YOUR_OWN_WERKZEUG_HASH`:

```bash
python -c "from werkzeug.security import generate_password_hash as g; print(g('your-own-password', method='pbkdf2:sha256'))"
```

Then run the schema script (step 2 above). If the `admin` row already
exists in your database, update its `password` column with your new
hash instead. Never commit a real password or hash you actually use.

## Notable behavior

- **Booking codes** look like `AQV-20260905-0001` (date + a running
  count for that day). Codes are enforced unique by the database; on
  the very rare chance of a collision the server transparently
  generates a fresh code and retries (see `save_booking_with_retry`
  in `app.py`).
- **Visit dates** are validated on the server (never trust the
  browser alone) -- a past date is always rejected, even if a request
  bypasses the HTML date picker.
- **CSV export** (`/admin/export`, login required) streams directly
  from PostgreSQL, so it always reflects the current database state.
- **Bilingual UI**: click the language switch in the navbar. The
  chosen language is remembered in `localStorage`.
- **Themes**: a theme switcher (dropdown) sits next to the language
  switch on every page, public and admin. Three themes are available
  -- **Aqua** (default), **Ocean Midnight** (dark), and **Coral
  Breeze** (warm) -- implemented purely with CSS custom properties in
  `static/css/style.css` (`:root[data-theme="..."]` blocks) and
  applied/remembered client-side via `localStorage` in
  `static/js/main.js` (`initTheme`/`applyTheme`). Themes never change
  any data, only presentation.
- **Editing a booking** (`/booking/<code>/edit`): a visitor first looks
  up their booking (`/booking/lookup`) and clicks "Edit Booking". The
  booking code alone is not enough to open the edit form -- the
  visitor must also enter the email address used at booking time.
  That email is re-checked against the database again on the final
  save step (not just trusted from a hidden field), and bookings with
  status `cancelled` or `completed` cannot be edited. Editing
  recalculates the price server-side from the (possibly new) ticket
  type and quantity, exactly like a new booking.

## What's intentionally out of scope

A few things are deliberately kept simple:

- No payment integration -- tickets are paid at the park entrance.
- No QR codes on the digital ticket (avoids adding a new dependency
  for a cosmetic feature); the booking code serves as the reference.
- No real-time occupancy data -- the "AquaVista Now" section on the
  homepage is a clearly-labeled demo display, not live telemetry.

## Security notes for anyone extending this project

- `SECRET_KEY` must be set via environment variable; the app will not
  start with a default/guessable value.
- Admin login always returns the same generic error message whether
  the username or the password was wrong, so the login form can't be
  used to enumerate valid usernames.
- Session cookies are `HttpOnly` and `SameSite=Lax`. If you deploy
  behind HTTPS, also set `SESSION_COOKIE_SECURE = True` in `app.py`.
- Never commit a real `.env` file -- it's already in `.gitignore`.
