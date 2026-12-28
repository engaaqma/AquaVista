"""app.py -- AquaVista Flask app: routing, validation, booking calculations,
CSV export and email only (design lives in HTML/CSS/JS). Prices always come
from PostgreSQL via pricing.py, never trusted from the browser."""
import calendar as cal
import csv
import io
import os
from datetime import datetime, date
from decimal import Decimal, InvalidOperation

import psycopg2
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, Response,
)
from dotenv import load_dotenv

import database
import pricing
from auth import verify_admin, login_required
from email_service import (
    send_booking_confirmation_email,
    send_adoption_confirmation_email,
)

load_dotenv(override=True)  # يقرأ .env ويفرض قيمه حتى لو كانت متغيرات البيئة معرّفة مسبقاً بقيم فارغة

app = Flask(__name__)

_secret_key = os.environ.get("SECRET_KEY")
if not _secret_key:
    raise RuntimeError(
        "SECRET_KEY is not set. Define it in your .env file "
        "(see .env.example) before starting the application."
    )
app.secret_key = _secret_key
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.logger.info("AquaVista application started.")

CSV_PATH = os.path.join("data", "bookings.csv")
CSV_HEADERS = ["Booking ID", "Name", "Phone", "Email", "Visit Date",
               "Ticket Type", "Quantity", "Unit Price", "Total Price", "Created At"]
BOOKING_CODE_MAX_ATTEMPTS = 5

ATTRACTION_ZONES = ("adventure", "waves", "kids", "slides", "family")
ATTRACTION_DIFFICULTIES = ("easy", "medium", "high")
ADOPTION_LEVELS = ("basic", "standard", "premium")
ANIMAL_GENDERS = ("male", "female", "unknown")
ANIMAL_LEVELS = ("basic", "standard", "premium")
ANIMAL_STATUSES = ("available", "unavailable", "featured")
LOCKED_BOOKING_STATUSES = {"cancelled", "completed"}
BOOKING_STATUSES = {"pending", "confirmed", "cancelled", "completed"}
RATING_STATUSES = {"pending", "approved", "hidden"}
ADOPTION_STATUSES = {"pending", "approved", "cancelled"}

# ---------- small generic helpers ---------------------------------------

def ticket_label(ticket):
    """'English Name — الاسم العربي' -- never English alone, everywhere in the UI."""
    return f"{ticket['name_en']} — {ticket['name_ar']}"

def _generate_code(prefix, count_query):
    """Code like AQV-20260902-0001 from today's count (shared by the two functions below)."""
    today = datetime.now().strftime("%Y%m%d")
    conn = database.get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(count_query, (f"{prefix}-{today}-%",))
            count = cur.fetchone()[0] + 1
    finally:
        conn.close()
    return f"{prefix}-{today}-{count:04d}"

def generate_booking_code():
    return _generate_code("AQV", "SELECT COUNT(*) FROM bookings WHERE booking_code LIKE %s")

def generate_adoption_code():
    return _generate_code("ADP", "SELECT COUNT(*) FROM adoptions WHERE adoption_code LIKE %s")

# ---------- validation building blocks -----------------------------------
# Shared pieces every validate_*_form() is built from; each raises
# ValueError(message) on bad input, caught once at the end of the caller.

def required(form, field, message):
    value = form.get(field, "").strip()
    if not value:
        raise ValueError(message)
    return value

def required_group(form, message, *fields):
    """Require every field in `fields` (one shared error message); returns field -> value."""
    values = {f: form.get(f, "").strip() for f in fields}
    if not all(values.values()):
        raise ValueError(message)
    return values

def required_choice(form, field, choices, message):
    value = form.get(field, "").strip()
    if value not in choices:
        raise ValueError(message)
    return value

def parse_int(raw, message):
    try:
        return int(raw)
    except (ValueError, TypeError):
        raise ValueError(message)

def parse_int_list(values, message):
    try:
        return [int(v) for v in values]
    except ValueError:
        raise ValueError(message)

def parse_decimal(raw, message):
    try:
        return Decimal(raw)
    except (InvalidOperation, AttributeError, TypeError):
        raise ValueError(message)

def parse_date(raw, fmt, message):
    try:
        return datetime.strptime(raw, fmt)
    except (ValueError, TypeError):
        raise ValueError(message)

def valid_email(email):
    return "@" in email and "." in email

def validate_booking_form(form, valid_ticket_ids):
    """Server-side validation. Returns an error string, or None if valid."""
    try:
        required(form, "full_name", "Full name is required.")
        required(form, "phone", "Phone number is required.")
        if not valid_email(form.get("email", "").strip()):
            raise ValueError("A valid email is required.")
        visit_date = parse_date(required(form, "visit_date", "Visit date is required."),
                                 "%Y-%m-%d", "Visit date is invalid.").date()
        if visit_date < date.today():
            raise ValueError("Visit date cannot be in the past.")
        ticket_id = parse_int(form.get("ticket_id", "0"), "Invalid ticket type.")
        if ticket_id not in valid_ticket_ids:
            raise ValueError("Invalid ticket type.")
        quantity = parse_int(form.get("quantity", "0"), "Quantity must be a number.")
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero.")
    except ValueError as e:
        return str(e)
    return None

