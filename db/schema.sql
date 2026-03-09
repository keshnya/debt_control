-- Postgres schema for Enter Group — Дебиторка

CREATE TABLE IF NOT EXISTS users (
    id                SERIAL PRIMARY KEY,
    name              TEXT NOT NULL,
    role              TEXT NOT NULL CHECK (role IN ('Администратор', 'Менеджер', 'Бухгалтерия')),
    telegram_chat_id  BIGINT UNIQUE NOT NULL,
    active            BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS partners (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    contact       TEXT,
    phone         TEXT,
    partner_type  TEXT,
    manager_name  TEXT,
    status        TEXT NOT NULL DEFAULT 'Активный',
    comment       TEXT
);

CREATE TABLE IF NOT EXISTS payments (
    id               SERIAL PRIMARY KEY,
    partner_id       INTEGER NOT NULL REFERENCES partners(id) ON DELETE CASCADE,
    partner_name     TEXT NOT NULL,
    payment_type     TEXT NOT NULL, -- regular / service / invoice
    service          TEXT NOT NULL,
    amount           NUMERIC(18, 2) NOT NULL,
    pay_day          INTEGER,
    deadline         DATE NOT NULL,
    remind_days      INTEGER NOT NULL DEFAULT 3,
    status           TEXT NOT NULL DEFAULT 'Ожидается', -- Ожидается / Оплачено / Просрочено / Отложено
    paid_date        DATE,
    confirmed_by     TEXT,
    snoozed_until    DATE,
    manager_chat_id  BIGINT,
    manager_name     TEXT
);

CREATE TABLE IF NOT EXISTS payment_log (
    id          SERIAL PRIMARY KEY,
    payment_id  INTEGER NOT NULL REFERENCES payments(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    recipient   TEXT,
    message     TEXT,
    status      TEXT
);

CREATE INDEX IF NOT EXISTS idx_payments_deadline ON payments(deadline);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);
CREATE INDEX IF NOT EXISTS idx_payments_manager_chat_id ON payments(manager_chat_id);

