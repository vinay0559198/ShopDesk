-- Run as an authorized member of staff. The first two queries are metadata only.
SELECT created,run,summary->>'source' AS source,summary->'roles' AS specialists,
 summary->'dataSource'->>'database' AS db,summary->>'status' AS status,summary->'failed' AS failed
FROM agent_execution_logs WHERE summary->'dataSource'->>'database'='odoo_local' ORDER BY created DESC LIMIT 20;
SELECT run,count(*) AS audits FROM agent_execution_logs WHERE summary->'dataSource'->>'database'='odoo_local'
GROUP BY run HAVING count(*)>1;
SELECT created,summary->'report' AS report FROM agent_execution_logs
WHERE summary->'dataSource'->>'database'='odoo_local' AND summary->>'report' IS NOT NULL ORDER BY created DESC LIMIT 1;
-- Private review queue. Fetch recipient and draft only inside an authorized review session.
SELECT id,state,created FROM customer_support_tickets WHERE state IN ('pending','needs_review','sending','check Gmail') ORDER BY created;
SELECT ticket,decision,created FROM approval_records ORDER BY created DESC LIMIT 20;