def validate_ticket_form(form):
    """Admin ticket create/edit form. Returns (data, None) or (None, error)."""
    try:
        names = required_group(form, "English and Arabic names are required.", "name_en", "name_ar")
        descs = required_group(form, "English and Arabic descriptions are required.",
                                "description_en", "description_ar")
        base_price = parse_decimal(form.get("base_price", "").strip(), "Base price must be a valid number.")
        if base_price < 0:
            raise ValueError("Base price cannot be negative.")
        discount_percent = parse_decimal(form.get("discount_percent", "0").strip() or "0",
                                          "Discount percent must be a valid number.")
        if discount_percent < 0 or discount_percent > 100:
            raise ValueError("Discount percent must be between 0 and 100.")
    except ValueError as e:
        return None, str(e)
    return {
        **names, **descs,
        "base_price": base_price, "discount_percent": discount_percent,
        "is_premium": form.get("is_premium") == "on",
        "is_family": form.get("is_family") == "on",
        "is_educational": form.get("is_educational") == "on",
        "is_event_ticket": form.get("is_event_ticket") == "on",
    }, None

def validate_attraction_form(form):
    """Admin attraction form. Returns (data, ticket_ids, None) or (None, None, error)."""
    try:
        names = required_group(form, "English and Arabic names are required.", "name_en", "name_ar")
        descs = required_group(form, "English and Arabic descriptions are required.",
                                "description_en", "description_ar")
        zone = required_choice(form, "zone", ATTRACTION_ZONES, "Please choose a valid zone.")
        difficulty = required_choice(form, "difficulty", ATTRACTION_DIFFICULTIES, "Please choose a valid difficulty.")
        age_limit_raw = form.get("age_limit", "").strip()
        age_limit = None
        if age_limit_raw:
            age_limit = parse_int(age_limit_raw, "Age limit must be a whole number.")
            if age_limit < 0:
                raise ValueError("Age limit cannot be negative.")
        ticket_ids = parse_int_list(form.getlist("ticket_ids"), "Invalid ticket selection.")
    except ValueError as e:
        return None, None, str(e)
    data = {
        **names, **descs,
        "zone": zone, "age_limit": age_limit, "difficulty": difficulty,
        "image_path": form.get("image_path", "").strip() or None,
        "fallback_path": form.get("fallback_path", "").strip() or "images/fallback.jpg",
    }
    return data, ticket_ids, None

def validate_event_form(form):
    """Admin event form. Returns (data, ticket_ids, None) or (None, None, error)."""
    try:
        titles = required_group(form, "English and Arabic titles are required.", "title_en", "title_ar")
        descs = required_group(form, "English and Arabic descriptions are required.",
                                "description_en", "description_ar")
        start_raw = required(form, "start_at", "Start and end date/time are required.")
        end_raw = required(form, "end_at", "Start and end date/time are required.")
        start_at = parse_date(start_raw, "%Y-%m-%dT%H:%M", "Start and end date/time must be valid.")
        end_at = parse_date(end_raw, "%Y-%m-%dT%H:%M", "Start and end date/time must be valid.")
        if end_at <= start_at:
            raise ValueError("End time must be after start time.")
        ticket_ids = parse_int_list(form.getlist("ticket_ids"), "Invalid ticket selection.")
    except ValueError as e:
        return None, None, str(e)
    data = {
        **titles, **descs,
        "location": form.get("location", "").strip() or None,
        "start_at": start_at, "end_at": end_at,
        "image_path": form.get("image_path", "").strip() or None,
    }
    return data, ticket_ids, None

def validate_rating_form(form):
    """Homepage rating form. Returns (data, None) or (None, error)."""
    try:
        name = required(form, "name", "Name is required.")
        comment = required(form, "comment", "Comment is required.")
        rating = parse_int(form.get("rating", "0"), "Rating must be a number.")
        if rating < 1 or rating > 5:
            raise ValueError("Rating must be between 1 and 5.")
    except ValueError as e:
        return None, str(e)
    return {"name": name, "rating": rating, "comment": comment}, None

def validate_adoption_form(form, animal):
    """Symbolic-adoption form; caller already loaded+checked `animal` availability."""
    try:
        name = required(form, "adopter_name", "Name is required.")
        email = form.get("email", "").strip()
        if not valid_email(email):
            raise ValueError("A valid email is required.")
        phone = required(form, "phone", "Phone number is required.")
        adoption_level = form.get("adoption_level", "").strip()
        if adoption_level not in ADOPTION_LEVELS:
            raise ValueError("Please choose a valid adoption level.")
    except ValueError as e:
        return None, str(e)
    return {
        "adoption_code": generate_adoption_code(), "animal_id": animal["id"],
        "adopter_name": name, "email": email, "phone": phone,
        "adoption_level": adoption_level, "price": animal["adoption_price"],
    }, None

