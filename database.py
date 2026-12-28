"""database.py -- all PostgreSQL access lives here (plain parameterized
SQL, no ORM). Three helpers remove the repeated open/cursor/execute/
close boilerplate that used to appear in almost every function:

    _fetch(sql, params, one=False)       -- SELECT, returns row(s)
    _write(sql, params, returning=False) -- one write statement
    _transaction(fn)                     -- multi-statement write, fn(cur)

Sections below match the tables in database/database.sql: admin,
tickets (+ ticket_attractions), bookings (+ booking_items), attractions,
events (+ event_tickets), marine_facts, admin dashboard/reports,
ratings, animals/adoptions.
"""
import os
import psycopg2
import psycopg2.extras


def get_connection():
    """Open a new PostgreSQL connection from environment variables."""
    conn = psycopg2.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ.get("DB_NAME", "aquavista_db"),
        user=os.environ.get("DB_USER", "postgres"),
        password=os.environ.get("DB_PASSWORD", ""),
    )
    conn.set_client_encoding("UTF8")  # avoid Arabic text corruption on Windows consoles
    return conn


def _fetch(sql, params=(), one=False):
    """Run a SELECT, return dict row(s) (RealDictRow)."""
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            return cur.fetchone() if one else cur.fetchall()
    finally:
        conn.close()


def _write(sql, params=(), returning=False):
    """One INSERT/UPDATE/DELETE in its own transaction. Returns the new
    id when returning=True (for 'RETURNING id'), else None."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            new_id = cur.fetchone()[0] if returning else None
        conn.commit()
        return new_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _transaction(fn):
    """Run fn(cur) inside one transaction: commit on success, rollback
    and re-raise on error. Used for multi-statement writes (a booking
    plus its items, or a record plus its ticket links)."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            result = fn(cur)
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_admin_by_username(username):
    return _fetch("SELECT * FROM admin WHERE username = %s", (username,), one=True)


# ---------- tickets ----------------------------------------------------
def get_tickets(active_only=True):
    where = "WHERE active = TRUE " if active_only else ""
    return _fetch(f"SELECT * FROM tickets {where}ORDER BY is_event_ticket, base_price")


def get_ticket(ticket_id=None, name_en=None):
    """Look up by id or by name_en -- give exactly one of the two."""
    if ticket_id is not None:
        return _fetch("SELECT * FROM tickets WHERE id = %s", (ticket_id,), one=True)
    if name_en is not None:
        return _fetch("SELECT * FROM tickets WHERE name_en = %s", (name_en,), one=True)
    raise ValueError("Provide either ticket_id or name_en.")


def create_ticket(data):
    """Insert a ticket type, return its id. Raises UniqueViolation if
    name_en already exists."""
    return _write(
        """INSERT INTO tickets (name_en, name_ar, description_en, description_ar, base_price,
               discount_percent, is_premium, is_family, is_educational, is_event_ticket)
           VALUES (%(name_en)s, %(name_ar)s, %(description_en)s, %(description_ar)s, %(base_price)s,
               %(discount_percent)s, %(is_premium)s, %(is_family)s, %(is_educational)s, %(is_event_ticket)s)
           RETURNING id""",
        data, returning=True,
    )


def update_ticket(ticket_id, data):
    """Update editable fields; `active` is handled by toggle_ticket."""
    _write(
        """UPDATE tickets SET name_en=%(name_en)s, name_ar=%(name_ar)s,
               description_en=%(description_en)s, description_ar=%(description_ar)s,
               base_price=%(base_price)s, discount_percent=%(discount_percent)s,
               is_premium=%(is_premium)s, is_family=%(is_family)s,
               is_educational=%(is_educational)s, is_event_ticket=%(is_event_ticket)s,
               updated_at=CURRENT_TIMESTAMP WHERE id=%(id)s""",
        {**data, "id": ticket_id},
    )


def toggle_ticket(ticket_id):
    """Flip active flag -- tickets are never hard-deleted (history)."""
    _write("UPDATE tickets SET active = NOT active, updated_at = CURRENT_TIMESTAMP WHERE id = %s",
           (ticket_id,))


