-- =============================================================
-- AquaVista Water Park -- Database Schema (v2.0)
-- Run: createdb aquavista_db
-- Then: psql -d aquavista_db -f database/database.sql
--
-- This script is SAFE TO RE-RUN. It uses IF NOT EXISTS / ON
-- CONFLICT / conditional DO blocks everywhere, and it MIGRATES
-- existing bookings data instead of dropping it.
-- =============================================================

-- =========================================================
-- Table: admin (unchanged structure, hashed password only)
-- =========================================================
CREATE TABLE IF NOT EXISTS admin (
    id       SERIAL PRIMARY KEY,
    username VARCHAR(50)  UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL
);

INSERT INTO admin (username, password)
VALUES ('admin', 'REPLACE_WITH_YOUR_OWN_WERKZEUG_HASH')
ON CONFLICT (username) DO NOTHING;

-- =========================================================
-- Table: tickets
-- =========================================================
CREATE TABLE IF NOT EXISTS tickets (
    id SERIAL PRIMARY KEY,
    name_en VARCHAR(100) UNIQUE NOT NULL,
    name_ar VARCHAR(100) NOT NULL,
    description_en TEXT NOT NULL,
    description_ar TEXT NOT NULL,
    base_price NUMERIC(10,2) NOT NULL CHECK (base_price >= 0),
    discount_percent NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (discount_percent >= 0 AND discount_percent <= 100),
    is_premium BOOLEAN NOT NULL DEFAULT FALSE,
    is_family BOOLEAN NOT NULL DEFAULT FALSE,
    is_educational BOOLEAN NOT NULL DEFAULT FALSE,
    is_event_ticket BOOLEAN NOT NULL DEFAULT FALSE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Seed the four mandatory ticket types (section 5.1 of the spec).
-- Prices use the NEW rules only -- the old 60/220/120 values are gone.
INSERT INTO tickets (name_en, name_ar, description_en, description_ar, base_price, discount_percent, is_premium, is_family, is_educational)
VALUES
    ('Standard', 'قياسية', 'General park access for one visitor.', 'دخول عام للحديقة لزائر واحد.', 10.00, 0,  FALSE, FALSE, FALSE),
    ('Premium',  'بريميوم', 'Full access with priority perks for one visitor.', 'دخول شامل مع مزايا أولوية لزائر واحد.', 20.00, 0,  TRUE,  FALSE, FALSE),
    ('Family',   'عائلية', 'Discounted per-person rate for family groups.', 'سعر مخفض للفرد ضمن المجموعات العائلية.', 10.00, 20, FALSE, TRUE,  FALSE),
    ('Educational', 'تعليمية', 'Discounted per-person rate for school and educational groups.', 'سعر مخفض للفرد للمجموعات المدرسية والتعليمية.', 10.00, 80, FALSE, FALSE, TRUE)
ON CONFLICT (name_en) DO NOTHING;

-- =========================================================
-- Table: attractions (the park's rides / games)
-- =========================================================
CREATE TABLE IF NOT EXISTS attractions (
    id SERIAL PRIMARY KEY,
    name_en VARCHAR(120) UNIQUE NOT NULL,
    name_ar VARCHAR(120) NOT NULL,
    description_en TEXT NOT NULL,
    description_ar TEXT NOT NULL,
    zone VARCHAR(50) NOT NULL,
    age_limit INTEGER,
    difficulty VARCHAR(30),
    image_path VARCHAR(255),
    fallback_path VARCHAR(255),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- =========================================================
-- Table: ticket_attractions (many-to-many)
-- =========================================================
CREATE TABLE IF NOT EXISTS ticket_attractions (
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    attraction_id INTEGER NOT NULL REFERENCES attractions(id) ON DELETE CASCADE,
    PRIMARY KEY (ticket_id, attraction_id)
);

-- Seed the attractions that already existed as static HTML on the
-- /attractions page, now made database-driven and admin-manageable
-- (spec 7 / 10). Content/names are unchanged from the previous page --
-- only the storage moved from HTML into PostgreSQL.
INSERT INTO attractions (name_en, name_ar, description_en, description_ar, zone, age_limit, difficulty, image_path, fallback_path)
VALUES
    ('Ocean Rush', 'أوشن راش',
     'A fast-paced water slide built for thrill seekers, with sharp drops and tight curves that deliver a rush of adrenaline from start to finish, fully supervised by the safety team.',
     'منزلق مائي سريع مصمم لعشاق الإثارة، بارتفاعات وانحناءات حادة تمنحك دفعة أدرينالين من البداية للنهاية، تحت إشراف كامل من فريق السلامة.',
     'adventure', 12, 'high', 'images/attractions/ocean-rush.jpg', 'images/fallback.jpg'),
    ('Family Wave', 'فاميلي ويف',
     'A large artificial wave area that safely recreates real ocean waves, suitable for every member of the family from children to adults.',
     'منطقة أمواج صناعية واسعة تحاكي أمواج البحر الحقيقية بأمان، مناسبة لجميع أفراد العائلة من الصغار إلى الكبار.',
     'waves', 6, 'medium', 'images/attractions/family-wave.jpg', 'images/fallback.jpg'),
    ('Kids Splash', 'كيدز سبلاش',
     'A dedicated water area for young children with a safe water depth and colorful play features under constant supervision for a fully safe and fun experience.',
     'منطقة مائية مخصصة للأطفال الصغار بعمق مياه آمن وألعاب ملونة تحت مراقبة مستمرة لضمان تجربة ممتعة وآمنة تمامًا.',
     'kids', 3, 'easy', 'images/attractions/kids-splash.jpg', 'images/fallback.jpg'),
    ('Aqua Tower', 'أكوا تاور',
     'A massive water tower with several slides at different thrill levels, from calm to intense, so every visitor finds a ride that matches their adventure level.',
     'برج مائي ضخم يضم عدة منزلقات بمستويات إثارة مختلفة، من الهادئة إلى الأكثر حدة، ليجد كل زائر ما يناسب مستوى مغامرته.',
     'slides', 10, 'high', 'images/attractions/aqua-tower.jpg', 'images/fallback.jpg'),
    ('Lazy River', 'ليزي ريفر',
     'A relaxing float along a circular water river surrounded by landscaped scenery, perfect for unwinding with the family away from the busier slides.',
     'رحلة استرخاء هادئة عبر نهر مائي دائري محاط بالمناظر الطبيعية، مثالية لقضاء وقت هادئ مع العائلة بعيدًا عن صخب المنزلقات.',
     'family', NULL, 'easy', 'images/attractions/lazy-river.jpg', 'images/fallback.jpg'),
    ('Tidal Zone', 'تايدل زون',
     'A large wave pool that recreates the real feel of ocean waves, with gradually varying depths to suit different swimming levels.',
     'مسبح أمواج كبير بتجربة محاكاة أمواج البحر الحقيقية، مع مناطق متدرجة العمق تناسب مختلف مستويات السباحة.',
     'waves', 8, 'medium', 'images/attractions/tidal-zone.jpg', 'images/fallback.jpg')
ON CONFLICT (name_en) DO NOTHING;

-- Link every seeded attraction to the four general-admission ticket
-- types. Nothing in the spec restricts a specific ride to a specific
-- ticket (spec 0: don't invent booking-behaviour restrictions that
-- were not specified), so the simplest compatible default is full
-- access for Standard/Premium/Family/Educational; Admin can narrow
-- this per-attraction later from /admin/attractions.
INSERT INTO ticket_attractions (ticket_id, attraction_id)
SELECT t.id, a.id
FROM tickets t
CROSS JOIN attractions a
WHERE t.is_event_ticket = FALSE
ON CONFLICT DO NOTHING;

-- =========================================================
-- Table: events
-- =========================================================
CREATE TABLE IF NOT EXISTS events (
    id SERIAL PRIMARY KEY,
    title_en VARCHAR(150) NOT NULL,
    title_ar VARCHAR(150) NOT NULL,
    description_en TEXT NOT NULL,
    description_ar TEXT NOT NULL,
    location VARCHAR(150),
    start_at TIMESTAMP NOT NULL,
    end_at TIMESTAMP NOT NULL,
    image_path VARCHAR(255),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (end_at > start_at)
);

-- =========================================================
-- Table: event_tickets (many-to-many)
-- =========================================================
CREATE TABLE IF NOT EXISTS event_tickets (
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    PRIMARY KEY (event_id, ticket_id)
);

-- Seed demo events (spec 10.1). Dates are relative to CURRENT_DATE so
-- the calendar and the "this week" announcement always have something
-- to show, regardless of when the app is actually run. These are
-- clearly demo/sample events for the project, not real listed events.
INSERT INTO events (title_en, title_ar, description_en, description_ar, location, start_at, end_at, image_path)
SELECT * FROM (VALUES
    ('Friendly Dolphin Show', 'عرض الدلفين الودود',
     'A live show at the marine theater where our dolphins perform playful, safe tricks with their trainers while a guide explains dolphin behavior.',
     'عرض حي في المسرح البحري تقدّم فيه الدلافين حركات لعب آمنة مع مدربيها، مع شرح مبسط عن سلوك الدلافين.',
     'Marine Theater',
     (CURRENT_DATE + 3)::timestamp + TIME '11:00', (CURRENT_DATE + 3)::timestamp + TIME '11:45',
     'images/marine/dolphin.jpg'),
    ('Family Water Day', 'يوم العائلة المائي',
     'A full day of family activities across the park with group games at the wave pool and special offers for family tickets.',
     'يوم كامل من الأنشطة العائلية في أنحاء الحديقة مع ألعاب جماعية عند مسبح الأمواج وعروض خاصة لتذاكر العائلة.',
     'Main Wave Pool',
     (CURRENT_DATE + 10)::timestamp + TIME '10:00', (CURRENT_DATE + 10)::timestamp + TIME '18:00',
     'images/attractions/family-wave.jpg'),
    ('Marine Discovery Day', 'يوم اكتشاف الحياة البحرية',
     'An educational day with guided tours of the marine-life zone, short talks about ocean creatures, and activities for school groups.',
     'يوم تعليمي يتضمن جولات إرشادية في منطقة الحياة البحرية، ونبذات قصيرة عن كائنات البحر، وأنشطة للمجموعات المدرسية.',
     'Marine Life Zone',
     (CURRENT_DATE + 20)::timestamp + TIME '09:30', (CURRENT_DATE + 20)::timestamp + TIME '15:00',
     'images/marine/turtle.jpg'),
    ('Mawlid Festival', 'فعالية المولد النبوي',
     'A festive evening at the park with decorations, family entertainment, and light refreshments to mark the occasion.',
     'أمسية احتفالية في الحديقة مع زينة وفعاليات ترفيهية للعائلة ومرطبات خفيفة بمناسبة المولد النبوي.',
     'Central Plaza',
     (CURRENT_DATE - 5)::timestamp + TIME '17:00', (CURRENT_DATE - 5)::timestamp + TIME '21:00',
     'images/attractions/tidal-zone.jpg')
) AS v(title_en, title_ar, description_en, description_ar, location, start_at, end_at, image_path)
WHERE NOT EXISTS (SELECT 1 FROM events);

-- Link every seeded event to the general-admission ticket types, same
-- default reasoning as ticket_attractions above (spec 0: don't invent
-- restrictions the spec did not state); Admin can narrow this later
-- from /admin/events.
INSERT INTO event_tickets (event_id, ticket_id)
SELECT e.id, t.id
FROM events e
CROSS JOIN tickets t
WHERE t.is_event_ticket = FALSE
ON CONFLICT DO NOTHING;

-- =========================================================
-- Table: bookings
-- IMPORTANT: this section MIGRATES the existing table instead
-- of dropping it, per spec 3.1/4.7 ("migration آمن يحافظ على
-- البيانات بدل حذفها عشوائيًا").
-- =========================================================
CREATE TABLE IF NOT EXISTS bookings (
    id           SERIAL PRIMARY KEY,
    booking_code VARCHAR(30)   UNIQUE NOT NULL,
    full_name    VARCHAR(100)  NOT NULL,
    phone        VARCHAR(30)   NOT NULL,
    email        VARCHAR(120)  NOT NULL,
    visit_date   DATE          NOT NULL,
    total_price  NUMERIC(10,2) NOT NULL CHECK (total_price >= 0),
    created_at   TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Add the new columns if this is an upgrade from the old schema.
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'pending';
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP;

-- Add the status CHECK constraint only if it does not already exist.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'bookings_status_check'
    ) THEN
        ALTER TABLE bookings
            ADD CONSTRAINT bookings_status_check
            CHECK (status IN ('pending', 'confirmed', 'cancelled', 'completed'));
    END IF;
END $$;

-- =========================================================
-- Table: booking_items (line items -- replaces the old flat
-- ticket_type/quantity columns on bookings)
-- =========================================================
CREATE TABLE IF NOT EXISTS booking_items (
    id SERIAL PRIMARY KEY,
    booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    event_id INTEGER REFERENCES events(id) ON DELETE SET NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(10,2) NOT NULL CHECK (unit_price >= 0),
    discount_percent NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (discount_percent >= 0 AND discount_percent <= 100),
    subtotal NUMERIC(10,2) NOT NULL CHECK (subtotal >= 0)
);

-- Migrate old bookings.ticket_type / bookings.quantity into
-- booking_items, ONLY if those legacy columns still exist and
-- ONLY for rows that have not been migrated yet.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'bookings' AND column_name = 'ticket_type'
    ) THEN
        INSERT INTO booking_items (booking_id, ticket_id, quantity, unit_price, discount_percent, subtotal)
        SELECT b.id, t.id, b.quantity, b.total_price / b.quantity, t.discount_percent, b.total_price
        FROM bookings b
        JOIN tickets t ON t.name_en = b.ticket_type
        WHERE NOT EXISTS (
            SELECT 1 FROM booking_items bi WHERE bi.booking_id = b.id
        );

        ALTER TABLE bookings DROP COLUMN ticket_type;
        ALTER TABLE bookings DROP COLUMN quantity;
    END IF;
END $$;

-- =========================================================
-- Table: marine_facts ("هل تعلم؟")
-- =========================================================
CREATE TABLE IF NOT EXISTS marine_facts (
    id SERIAL PRIMARY KEY,
    fact_ar TEXT NOT NULL,
    fact_en TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO marine_facts (fact_ar, fact_en)
SELECT * FROM (VALUES
    ('قلب الأخطبوط لديه ثلاثة قلوب تضخ الدم الأزرق.', 'An octopus has three hearts pumping blue blood.'),
    ('قنديل البحر موجود منذ أكثر من 500 مليون سنة.', 'Jellyfish have existed for more than 500 million years.'),
    ('يمكن لسمك القرش اكتشاف نقطة دم واحدة في مليون نقطة ماء.', 'A shark can detect a single drop of blood in a million drops of water.')
) AS v(fact_ar, fact_en)
WHERE NOT EXISTS (SELECT 1 FROM marine_facts);

-- =========================================================
-- Table: ratings
-- =========================================================
CREATE TABLE IF NOT EXISTS ratings (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (status IN ('pending', 'approved', 'hidden'))
);

-- =========================================================
-- Table: animals
-- =========================================================
CREATE TABLE IF NOT EXISTS animals (
    id SERIAL PRIMARY KEY,
    name_en VARCHAR(100) UNIQUE NOT NULL,
    name_ar VARCHAR(100) NOT NULL,
    species_en VARCHAR(100) NOT NULL,
    species_ar VARCHAR(100) NOT NULL,
    age INTEGER,
    gender VARCHAR(30),
    short_description_en TEXT NOT NULL,
    short_description_ar TEXT NOT NULL,
    description_en TEXT NOT NULL,
    description_ar TEXT NOT NULL,
    adoption_price NUMERIC(10,2) NOT NULL CHECK (adoption_price >= 0),
    adoption_level VARCHAR(50) NOT NULL DEFAULT 'basic',
    image_path VARCHAR(255),
    fallback_path VARCHAR(255),
    status VARCHAR(20) NOT NULL DEFAULT 'available',
    featured BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (status IN ('available', 'unavailable', 'featured'))
);

-- =========================================================
-- Table: adoptions (symbolic adoption only -- not a payment)
-- =========================================================
CREATE TABLE IF NOT EXISTS adoptions (
    id SERIAL PRIMARY KEY,
    adoption_code VARCHAR(40) UNIQUE NOT NULL,
    animal_id INTEGER NOT NULL REFERENCES animals(id),
    adopter_name VARCHAR(100) NOT NULL,
    email VARCHAR(120) NOT NULL,
    phone VARCHAR(30) NOT NULL,
    adoption_level VARCHAR(50) NOT NULL,
    price NUMERIC(10,2) NOT NULL CHECK (price >= 0),
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (status IN ('pending', 'approved', 'cancelled'))
);

-- Seed the five symbolic-adoption animals from spec 9.3, with the
-- exact suggested adoption prices. These are editable from
-- /admin/animals afterwards -- this is only the starting data.
-- NOTE: adoption-card photos are intentionally different images from
-- the general species-education photos in static/images/marine/ (used
-- on the "الحياة البحرية" page's species cards), so no two animals --
-- and no adoption card vs. education card -- ever show the same photo.
-- Each animal below is seeded with a distinct, free-to-use (Unsplash
-- License) photo URL as image_path; the local fallback.jpg (a neutral
-- brand placeholder) is kept as fallback_path in case a link ever
-- breaks. Swap any image_path from /admin/animals at any time --
-- external URLs and local static/... paths are both supported.
INSERT INTO animals (name_en, name_ar, species_en, species_ar, age, gender,
                      short_description_en, short_description_ar, description_en, description_ar,
                      adoption_price, adoption_level, image_path, fallback_path, status, featured)
SELECT * FROM (VALUES
    ('Luna', 'لونا', 'Sea Turtle', 'السلحفاة البحرية', 8, 'female',
     'A calm traveler who has crossed more of the ocean than most of us ever will.',
     'مسافرة هادئة قطعت من المحيط أكثر مما يقطعه معظمنا في حياته.',
     'Luna glides through the water with the unhurried patience of a creature that has learned to trust the current. She cannot tell you her story, but choosing to look after her is one way to help keep the sea she calls home a little safer.',
     'تتحرك لونا في الماء بصبر هادئ يميز كائنًا تعلّم أن يثق بالتيار. لا تستطيع أن تروي لك قصتها، لكن رعايتها طريقة بسيطة للمساهمة في حماية البحر الذي تسكنه.',
     15.00, 'basic', 'https://images.unsplash.com/photo-1518467166778-b88f373ffec7?auto=format&fit=crop&w=1600&q=80', 'images/fallback.jpg', 'available', TRUE),
    ('Naya', 'نايا', 'Dolphin', 'الدلفين', 5, 'female',
     'Playful, curious, and always the first to greet a new visitor.',
     'مرحة وفضولية، ودائمًا أول من يرحب بزائر جديد.',
     'Naya is known around the marine zone for her playful energy and the unique whistle she uses to greet familiar faces. Sponsoring her helps support the daily care her kind of curiosity deserves.',
     'تشتهر نايا في المنطقة البحرية بحيوتها المرحة وصفيرها المميز الذي ترحب به بالوجوه المألوفة. رعايتها الرمزية تساهم في دعم العناية اليومية التي يستحقها فضولها.',
     50.00, 'premium', 'https://images.unsplash.com/photo-1686080187825-8068e1b1ae1c?auto=format&fit=crop&w=1600&q=80', 'images/fallback.jpg', 'available', TRUE),
    ('Marina', 'مارينا', 'Seal', 'الفقمة', 6, 'female',
     'A gentle presence who loves nothing more than a quiet afternoon by the rocks.',
     'كائن هادئ لا شيء يسعدها أكثر من قيلولة هادئة قرب الصخور.',
     'Marina spends her afternoons resting by the rocks, watching the world go by with quiet curiosity. A symbolic adoption goes toward her care and toward marine-life awareness for every visitor who reads her story.',
     'تقضي مارينا فترة الظهيرة في الاستراحة قرب الصخور وهي تراقب العالم من حولها بفضول هادئ. التبني الرمزي يساهم في رعايتها وفي نشر الوعي بالحياة البحرية لكل زائر يقرأ قصتها.',
     30.00, 'standard', 'https://images.unsplash.com/photo-1784978516675-8daa424836f5?auto=format&fit=crop&w=1600&q=80', 'images/fallback.jpg', 'available', FALSE),
    ('Aqua', 'أكوا', 'Penguin', 'البطريق', 4, 'male',
     'Small, determined, and surprisingly fast when feeding time comes around.',
     'صغير الحجم، عنيد الطباع، وسريع بشكل مفاجئ عند موعد الطعام.',
     'Aqua waddles his way through the day with a determination that makes him a favorite among the keepers. Adopting him symbolically helps fund the daily care his colony receives.',
     'يقضي أكوا يومه بعزيمة تجعله المفضل لدى القائمين على رعايته. تبنيه رمزيًا يساهم في تمويل الرعاية اليومية لمجموعته.',
     35.00, 'standard', 'https://images.unsplash.com/photo-1681459460158-1cdbff479191?auto=format&fit=crop&w=1600&q=80', 'images/fallback.jpg', 'available', FALSE),
    ('Coral', 'كورال', 'Tropical Fish', 'سمكة استوائية', 2, 'unknown',
     'A flash of color that turns any tank into a small piece of the reef.',
     'ومضة لون تحوّل أي حوض إلى قطعة صغيرة من الشعاب المرجانية.',
     'Coral darts between the reef structures with the kind of energy only a small tropical fish can have. Every symbolic adoption helps keep her habitat clean and well cared for.',
     'تتنقل كورال بين تراكيب الشعاب المرجانية بطاقة لا تملكها إلا سمكة استوائية صغيرة. كل عملية تبنٍّ رمزي تساهم في الحفاظ على بيئتها نظيفة ومعتنى بها.',
     20.00, 'basic', 'https://images.unsplash.com/photo-1613779907266-f85db34edae5?auto=format&fit=crop&w=1600&q=80', 'images/fallback.jpg', 'available', FALSE)
) AS v(name_en, name_ar, species_en, species_ar, age, gender,
       short_description_en, short_description_ar, description_en, description_ar,
       adoption_price, adoption_level, image_path, fallback_path, status, featured)
WHERE NOT EXISTS (SELECT 1 FROM animals);

-- Seed a few approved ratings so the homepage testimonials section is
-- not empty on first run. These are clearly sample/demo entries, not
-- claims about real visitors -- Admin can hide or delete them from
-- /admin/ratings at any time.
INSERT INTO ratings (name, rating, comment, status)
SELECT * FROM (VALUES
    ('Sara', 5, 'A wonderful family day out -- the kids loved Kids Splash and the marine-life zone was a bonus.', 'approved'),
    ('Omar', 4, 'Great slides and friendly staff. The lazy river is perfect for relaxing after Ocean Rush.', 'approved'),
    ('Lina', 5, 'Booking was simple and the park itself is even better than the photos. We are already planning our next visit.', 'approved')
) AS v(name, rating, comment, status)
WHERE NOT EXISTS (SELECT 1 FROM ratings);

-- =========================================================
-- Indexes
-- =========================================================
CREATE INDEX IF NOT EXISTS idx_bookings_email_lower ON bookings (LOWER(email));
CREATE INDEX IF NOT EXISTS idx_bookings_created_at ON bookings (created_at);
CREATE INDEX IF NOT EXISTS idx_booking_items_booking_id ON booking_items (booking_id);
CREATE INDEX IF NOT EXISTS idx_events_start_at ON events (start_at);
CREATE INDEX IF NOT EXISTS idx_ratings_status ON ratings (status);
CREATE INDEX IF NOT EXISTS idx_animals_status ON animals (status);