def validate_animal_form(form):
    """Admin animal create/edit form. Returns (data, None) or (None, error)."""
    try:
        names = required_group(form, "English and Arabic names are required.", "name_en", "name_ar")
        species = required_group(form, "English and Arabic species are required.", "species_en", "species_ar")
        short_descs = required_group(form, "English and Arabic short descriptions are required.",
                                      "short_description_en", "short_description_ar")
        descs = required_group(form, "English and Arabic descriptions are required.",
                                "description_en", "description_ar")
        gender = form.get("gender", "").strip() or None
        if gender and gender not in ANIMAL_GENDERS:
            raise ValueError("Please choose a valid gender.")
        adoption_level = required_choice(form, "adoption_level", ANIMAL_LEVELS,
                                          "Please choose a valid adoption level.")
        status = required_choice(form, "status", ANIMAL_STATUSES, "Please choose a valid status.")
        age_raw = form.get("age", "").strip()
        age = None
        if age_raw:
            age = parse_int(age_raw, "Age must be a whole number.")
            if age < 0:
                raise ValueError("Age cannot be negative.")
        adoption_price = parse_decimal(form.get("adoption_price", "").strip(),
                                        "Adoption price must be a valid number.")
        if adoption_price < 0:
            raise ValueError("Adoption price cannot be negative.")
    except ValueError as e:
        return None, str(e)
    return {
        **names, **species, **short_descs, **descs,
        "age": age, "gender": gender,
        "adoption_price": adoption_price, "adoption_level": adoption_level,
        "image_path": form.get("image_path", "").strip() or None,
        "fallback_path": form.get("fallback_path", "").strip() or "images/fallback.jpg",
        "status": status, "featured": form.get("featured") == "on",
    }, None

# ---------- admin save helper ---------------------------------------------

def save_or_flash(save_fn, error_msg, success_msg=None, duplicate_msg=None):
    """Call save_fn(), flash the right message, return True on success / False on error."""
    try:
        save_fn()
    except Exception as exc:
        if duplicate_msg and isinstance(exc, psycopg2.errors.UniqueViolation):
            flash(duplicate_msg)
        else:
            app.logger.error("Save failed: %s", exc)
            flash(error_msg)
        return False
    if success_msg:
        flash(success_msg)
    return True

# ---------- shared admin CRUD route factory --------------------------------
# Tickets, animals, attractions and events each get the same 4 admin routes
# (list/new/edit/toggle). Attractions/events also manage linked ticket ids,
# so their validate_fn returns (data, ticket_ids, error) instead of
# (data, error). Static registration at startup -- no runtime "which entity"
# branching per request.

def register_admin_crud(name, plural, id_param, list_tpl, form_tpl,
                         get_fn, list_fn, create_fn, update_fn, toggle_fn, validate_fn,
                         duplicate_msg=None, has_tickets=False, get_linked_ids=None, fmt_dt=None):
    """Register /admin/<plural> (+/new, /<id>/edit, /<id>/toggle) for one entity,
    with endpoint names matching the original hand-written routes."""
    list_endpoint = f"admin_{plural}"
    not_found_msg = f"That {name} was not found."
    save_error_msg = f"Something went wrong while saving the {name}. Please try again."
    create_msg = f"{name.capitalize()} created successfully."
    update_msg = f"{name.capitalize()} updated successfully."

    def _ticket_extras(selected_ids, is_edit):
        extras = {"tickets": database.get_tickets(active_only=False), "selected_ticket_ids": selected_ids}
        if fmt_dt and is_edit:
            extras["fmt_dt"] = fmt_dt
        return extras

    def _validate(form):
        """Normalize both validate_fn shapes to (data, ticket_ids, error)."""
        if has_tickets:
            return validate_fn(form)
        data, error = validate_fn(form)
        return data, None, error

    @login_required
    def list_view():
        return render_template(list_tpl, **{plural: list_fn()})

    @login_required
    def new_view():
        if request.method == "GET":
            ctx = {name: None, "form": None}
            if has_tickets:
                ctx.update(_ticket_extras(set(), is_edit=False))
            return render_template(form_tpl, **ctx)

        data, ticket_ids, error = _validate(request.form)
        ctx = {name: None, "form": request.form}
        if has_tickets:
            ctx.update(_ticket_extras(set(ticket_ids or []), is_edit=False))
        if error:
            flash(error)
            return render_template(form_tpl, **ctx)

        save_call = (lambda: create_fn(data, ticket_ids)) if has_tickets else (lambda: create_fn(data))
        if save_or_flash(save_call, save_error_msg, success_msg=create_msg, duplicate_msg=duplicate_msg):
            return redirect(url_for(list_endpoint))
        return render_template(form_tpl, **ctx)

    @login_required
    def edit_view(**kwargs):
        entity_id = kwargs[id_param]
        entity = get_fn(entity_id)
        if not entity:
            flash(not_found_msg)
            return redirect(url_for(list_endpoint))

        if request.method == "GET":
            ctx = {name: entity, "form": None}
            if has_tickets:
                ctx.update(_ticket_extras(set(get_linked_ids(entity_id)), is_edit=True))
            return render_template(form_tpl, **ctx)

        data, ticket_ids, error = _validate(request.form)
        ctx = {name: entity, "form": request.form}
        if has_tickets:
            ctx.update(_ticket_extras(set(ticket_ids or []), is_edit=True))
        if error:
            flash(error)
            return render_template(form_tpl, **ctx)

        save_call = ((lambda: update_fn(entity_id, data, ticket_ids)) if has_tickets
                     else (lambda: update_fn(entity_id, data)))
        if save_or_flash(save_call, save_error_msg, success_msg=update_msg, duplicate_msg=duplicate_msg):
            return redirect(url_for(list_endpoint))
        return render_template(form_tpl, **ctx)

    @login_required
    def toggle_view(**kwargs):
        entity_id = kwargs[id_param]
        if not get_fn(entity_id):
            flash(not_found_msg)
        else:
            toggle_fn(entity_id)
        return redirect(url_for(list_endpoint))

    app.add_url_rule(f"/admin/{plural}", endpoint=list_endpoint, view_func=list_view)
    app.add_url_rule(f"/admin/{plural}/new", endpoint=f"admin_{name}_new",
                      view_func=new_view, methods=["GET", "POST"])
    app.add_url_rule(f"/admin/{plural}/<int:{id_param}>/edit", endpoint=f"admin_{name}_edit",
                      view_func=edit_view, methods=["GET", "POST"])
    app.add_url_rule(f"/admin/{plural}/<int:{id_param}>/toggle", endpoint=f"admin_{name}_toggle",
                      view_func=toggle_view, methods=["POST"])