# ---------- bookings -----------------------------------------------------
def create_booking(booking, items):
    """Insert a booking header + its booking_items in one transaction.
    Prices in `items` are computed server-side by pricing.py -- never
    trusted from the client. Returns the new booking id."""
    def _run(cur):
        cur.execute(
            """INSERT INTO bookings (booking_code, full_name, phone, email, visit_date, total_price)
               VALUES (%(booking_code)s, %(full_name)s, %(phone)s, %(email)s, %(visit_date)s, %(total_price)s)
               RETURNING id""",
            booking,
        )
        booking_id = cur.fetchone()[0]
        for item in items:
            cur.execute(
                """INSERT INTO booking_items (booking_id, ticket_id, event_id, quantity, unit_price,
                       discount_percent, subtotal)
                   VALUES (%(booking_id)s, %(ticket_id)s, %(event_id)s, %(quantity)s, %(unit_price)s,
                       %(discount_percent)s, %(subtotal)s)""",
                {**item, "booking_id": booking_id, "event_id": item.get("event_id")},
            )
        return booking_id
    return _transaction(_run)


def update_booking(booking_id, full_name, phone, email, visit_date, items):
    """Update editable header fields and replace booking_items, in one
    transaction. Prices are recomputed server-side by the caller."""
    total_price = sum(item["subtotal"] for item in items)

    def _run(cur):
        cur.execute(
            """UPDATE bookings SET full_name=%s, phone=%s, email=%s, visit_date=%s,
                   total_price=%s, updated_at=CURRENT_TIMESTAMP WHERE id=%s""",
            (full_name, phone, email, visit_date, total_price, booking_id),
        )
        cur.execute("DELETE FROM booking_items WHERE booking_id = %s", (booking_id,))
        for item in items:
            cur.execute(
                """INSERT INTO booking_items (booking_id, ticket_id, event_id, quantity, unit_price,
                       discount_percent, subtotal)
                   VALUES (%(booking_id)s, %(ticket_id)s, %(event_id)s, %(quantity)s, %(unit_price)s,
                       %(discount_percent)s, %(subtotal)s)""",
                {**item, "booking_id": booking_id, "event_id": item.get("event_id")},
            )
    _transaction(_run)


def update_booking_status(booking_id, status):
    _write("UPDATE bookings SET status=%s, updated_at=CURRENT_TIMESTAMP WHERE id=%s",
           (status, booking_id))


def _attach_items(bookings):
    """Attach a `booking_items` list (with ticket names) to each booking
    dict. Deliberately NOT named `items`: booking rows are
    psycopg2.extras.RealDictRow (an OrderedDict subclass), which already
    has a built-in `.items()` method. A key literally called "items"
    works fine with dict-style access (row["items"]) but silently
    returns the bound method instead of the list under Jinja2's
    attribute access (row.items) -- this caused a pre-existing bug in
    admin_booking_detail.html, fixed by this rename."""
    if not bookings:
        return bookings
    ids = tuple(b["id"] for b in bookings)
    rows = _fetch(
        """SELECT bi.*, t.name_en AS ticket_name_en, t.name_ar AS ticket_name_ar
           FROM booking_items bi JOIN tickets t ON t.id = bi.ticket_id
           WHERE bi.booking_id IN %s ORDER BY bi.id""",
        (ids,),
    )
    by_booking = {}
    for row in rows:
        by_booking.setdefault(row["booking_id"], []).append(row)
    for b in bookings:
        b["booking_items"] = by_booking.get(b["id"], [])
    return bookings


def get_booking_by_code(booking_code):
    booking = _fetch("SELECT * FROM bookings WHERE booking_code = %s", (booking_code,), one=True)
    return _attach_items([booking])[0] if booking else None


def get_booking_by_id(booking_id):
    booking = _fetch("SELECT * FROM bookings WHERE id = %s", (booking_id,), one=True)
    return _attach_items([booking])[0] if booking else None


def search_bookings(query):
    """Match an exact booking code or an email (case-insensitive)."""
    rows = _fetch(
        """SELECT * FROM bookings WHERE booking_code = %s OR LOWER(email) = LOWER(%s)
           ORDER BY created_at DESC""",
        (query, query),
    )
    return _attach_items(rows)


def get_all_bookings():
    return _attach_items(_fetch("SELECT * FROM bookings ORDER BY created_at DESC"))


# ---------- attractions ---------------------------------------------------
def get_attractions(active_only=True, zone=None):
    clauses, params = [], []
    if active_only:
        clauses.append("active = TRUE")
    if zone:
        clauses.append("zone = %s")
        params.append(zone)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return _fetch(f"SELECT * FROM attractions {where} ORDER BY zone, name_en", params)


def get_attraction(attraction_id):
    return _fetch("SELECT * FROM attractions WHERE id = %s", (attraction_id,), one=True)


