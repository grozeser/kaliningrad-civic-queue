CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE addresses (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    label text NOT NULL UNIQUE,
    point geometry(Point, 4326) NOT NULL
);

CREATE TABLE cases (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    address_id integer NOT NULL REFERENCES addresses(id),
    description text NOT NULL,
    category text,
    status text NOT NULL DEFAULT 'new' CHECK (status IN ('new','assigned','active','closed')),
    deadline timestamptz NOT NULL DEFAULT (now() + interval '72 hours'),
    version integer NOT NULL DEFAULT 1,
    CHECK ((status = 'new') = (category IS NULL))
);

CREATE TABLE events (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    case_id integer NOT NULL REFERENCES cases(id),
    status text NOT NULL,
    category text,
    kind text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX events_case ON events(case_id, id);

INSERT INTO addresses (label, point) VALUES
    ('Ленинский проспект, 30', ST_SetSRID(ST_MakePoint(20.5031,54.7138),4326)),
    ('Улица Черняховского, 15', ST_SetSRID(ST_MakePoint(20.5047,54.7199),4326)),
    ('Улица Фрунзе, 21', ST_SetSRID(ST_MakePoint(20.5276,54.7105),4326)),
    ('Московский проспект, 40', ST_SetSRID(ST_MakePoint(20.5099,54.7052),4326)),
    ('Улица Багратиона, 4', ST_SetSRID(ST_MakePoint(20.5083,54.6963),4326)),
    ('Площадь Победы, 1', ST_SetSRID(ST_MakePoint(20.4996,54.7209),4326));

WITH inserted AS (
    INSERT INTO cases (address_id, description, category, status) VALUES
    (1, 'После дождя на проезжей части появилась глубокая выбоина.', NULL, 'new'),
    (3, 'Вечером вдоль тротуара не горят фонари.', 'lighting', 'assigned'),
    (5, 'У контейнеров скопились пакеты с мусором.', 'waste', 'active')
    RETURNING id, status, category
)
INSERT INTO events (case_id, status, category, kind)
SELECT id, status, category, 'seeded' FROM inserted;