# ---------- calendar, CSV, email, booking helpers --------------------------

def build_month_calendar(year, month, events):
    """Week-by-week grid for the calendar view (day 0 = padding outside the month)."""
    events_by_day = {}
    for e in events:
        events_by_day.setdefault(e["start_at"].date().isoformat(), []).append(e)

    cal.setfirstweekday(cal.SUNDAY)
    weeks = []
    for week in cal.monthcalendar(year, month):
        week_cells = []
        for day_num in week:
            if day_num == 0:
                week_cells.append({"day": 0, "iso_date": None, "events": [], "is_today": False})
            else:
                iso_date = date(year, month, day_num).isoformat()
                week_cells.append({
                    "day": day_num, "iso_date": iso_date,
                    "events": events_by_day.get(iso_date, []),
                    "is_today": date(year, month, day_num) == date.today(),
                })
        weeks.append(week_cells)
    return weeks

def update_csv(booking):
    """Append the new booking as a row in data/bookings.csv."""
    file_exists = os.path.isfile(CSV_PATH)
    with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(CSV_HEADERS)
        writer.writerow([
            booking["booking_code"], booking["full_name"], booking["phone"],
            booking["email"], booking["visit_date"], booking["ticket_label"],
            booking["quantity"], booking["unit_price"], booking["total_price"],
            booking["created_at"],
        ])

def save_booking_with_retry(booking_header, items):
    """Insert a booking, retrying with a fresh code on a rare booking_code collision."""
    for attempt in range(1, BOOKING_CODE_MAX_ATTEMPTS + 1):
        try:
            return database.create_booking(booking_header, items)
        except psycopg2.errors.UniqueViolation:
            if attempt == BOOKING_CODE_MAX_ATTEMPTS:
                raise
            booking_header["booking_code"] = generate_booking_code()

def _booking_display(booking_row):
    """Flat dict for templates/CSV/email from a booking row (single-item bookings only)."""
    item = booking_row["booking_items"][0] if booking_row.get("booking_items") else None
    return {
        "id": booking_row["id"],
        "status": booking_row.get("status", "pending"),
        "booking_code": booking_row["booking_code"],
        "full_name": booking_row["full_name"],
        "phone": booking_row["phone"],
        "email": booking_row["email"],
        "visit_date": booking_row["visit_date"],
        "total_price": booking_row["total_price"],
        "created_at": booking_row["created_at"],
        "ticket_label": f"{item['ticket_name_en']} — {item['ticket_name_ar']}" if item else "",
        "ticket_name_en": item["ticket_name_en"] if item else "",
        "quantity": item["quantity"] if item else "",
        "unit_price": item["unit_price"] if item else "",
    }

def _booking_item(ticket_id, quantity, line):
    """Single-item `items` list, shared shape for create_booking/update_booking."""
    return [{"ticket_id": ticket_id, "event_id": None, "quantity": quantity,
              "unit_price": line["unit_price"], "discount_percent": line["discount_percent"],
              "subtotal": line["subtotal"]}]