def get_attraction_tickets(attraction_id):
    return _fetch(
        """SELECT t.id, t.name_en, t.name_ar FROM tickets t
           JOIN ticket_attractions ta ON ta.ticket_id = t.id
           WHERE ta.attraction_id = %s AND t.active = TRUE ORDER BY t.name_en""",
        (attraction_id,),
    )


def get_attractions_with_tickets(active_only=True):
    rows = get_attractions(active_only=active_only)
    for row in rows:
        row["tickets"] = get_attraction_tickets(row["id"])
    return rows


def _set_attraction_tickets(cur, attraction_id, ticket_ids):
    """Replace an attraction's ticket links (create/update share this)."""
    cur.execute("DELETE FROM ticket_attractions WHERE attraction_id = %s", (attraction_id,))
    if ticket_ids:
        cur.executemany(
            "INSERT INTO ticket_attractions (ticket_id, attraction_id) VALUES (%s, %s)",
            [(ticket_id, attraction_id) for ticket_id in ticket_ids],
        )


def create_attraction(data, ticket_ids):
    """Insert an attraction + its ticket links in one transaction."""
    def _run(cur):
        cur.execute(
            """INSERT INTO attractions (name_en, name_ar, description_en, description_ar, zone,
                   age_limit, difficulty, image_path, fallback_path)
               VALUES (%(name_en)s, %(name_ar)s, %(description_en)s, %(description_ar)s, %(zone)s,
                   %(age_limit)s, %(difficulty)s, %(image_path)s, %(fallback_path)s) RETURNING id""",
            data,
        )
        attraction_id = cur.fetchone()[0]
        _set_attraction_tickets(cur, attraction_id, ticket_ids)
        return attraction_id
    return _transaction(_run)


def update_attraction(attraction_id, data, ticket_ids):
    def _run(cur):
        cur.execute(
            """UPDATE attractions SET name_en=%(name_en)s, name_ar=%(name_ar)s,
                   description_en=%(description_en)s, description_ar=%(description_ar)s, zone=%(zone)s,
                   age_limit=%(age_limit)s, difficulty=%(difficulty)s, image_path=%(image_path)s,
                   fallback_path=%(fallback_path)s, updated_at=CURRENT_TIMESTAMP WHERE id=%(id)s""",
            {**data, "id": attraction_id},
        )
        _set_attraction_tickets(cur, attraction_id, ticket_ids)
    _transaction(_run)


def toggle_attraction(attraction_id):
    _write("UPDATE attractions SET active = NOT active, updated_at = CURRENT_TIMESTAMP WHERE id = %s",
           (attraction_id,))


# ---------- events & calendar ---------------------------------------------
def get_events(active_only=True):
    where = "WHERE active = TRUE " if active_only else ""
    return _fetch(f"SELECT * FROM events {where}ORDER BY start_at")


def get_event(event_id):
    return _fetch("SELECT * FROM events WHERE id = %s", (event_id,), one=True)


def get_event_tickets(event_id):
    return _fetch(
        """SELECT t.id, t.name_en, t.name_ar FROM tickets t
           JOIN event_tickets et ON et.ticket_id = t.id
           WHERE et.event_id = %s AND t.active = TRUE ORDER BY t.name_en""",
        (event_id,),
    )


def get_events_with_tickets(active_only=True):
    rows = get_events(active_only=active_only)
    for row in rows:
        row["tickets"] = get_event_tickets(row["id"])
    return rows


def get_events_in_range(start, end, active_only=True):
    """Events overlapping [start, end] -- used by the monthly calendar
    and the this-week announcement banner."""
    sql = "SELECT * FROM events WHERE start_at <= %s AND end_at >= %s"
    params = [end, start]
    if active_only:
        sql += " AND active = TRUE"
    return _fetch(sql + " ORDER BY start_at", params)


def get_upcoming_week_events():
    """Active events in the next 7 days (empty list if none)."""
    return _fetch(
        """SELECT * FROM events WHERE active = TRUE
           AND start_at <= (CURRENT_TIMESTAMP + INTERVAL '7 days') AND end_at >= CURRENT_TIMESTAMP
           ORDER BY start_at LIMIT 3"""
    )


def _set_event_tickets(cur, event_id, ticket_ids):
    cur.execute("DELETE FROM event_tickets WHERE event_id = %s", (event_id,))
    if ticket_ids:
        cur.executemany(
            "INSERT INTO event_tickets (ticket_id, event_id) VALUES (%s, %s)",
            [(ticket_id, event_id) for ticket_id in ticket_ids],
        )


