# ShopDesk

A customer asks whether an item is available and when their order will arrive. The answers usually sit in different parts of Odoo. ShopDesk brings them together so the person answering can see what’s in stock, check the latest shipment update and draft a reply from the same screen.

Five agents share one n8n workflow. A supervisor picks the specialists needed for each question and checks their answers against Odoo. The language model runs locally through Ollama.

## Features:

- **Products and freight services** — The Product Analyst looks up items by SKU, compares list prices and lists the freight options the business offers.
- **Inventory** — The Inventory Planner shows how much stock is on hand, how much is free to sell and which items have fallen below their reorder levels.
- **Orders and shipments** — The Order Analyst checks sales orders, tracks published shipments and flags deliveries that have passed their expected arrival date.
- **Customer support** — The Support Agent summarizes open tickets and inquiries, then drafts replies using approved information. Staff review outgoing email before it’s sent.
- **Daily report** — One summary covers the previous day’s confirmed sales, stock levels, overdue shipments and open support requests.

Each answer shows when Odoo was checked and which agents took part. If a record is missing, ShopDesk says what it couldn’t verify. Repeated questions within a minute share a result, so a second click doesn’t start another run.