def _report_filters():
    """Read+normalize the shared filter args for /admin/reports and its CSV export."""
    start_date = request.args.get("start_date", "").strip() or None
    end_date = request.args.get("end_date", "").strip() or None
    status = request.args.get("status", "").strip() or None
    ticket_id = request.args.get("ticket_id", "").strip() or None
    event_id = request.args.get("event_id", "").strip() or None
    if status not in BOOKING_STATUSES:
        status = None
    return start_date, end_date, status, ticket_id, event_id

def animal_image_url(path, fallback="images/fallback.jpg"):
    """Resolve an animal image path for templates.

    Adoption animal photos may be either a local static path
    (e.g. "images/marine/turtle.jpg") or a full external URL
    (e.g. an Unsplash link), so this avoids wrapping external
    URLs in url_for('static', ...), which would break them.
    """
    value = path or fallback
    if value.startswith("http://") or value.startswith("https://"):
        return value
    return url_for("static", filename=value)

@app.context_processor
def inject_template_helpers():
    return {"animal_image_url": animal_image_url}

@app.context_processor
def inject_weekly_events():
    """This week's events for the announcement banner (empty list if the lookup fails)."""
    try:
        return {"weekly_events": database.get_upcoming_week_events()}
    except Exception as exc:
        app.logger.error("Weekly events lookup failed: %s", exc)
        return {"weekly_events": []}

# ---------- public routes --------------------------------------------------

@app.route("/")
def index():
    today = date.today()
    year, month = today.year, today.month
    month_start = datetime(year, month, 1)
    month_end = datetime(year, month, cal.monthrange(year, month)[1], 23, 59, 59)
    weeks = build_month_calendar(year, month, database.get_events_in_range(month_start, month_end))
    ratings = database.get_approved_ratings()
    return render_template("index.html", weeks=weeks, year=year, month=month, ratings=ratings)

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/attractions")
def attractions():
    return render_template("attractions.html",
                            attractions=database.get_attractions_with_tickets(active_only=True))

@app.route("/marine-life")
def marine_life():
    return render_template("marine-life.html", fact=database.get_random_marine_fact(),
                            animals=database.get_animals(status="available"))

@app.route("/ratings", methods=["POST"])
def submit_rating():
    """Homepage rating form; always inserts as pending until an admin approves it."""
    data, error = validate_rating_form(request.form)
    if error:
        flash(error)
    else:
        save_or_flash(lambda: database.create_rating(data),
                       "Something went wrong while saving your rating. Please try again.",
                       success_msg="Thank you! Your rating was submitted and will appear once reviewed.")
    return redirect(url_for("index") + "#ratings")

@app.route("/marine-life/adopt/<int:animal_id>", methods=["GET", "POST"])
def adopt_animal(animal_id):
    """Symbolic-adoption form; NOT a payment flow, just a pending request for Admin to approve."""
    animal = database.get_animal(animal_id)
    if not animal or animal["status"] != "available":
        flash("This marine friend is not available for adoption right now.")
        return redirect(url_for("marine_life"))

    if request.method == "GET":
        return render_template("adopt.html", stage="form", animal=animal)

    data, error = validate_adoption_form(request.form, animal)
    if error:
        flash(error)
        return render_template("adopt.html", stage="form", animal=animal, form=request.form)

    if not save_or_flash(lambda: database.create_adoption(data),
                          "Something went wrong while saving your adoption request. Please try again."):
        return render_template("adopt.html", stage="form", animal=animal, form=request.form)

    certificate = database.get_adoption_by_code(data["adoption_code"])

    try:
        send_adoption_confirmation_email(certificate)
    except Exception as exc:
        app.logger.error("Adoption email send failed: %s", exc)

    return render_template("adopt.html", stage="success", animal=animal, adoption=certificate)

@app.route("/tickets")
def tickets():
    return render_template("tickets.html", tickets=database.get_tickets(active_only=True))

@app.route("/gallery")
def gallery():
    return render_template("gallery.html")

# ---------- events & calendar ----------------------------------------------

@app.route("/events")
def events():
    """Monthly calendar (navigable via ?year=&month=) plus the upcoming list."""
    today = date.today()
    try:
        year = int(request.args.get("year", today.year))
        month = int(request.args.get("month", today.month))
        if month < 1 or month > 12:
            raise ValueError
    except (TypeError, ValueError):
        year, month = today.year, today.month

    month_start = datetime(year, month, 1)
    month_end = datetime(year, month, cal.monthrange(year, month)[1], 23, 59, 59)
    weeks = build_month_calendar(year, month, database.get_events_in_range(month_start, month_end))

    prev_month = 12 if month == 1 else month - 1
    prev_year = year - 1 if month == 1 else year
    next_month = 1 if month == 12 else month + 1
    next_year = year + 1 if month == 12 else year

    return render_template(
        "events.html", weeks=weeks, year=year, month=month,
        prev_year=prev_year, prev_month=prev_month, next_year=next_year, next_month=next_month,
        events=database.get_events_with_tickets(active_only=True),
    )

