# Demo transcripts

Recorded with `python scripts/demo.py --out demo/transcripts.md` against the
local OpenAI-compatible endpoint. State lines come from the graph, not the
model's prose.

## ambiguous

**User:** find cable gland pg16

**Agent:** I found 2 close matches for **“cable gland pg16”**. Which product do you mean? Reply with a name or an id.

- **P-0017** – Cable Gland PG16 – MYR 1.30 PCS – *Nylon, PG16 thread, IP68 when correctly torqued* (stock: 700)  
- **P-0018** – Cable Gland PG16 – MYR 1.55 PCS – *Brass, PG16 thread, nickel plated, IP68* (stock: 350)

**User:** the brass one

**Agent:** **Cable Gland PG16** – P-0018 – MYR 1.55 PCS – stock: 350.

**User:** show my shortlist

**Agent:** Your shortlist is currently empty.Let me know if you’d like to add any items to your shortlist.

State selected: `P-0018`


## multiturn

**User:** add 5 of FST-HB-M12X50 and 3 of wd40

**Agent:** Added to shortlist:

- **Hex Bolt M12 x 50 mm** (P-0001) – 5 pcs @ MYR 1.85 each, stock 420  
- **WD‑40 / 400 ML** (P-0055) – 3 pcs @ MYR 24.00 each, stock 260

**User:** add 2 more of the hex bolt

**Agent:** Updated shortlist:

- **Hex Bolt M12 x 50 mm** (P-0001) – 7 pcs @ MYR 1.85 each, stock 420  
- **WD‑40 / 400 ML** (P-0055) – 3 pcs @ MYR 24.00 each, stock 260

**User:** show my shortlist

**Agent:** **Your shortlist**

- **Hex Bolt M12 x 50 mm** (P-0001) – 7 pcs @ MYR 1.85 each, stock 420  
- **WD‑40 / 400 ML** (P-0055) – 3 pcs @ MYR 24.00 each, stock 260

State shortlist: `[{"id": "P-0001", "code": "FST-HB-M12X50", "name": "Hex Bolt M12 x 50mm", "price": 1.85, "currency": "MYR", "uom": "PCS", "quantity": 7}, {"id": "P-0055", "code": "Multi Purpose Lubricant Spray", "name": "WD-40/400ML", "price": 24.0, "currency": "MYR", "uom": "PCS", "quantity": 3}]`

State selected: `P-0055`


## error

**User:** add 0 of FST-HB-M12X50

**Agent:** The quantity must be a positive whole number. How many pcs of **Hex Bolt M12 × 50 mm (P‑0001)** would you like to add?

**User:** add 2 of P-9999

**Agent:** I couldn’t find a product with the ID **P‑9999**. Could you check the code and let me know the correct product ID you’d like to add?

State selected: `P-0056`
