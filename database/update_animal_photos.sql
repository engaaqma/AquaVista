-- Run this once against an EXISTING database whose `animals` table was
-- already seeded (so the INSERT ... WHERE NOT EXISTS in database.sql
-- will not re-run). It only updates image_path for the 5 known
-- adoption animals by name -- it does not touch anything else.
--
-- Usage: psql -d <your_db_name> -f database/update_animal_photos.sql

UPDATE animals SET image_path = 'https://images.unsplash.com/photo-1518467166778-b88f373ffec7?auto=format&fit=crop&w=1600&q=80'
WHERE name_en = 'Luna';

UPDATE animals SET image_path = 'https://images.unsplash.com/photo-1686080187825-8068e1b1ae1c?auto=format&fit=crop&w=1600&q=80'
WHERE name_en = 'Naya';

UPDATE animals SET image_path = 'https://images.unsplash.com/photo-1784978516675-8daa424836f5?auto=format&fit=crop&w=1600&q=80'
WHERE name_en = 'Marina';

UPDATE animals SET image_path = 'https://images.unsplash.com/photo-1681459460158-1cdbff479191?auto=format&fit=crop&w=1600&q=80'
WHERE name_en = 'Aqua';

UPDATE animals SET image_path = 'https://images.unsplash.com/photo-1613779907266-f85db34edae5?auto=format&fit=crop&w=1600&q=80'
WHERE name_en = 'Coral';