@app.route("/contact")
def contact():
    return render_template("contact.html")

# ---------- booking ---------------------------------------------------------

@app.route("/booking", methods=["GET", "POST"])
def booking():
    ticket_list = database.get_tickets(active_only=True)
    if request.method == "GET":
        return render_template("booking.html", tickets=ticket_list, today=date.today().isoformat())

    valid_ids = {t["id"] for t in ticket_list}
    error = validate_booking_form(request.form, valid_ids)
    if error:
        flash(error)
        return render_template("booking.html", tickets=ticket_list, form=request.form,
                                today=date.today().isoformat())

    ticket_id = int(request.form["ticket_id"])
    quantity = int(request.form["quantity"])
    line = pricing.calculate_line(database.get_ticket(ticket_id=ticket_id), quantity)
    booking_header = {
        "booking_code": generate_booking_code(),
        "full_name": request.form["full_name"].strip(),
        "phone": request.form["phone"].strip(),
        "email": request.form["email"].strip(),
        "visit_date": request.form["visit_date"],
        "total_price": line["subtotal"],
    }
    items = _booking_item(ticket_id, quantity, line)

    try:
        save_booking_with_retry(booking_header, items)
    except Exception as exc:
        app.logger.error("Booking insert failed: %s", exc)
        flash("Something went wrong while saving your booking. Please try again.")
        return render_template("booking.html", tickets=ticket_list, form=request.form,
                                today=date.today().isoformat())

    display = _booking_display(database.get_booking_by_code(booking_header["booking_code"]))
    display["created_at"] = display["created_at"].strftime("%Y-%m-%d %H:%M:%S") if display["created_at"] else ""

    try:
        update_csv(display)
    except Exception as exc:
        app.logger.error("CSV update failed: %s", exc)
    try:
        send_booking_confirmation_email(display)
    except Exception as exc:
        app.logger.error("Booking email send failed: %s", exc)

    session["last_booking"] = display
    return redirect(url_for("booking_success"))

@app.route("/booking/lookup", methods=["GET"])
def booking_lookup():
    """Look up existing bookings by exact booking code or by email."""
    query = request.args.get("query", "").strip()
    results = [_booking_display(b) for b in database.search_bookings(query)] if query else []
    return render_template(
        "booking.html", tickets=database.get_tickets(active_only=True), today=date.today().isoformat(),
        lookup_query=query, lookup_results=results, lookup_searched=bool(query),
    )

@app.route("/booking/success")
def booking_success():
    booking_data = session.get("last_booking")
    if not booking_data:
        return redirect(url_for("booking"))
    return render_template("booking_success.html", booking=booking_data)

@app.route("/booking/<booking_code>/edit", methods=["GET", "POST"])
def booking_edit(booking_code):
    """Edit own booking, gated by email (2nd factor besides the code); re-checked server-side on update too."""
    booking = database.get_booking_by_code(booking_code)
    if not booking:
        flash("No booking was found with that ID.")
        return redirect(url_for("booking"))

    if request.method == "GET":
        return render_template("booking_edit.html", stage="verify", booking_code=booking_code)

    ticket_list = database.get_tickets(active_only=True)
    item = booking["booking_items"][0] if booking.get("booking_items") else None

    # ---- stage 1: identity verification ----
    if "full_name" not in request.form:
        email_input = request.form.get("verify_email", "").strip()
        if not email_input or email_input.lower() != booking["email"].lower():
            flash("That email does not match this booking's records.")
            return render_template("booking_edit.html", stage="verify", booking_code=booking_code)
        if booking["status"] in LOCKED_BOOKING_STATUSES:
            flash("This booking's current status does not allow changes.")
            return render_template("booking_edit.html", stage="verify", booking_code=booking_code)
        return render_template(
            "booking_edit.html", stage="edit", booking_code=booking_code,
            booking=booking, tickets=ticket_list, verified_email=booking["email"],
            today=date.today().isoformat(),
            current_ticket_id=item["ticket_id"] if item else None,
            current_quantity=item["quantity"] if item else 1,
        )

    # ---- stage 2: apply the update ("verified_email" is re-checked, not trusted) ----
    verified_email = request.form.get("verified_email", "").strip()
    if not verified_email or verified_email.lower() != booking["email"].lower():
        flash("That email does not match this booking's records.")
        return render_template("booking_edit.html", stage="verify", booking_code=booking_code)
    if booking["status"] in LOCKED_BOOKING_STATUSES:
        flash("This booking's current status does not allow changes.")
        return render_template("booking_edit.html", stage="verify", booking_code=booking_code)

    valid_ids = {t["id"] for t in ticket_list}
    error = validate_booking_form(request.form, valid_ids)
    if error:
        flash(error)
        display_booking = {**booking, **{
            "full_name": request.form.get("full_name", ""), "phone": request.form.get("phone", ""),
            "email": request.form.get("email", ""), "visit_date": request.form.get("visit_date", ""),
        }}
        return render_template(
            "booking_edit.html", stage="edit", booking_code=booking_code,
            booking=display_booking, tickets=ticket_list, verified_email=verified_email,
            today=date.today().isoformat(),
            current_ticket_id=request.form.get("ticket_id", item["ticket_id"] if item else ""),
            current_quantity=request.form.get("quantity", item["quantity"] if item else 1),
        )

    ticket_id = int(request.form["ticket_id"])
    quantity = int(request.form["quantity"])
    line = pricing.calculate_line(database.get_ticket(ticket_id=ticket_id), quantity)
    items = _booking_item(ticket_id, quantity, line)

    try:
        database.update_booking(booking["id"], request.form["full_name"].strip(),
                                 request.form["phone"].strip(), request.form["email"].strip(),
                                 request.form["visit_date"], items)
    except Exception as exc:
        app.logger.error("Booking update failed: %s", exc)
        flash("Something went wrong while saving your changes. Please try again.")
        return render_template(
            "booking_edit.html", stage="edit", booking_code=booking_code,
            booking=booking, tickets=ticket_list, verified_email=verified_email,
            today=date.today().isoformat(), current_ticket_id=ticket_id, current_quantity=quantity,
        )

    display = _booking_display(database.get_booking_by_code(booking_code))
    return render_template("booking_edit.html", stage="success", booking=display)

