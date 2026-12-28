CREATE TABLE IF NOT EXISTS shopdesk_event_receipts (
 source text NOT NULL,
 event_id text NOT NULL,
 received timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(source,event_id)
);