def create_event(data, ticket_ids):
    def _run(cur):
        cur.execute(
            """INSERT INTO events (title_en, title_ar, description_en, description_ar,
                   location, start_at, end_at, image_path)
               VALUES (%(title_en)s, %(title_ar)s, %(description_en)s, %(description_ar)s,
                   %(location)s, %(start_at)s, %(end_at)s, %(image_path)s) RETURNING id""",
            data,
        )
        event_id = cur.fetchone()[0]
        _set_event_tickets(cur, event_id, ticket_ids)
        return event_id
    return _transaction(_run)


def update_event(event_id, data, ticket_ids):
    def _run(cur):
        cur.execute(
            """UPDATE events SET title_en=%(title_en)s, title_ar=%(title_ar)s,
                   description_en=%(description_en)s, description_ar=%(description_ar)s,
                   location=%(location)s, start_at=%(start_at)s, end_at=%(end_at)s,
                   image_path=%(image_path)s, updated_at=CURRENT_TIMESTAMP WHERE id=%(id)s""",
            {**data, "id": event_id},
        )
        _set_event_tickets(cur, event_id, ticket_ids)
    _transaction(_run)


def toggle_event(event_id):
    _write("UPDATE events SET active = NOT active, updated_at = CURRENT_TIMESTAMP WHERE id = %s",
           (event_id,))


# ---------- marine facts ---------------------------------------------------
def get_random_marine_fact():
    return _fetch("SELECT * FROM marine_facts WHERE active = TRUE ORDER BY RANDOM() LIMIT 1", one=True)


# ---------- admin dashboard & reports --------------------------------------
def get_dashboard_stats():
    """Aggregate numbers for the admin dashboard cards -- kept as one
    open connection since several small queries build one result."""
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """SELECT COUNT(DISTINCT b.id) AS total_bookings,
                       COALESCE(SUM(bi.quantity), 0) AS total_visitors,
                       COUNT(DISTINCT b.id) FILTER (WHERE b.created_at::date = CURRENT_DATE) AS today_bookings,
                       COALESCE(SUM(b.total_price), 0) AS total_revenue
                   FROM bookings b LEFT JOIN booking_items bi ON bi.booking_id = b.id"""
            )
            stats = cur.fetchone()
            cur.execute("SELECT * FROM bookings ORDER BY created_at DESC LIMIT 1")
            stats["latest_booking"] = cur.fetchone()
            cur.execute("""SELECT COUNT(*) AS n FROM bookings
                           WHERE date_trunc('month', created_at) = date_trunc('month', CURRENT_DATE)""")
            stats["month_bookings"] = cur.fetchone()["n"]
            cur.execute("SELECT COUNT(*) AS n FROM ratings WHERE status = 'pending'")
            stats["pending_ratings"] = cur.fetchone()["n"]
            cur.execute("SELECT COUNT(*) AS n FROM adoptions WHERE status = 'pending'")
            stats["pending_adoptions"] = cur.fetchone()["n"]
            cur.execute("SELECT COUNT(*) AS n FROM events WHERE active = TRUE AND start_at >= CURRENT_TIMESTAMP")
            stats["upcoming_events"] = cur.fetchone()["n"]
            return stats
    finally:
        conn.close()


def get_booking_chart_data(days=14):
    """Bookings/day (chart 1) + bookings & visitors by ticket type (2/3)."""
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """SELECT to_char(d, 'YYYY-MM-DD') AS day, COALESCE(COUNT(b.id), 0)::int AS bookings
                   FROM generate_series(CURRENT_DATE - (%s - 1) * INTERVAL '1 day', CURRENT_DATE, INTERVAL '1 day') d
                   LEFT JOIN bookings b ON b.created_at::date = d::date GROUP BY d ORDER BY d""",
                (days,),
            )
            by_day = cur.fetchall()
            cur.execute(
                """SELECT t.name_en, t.name_ar, COUNT(DISTINCT b.id)::int AS bookings,
                       COALESCE(SUM(bi.quantity), 0)::int AS visitors
                   FROM booking_items bi JOIN bookings b ON b.id = bi.booking_id
                   JOIN tickets t ON t.id = bi.ticket_id
                   GROUP BY t.id, t.name_en, t.name_ar ORDER BY bookings DESC"""
            )
            return {"by_day": by_day, "by_ticket": cur.fetchall()}
    finally:
        conn.close()


