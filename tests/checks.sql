-- Only used in the isolated, rolled-back check.cjs transaction.
INSERT INTO customers VALUES ('odoo:95','preview@example.invalid'), ('C1','retired@example.invalid');
DO $$
DECLARE a record; b record; c record; d record;
BEGIN
 EXECUTE $q$EXECUTE audit('{"run":"1","requestId":"one-event","summary":{"source":"desk"}}')$q$ INTO a;
 EXECUTE $q$EXECUTE audit('{"run":"2","requestId":"one-event","summary":{"source":"desk"}}')$q$ INTO b;
 ASSERT NOT a.duplicate AND a.logged IS NOT NULL AND a.ticket IS NULL;
 ASSERT b.duplicate AND b.logged IS NULL AND b.ticket IS NULL;
 ASSERT (SELECT count(*) FROM agent_execution_logs)=1 AND (SELECT count(*) FROM shopdesk_event_receipts)=1;
 EXECUTE $q$EXECUTE audit('{"run":"3","requestId":"other","summary":{"source":"gateway"},"customer":"odoo:95","draft":"Never send","state":"pending"}')$q$ INTO c;
 EXECUTE $q$EXECUTE audit('{"run":"4","requestId":"legacy","summary":{"source":"gateway"},"customer":"C1","draft":"Never send","state":"pending"}')$q$ INTO d;
 ASSERT c.ticket IS NULL AND d.ticket IS NULL AND (SELECT count(*) FROM customer_support_tickets)=0;
 INSERT INTO customer_support_tickets(id,recipient,draft) OVERRIDING SYSTEM VALUE VALUES(-51,'preview@example.invalid','Never send');
 EXECUTE $q$EXECUTE claim('{"ticket":-51,"recipient":"preview@example.invalid","draft":"Never send","decision":"approve","reviewer":"staff"}')$q$ INTO a;
 ASSERT a.state='no_match';
 EXECUTE $q$EXECUTE claim('{"ticket":-51,"recipient":"preview@example.invalid","draft":"Never send","decision":"reject","reviewer":"staff"}')$q$ INTO b;
 ASSERT b.state='rejected';
 EXECUTE $q$EXECUTE claim('{"ticket":-51,"recipient":"preview@example.invalid","draft":"Never send","decision":"reject","reviewer":"staff"}')$q$ INTO c;
 ASSERT c.state='no_match' AND (SELECT count(*) FROM approval_records)=1;
END $$;
