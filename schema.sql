-- Dobara chalana safe hai: jo table pehle se hai use chheda nahi jata.

CREATE TABLE IF NOT EXISTS reviews (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    filename   text NOT NULL,
    model      text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS issues (
    id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    review_id bigint NOT NULL REFERENCES reviews (id) ON DELETE CASCADE,
    line      integer,  -- NULL: Gemini ne aisi line batayi jo file me nahi thi
    severity  text NOT NULL CHECK (severity IN ('high', 'medium', 'low')),
    problem   text NOT NULL,
    fix       text NOT NULL
);

CREATE INDEX IF NOT EXISTS issues_review_id_idx ON issues (review_id);