def get_revenue_chart_data(days=14):
    return _fetch(
        """SELECT to_char(d, 'YYYY-MM-DD') AS day, COALESCE(SUM(b.total_price), 0)::float AS revenue
           FROM generate_series(CURRENT_DATE - (%s - 1) * INTERVAL '1 day', CURRENT_DATE, INTERVAL '1 day') d
           LEFT JOIN bookings b ON b.created_at::date = d::date GROUP BY d ORDER BY d""",
        (days,),
    )


def get_adoption_chart_data():
    return _fetch(
        """SELECT an.name_en, an.name_ar, COUNT(ad.id)::int AS requests FROM animals an
           LEFT JOIN adoptions ad ON ad.animal_id = an.id
           GROUP BY an.id, an.name_en, an.name_ar ORDER BY requests DESC"""
    )


def get_rating_chart_data():
    return _fetch(
        """SELECT s.star, COALESCE(COUNT(r.id), 0)::int AS n FROM generate_series(1, 5) AS s(star)
           LEFT JOIN ratings r ON r.rating = s.star GROUP BY s.star ORDER BY s.star"""
    )


def get_report_data(start_date=None, end_date=None, ticket_id=None, event_id=None, status=None):
    """Build the 7 admin reports (bookings, visitors, revenue, ticket
    types, events, adoptions, ratings), honoring optional filters.
    `event_id` only affects the events report -- events aren't tied to
    a booking date range."""
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            where, params = [], []
            if start_date:
                where.append("b.created_at::date >= %s"); params.append(start_date)
            if end_date:
                where.append("b.created_at::date <= %s"); params.append(end_date)
            if status:
                where.append("b.status = %s"); params.append(status)
            if ticket_id:
                where.append("bi.ticket_id = %s"); params.append(ticket_id)
            where_sql = ("WHERE " + " AND ".join(where)) if where else ""

            cur.execute(
                f"""SELECT b.booking_code, b.full_name, b.email, b.phone, b.visit_date,
                       b.status, b.total_price, b.created_at,
                       t.name_en AS ticket_name_en, t.name_ar AS ticket_name_ar, bi.quantity
                    FROM bookings b JOIN booking_items bi ON bi.booking_id = b.id
                    JOIN tickets t ON t.id = bi.ticket_id
                    {where_sql} ORDER BY b.created_at DESC""",
                params,
            )
            bookings_rows = cur.fetchall()

            by_ticket = {}
            for r in bookings_rows:
                key = (r["ticket_name_en"], r["ticket_name_ar"])
                agg = by_ticket.setdefault(key, {"bookings": 0, "visitors": 0, "revenue": 0})
                agg["bookings"] += 1
                agg["visitors"] += r["quantity"]
                agg["revenue"] += r["total_price"]
            ticket_type_report = [{"name_en": k[0], "name_ar": k[1], **v} for k, v in by_ticket.items()]

            event_where = "WHERE ev.id = %s" if event_id else ""
            cur.execute(
                f"""SELECT ev.id, ev.title_en, ev.title_ar, ev.start_at, ev.end_at, ev.active,
                       COUNT(et.ticket_id) AS linked_tickets
                    FROM events ev LEFT JOIN event_tickets et ON et.event_id = ev.id
                    {event_where} GROUP BY ev.id ORDER BY ev.start_at""",
                (event_id,) if event_id else (),
            )
            events_report = cur.fetchall()

            cur.execute(
                """SELECT ad.adoption_code, ad.adopter_name, ad.email, ad.status, ad.price, ad.created_at,
                       an.name_en AS animal_name_en, an.name_ar AS animal_name_ar
                   FROM adoptions ad JOIN animals an ON an.id = ad.animal_id ORDER BY ad.created_at DESC"""
            )
            adoptions_report = cur.fetchall()

            cur.execute("SELECT name, rating, comment, status, created_at FROM ratings ORDER BY created_at DESC")
            ratings_report = cur.fetchall()

            return {
                "bookings": bookings_rows,
                "totals": {
                    "total_bookings": len(bookings_rows),
                    "total_visitors": sum(r["quantity"] for r in bookings_rows),
                    "total_revenue": sum(r["total_price"] for r in bookings_rows),
                },
                "by_ticket_type": ticket_type_report,
                "events": events_report,
                "adoptions": adoptions_report,
                "ratings": ratings_report,
            }
    finally:
        conn.close()


# ---------- ratings ---------------------------------------------------------
def create_rating(data):
    """Insert with status='pending' (moderation workflow)."""
    _write("INSERT INTO ratings (name, rating, comment, status) VALUES (%s, %s, %s, 'pending')",
           (data["name"], data["rating"], data["comment"]))