# ---------- admin: auth & dashboard -----------------------------------------

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "GET":
        return render_template("admin_login.html")
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    if not username or not password:
        flash("Username and password are required.")
        return render_template("admin_login.html")
    if verify_admin(username, password):
        session["is_admin"] = True
        session["admin_username"] = username
        return redirect(url_for("admin_dashboard"))
    flash("Invalid username or password.")
    return render_template("admin_login.html")

@app.route("/admin/dashboard")
@login_required
def admin_dashboard():
    return render_template(
        "admin_dashboard.html",
        stats=database.get_dashboard_stats(),
        bookings=[_booking_display(b) for b in database.get_all_bookings()],
        booking_chart=database.get_booking_chart_data(),
        revenue_chart=database.get_revenue_chart_data(),
        adoption_chart=database.get_adoption_chart_data(),
        rating_chart=database.get_rating_chart_data(),
    )

@app.route("/admin/bookings/<int:booking_id>")
@login_required
def admin_booking_detail(booking_id):
    booking = database.get_booking_by_id(booking_id)
    if not booking:
        flash("That booking was not found.")
        return redirect(url_for("admin_dashboard"))
    return render_template("admin_booking_detail.html", booking=_booking_display(booking), raw=booking)

def _apply_status(entity_id, valid_statuses, update_fn, invalid_msg, get_fn=None, not_found_msg=None):
    """Shared body for admin_*_status routes: validate status, check entity exists, update or flash."""
    new_status = request.form.get("status", "").strip()
    if new_status not in valid_statuses:
        flash(invalid_msg)
    elif get_fn and not get_fn(entity_id):
        flash(not_found_msg)
    else:
        update_fn(entity_id, new_status)

@app.route("/admin/bookings/<int:booking_id>/status", methods=["POST"])
@login_required
def admin_booking_status(booking_id):
    _apply_status(booking_id, BOOKING_STATUSES, database.update_booking_status,
                  "Invalid booking status.", get_fn=database.get_booking_by_id,
                  not_found_msg="That booking was not found.")
    return redirect(request.form.get("next") or url_for("admin_dashboard"))

# ---------- admin: reports --------------------------------------------------

@app.route("/admin/reports")
@login_required
def admin_reports():
    start_date, end_date, status, ticket_id, event_id = _report_filters()
    report = database.get_report_data(start_date=start_date, end_date=end_date,
                                       ticket_id=ticket_id, event_id=event_id, status=status)
    return render_template(
        "admin_reports.html", report=report,
        tickets=database.get_tickets(active_only=False), events=database.get_events(active_only=False),
        filters={"start_date": start_date or "", "end_date": end_date or "", "status": status or "",
                 "ticket_id": ticket_id or "", "event_id": event_id or ""},
    )

