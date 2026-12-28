-- ShopDesk audit storage. All business reads come from the Odoo adapter.
CREATE TABLE customers(id text PRIMARY KEY,email text UNIQUE NOT NULL);
CREATE TABLE customer_support_tickets(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,recipient text,draft text,state text DEFAULT 'pending',created timestamptz DEFAULT now());
CREATE TABLE approval_records(ticket bigint PRIMARY KEY REFERENCES customer_support_tickets,decision text,reviewer text,created timestamptz DEFAULT now());
CREATE TABLE agent_execution_logs(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,created timestamptz DEFAULT now(),run text,summary jsonb);