def get_approved_ratings(limit=6):
    return _fetch("SELECT * FROM ratings WHERE status = 'approved' ORDER BY created_at DESC LIMIT %s",
                  (limit,))


def get_all_ratings(status=None):
    if status:
        return _fetch("SELECT * FROM ratings WHERE status = %s ORDER BY created_at DESC", (status,))
    return _fetch("SELECT * FROM ratings ORDER BY created_at DESC")


def get_rating(rating_id):
    return _fetch("SELECT * FROM ratings WHERE id = %s", (rating_id,), one=True)


def update_rating_status(rating_id, status):
    _write("UPDATE ratings SET status = %s WHERE id = %s", (status, rating_id))


def delete_rating(rating_id):
    _write("DELETE FROM ratings WHERE id = %s", (rating_id,))


# ---------- animals & symbolic adoption --------------------------------------
def get_animals(status=None):
    """status=None returns everything (admin); pass 'available' for the
    public page."""
    if status:
        return _fetch("SELECT * FROM animals WHERE status = %s ORDER BY featured DESC, id", (status,))
    return _fetch("SELECT * FROM animals ORDER BY featured DESC, id")


def get_animal(animal_id):
    return _fetch("SELECT * FROM animals WHERE id = %s", (animal_id,), one=True)


def create_animal(data):
    _write(
        """INSERT INTO animals (name_en, name_ar, species_en, species_ar, age, gender,
               short_description_en, short_description_ar, description_en, description_ar,
               adoption_price, adoption_level, image_path, fallback_path, status, featured)
           VALUES (%(name_en)s, %(name_ar)s, %(species_en)s, %(species_ar)s, %(age)s, %(gender)s,
               %(short_description_en)s, %(short_description_ar)s, %(description_en)s, %(description_ar)s,
               %(adoption_price)s, %(adoption_level)s, %(image_path)s, %(fallback_path)s,
               %(status)s, %(featured)s)""",
        data,
    )


def update_animal(animal_id, data):
    _write(
        """UPDATE animals SET name_en=%(name_en)s, name_ar=%(name_ar)s, species_en=%(species_en)s,
               species_ar=%(species_ar)s, age=%(age)s, gender=%(gender)s,
               short_description_en=%(short_description_en)s, short_description_ar=%(short_description_ar)s,
               description_en=%(description_en)s, description_ar=%(description_ar)s,
               adoption_price=%(adoption_price)s, adoption_level=%(adoption_level)s,
               image_path=%(image_path)s, fallback_path=%(fallback_path)s, status=%(status)s,
               featured=%(featured)s, updated_at=CURRENT_TIMESTAMP WHERE id=%(id)s""",
        {**data, "id": animal_id},
    )


def toggle_animal_availability(animal_id):
    """Flip between 'available'/'unavailable'; `featured` is untouched."""
    _write(
        """UPDATE animals SET status = CASE WHEN status='available' THEN 'unavailable' ELSE 'available' END,
               updated_at = CURRENT_TIMESTAMP WHERE id = %s""",
        (animal_id,),
    )


def create_adoption(data):
    """Insert a symbolic-adoption request, status='pending'. Not a
    payment transaction -- Admin approves/cancels it later."""
    _write(
        """INSERT INTO adoptions (adoption_code, animal_id, adopter_name, email, phone,
               adoption_level, price, status)
           VALUES (%(adoption_code)s, %(animal_id)s, %(adopter_name)s, %(email)s, %(phone)s,
               %(adoption_level)s, %(price)s, 'pending')""",
        data,
    )


def get_adoption_by_code(adoption_code):
    return _fetch(
        """SELECT ad.*, an.name_en AS animal_name_en, an.name_ar AS animal_name_ar
           FROM adoptions ad JOIN animals an ON an.id = ad.animal_id WHERE ad.adoption_code = %s""",
        (adoption_code,), one=True,
    )


def get_all_adoptions(status=None):
    base = """SELECT ad.*, an.name_en AS animal_name_en, an.name_ar AS animal_name_ar
              FROM adoptions ad JOIN animals an ON an.id = ad.animal_id"""
    if status:
        return _fetch(base + " WHERE ad.status = %s ORDER BY ad.created_at DESC", (status,))
    return _fetch(base + " ORDER BY ad.created_at DESC")


def update_adoption_status(adoption_id, status):
    _write("UPDATE adoptions SET status = %s WHERE id = %s", (status, adoption_id))