def _csv_download(filename_prefix, headers, rows):
    """Shared body for the two /admin/*export* routes: write headers+rows as a CSV attachment."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows(rows)
    filename = f"{filename_prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(buffer.getvalue(), mimetype="text/csv",
                     headers={"Content-Disposition": f"attachment; filename={filename}"})

@app.route("/admin/reports/export.csv")
@login_required
def admin_reports_export():
    """CSV export of the bookings report, honoring the same filters as /admin/reports."""
    start_date, end_date, status, ticket_id, event_id = _report_filters()
    report = database.get_report_data(start_date=start_date, end_date=end_date,
                                       ticket_id=ticket_id, event_id=event_id, status=status)
    rows = [[r["booking_code"], r["full_name"], r["email"], r["phone"], r["visit_date"],
             f"{r['ticket_name_en']} — {r['ticket_name_ar']}", r["quantity"],
             r["status"], r["total_price"], r["created_at"]] for r in report["bookings"]]
    return _csv_download("aquavista_report",
                          ["Booking Code", "Name", "Email", "Phone", "Visit Date",
                           "Ticket", "Quantity", "Status", "Total Price", "Created At"], rows)

@app.route("/admin/export")
@login_required
def admin_export():
    """Export all bookings from PostgreSQL (the source of truth) as CSV."""
    rows = []
    for b in database.get_all_bookings():
        d = _booking_display(b)
        rows.append([d["booking_code"], d["full_name"], d["phone"], d["email"], d["visit_date"],
                     d["ticket_label"], d["quantity"], d["unit_price"], d["total_price"], d["created_at"]])
    return _csv_download("aquavista_bookings", CSV_HEADERS, rows)

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))

# ---------- admin: tickets management ---------------------------------------

def _event_form_datetime(value):
    """Format a datetime for re-populating an HTML datetime-local input."""
    if not value:
        return ""
    return value if isinstance(value, str) else value.strftime("%Y-%m-%dT%H:%M")

register_admin_crud(
    "ticket", "tickets", "ticket_id", "admin_tickets.html", "admin_ticket_form.html",
    get_fn=lambda tid: database.get_ticket(ticket_id=tid),
    list_fn=lambda: database.get_tickets(active_only=False),
    create_fn=database.create_ticket, update_fn=database.update_ticket, toggle_fn=database.toggle_ticket,
    validate_fn=validate_ticket_form, duplicate_msg="A ticket with that English name already exists.",
)

register_admin_crud(
    "attraction", "attractions", "attraction_id", "admin_attractions.html", "admin_attraction_form.html",
    get_fn=database.get_attraction, list_fn=lambda: database.get_attractions(active_only=False),
    create_fn=database.create_attraction, update_fn=database.update_attraction,
    toggle_fn=database.toggle_attraction, validate_fn=validate_attraction_form,
    duplicate_msg="An attraction with that English name already exists.", has_tickets=True,
    get_linked_ids=lambda aid: {t["id"] for t in database.get_attraction_tickets(aid)},
)

register_admin_crud(
    "event", "events", "event_id", "admin_events.html", "admin_event_form.html",
    get_fn=database.get_event, list_fn=lambda: database.get_events(active_only=False),
    create_fn=database.create_event, update_fn=database.update_event, toggle_fn=database.toggle_event,
    validate_fn=validate_event_form, has_tickets=True,
    get_linked_ids=lambda eid: {t["id"] for t in database.get_event_tickets(eid)},
    fmt_dt=_event_form_datetime,
)

register_admin_crud(
    "animal", "animals", "animal_id", "admin_animals.html", "admin_animal_form.html",
    get_fn=database.get_animal, list_fn=database.get_animals,
    create_fn=database.create_animal, update_fn=database.update_animal,
    toggle_fn=database.toggle_animal_availability, validate_fn=validate_animal_form,
    duplicate_msg="An animal with that English name already exists.",
)

# ---------- admin: ratings moderation ---------------------------------------

@app.route("/admin/ratings")
@login_required
def admin_ratings():
    status_filter = request.args.get("status", "").strip()
    if status_filter not in RATING_STATUSES:
        status_filter = None
    return render_template("admin_ratings.html", ratings=database.get_all_ratings(status=status_filter),
                            status_filter=status_filter)

@app.route("/admin/ratings/<int:rating_id>/status", methods=["POST"])
@login_required
def admin_rating_status(rating_id):
    _apply_status(rating_id, RATING_STATUSES, database.update_rating_status,
                  "Invalid rating status.", get_fn=database.get_rating,
                  not_found_msg="That rating was not found.")
    return redirect(url_for("admin_ratings"))

@app.route("/admin/ratings/<int:rating_id>/delete", methods=["POST"])
@login_required
def admin_rating_delete(rating_id):
    if not database.get_rating(rating_id):
        flash("That rating was not found.")
    else:
        database.delete_rating(rating_id)
        flash("Rating deleted.")
    return redirect(url_for("admin_ratings"))

# ---------- admin: adoption requests ----------------------------------------

@app.route("/admin/adoptions")
@login_required
def admin_adoptions():
    status_filter = request.args.get("status", "").strip()
    if status_filter not in ADOPTION_STATUSES:
        status_filter = None
    return render_template("admin_adoptions.html", adoptions=database.get_all_adoptions(status=status_filter),
                            status_filter=status_filter)

@app.route("/admin/adoptions/<int:adoption_id>/status", methods=["POST"])
@login_required
def admin_adoption_status(adoption_id):
    _apply_status(adoption_id, ADOPTION_STATUSES, database.update_adoption_status,
                  "Invalid adoption status.")
    return redirect(url_for("admin_adoptions"))

# ---------- error handlers ---------------------------------------------------

@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404

@app.errorhandler(500)
def server_error(_error):
    return render_template("500.html"), 500

if __name__ == "__main__":
    app.run(debug=True)
