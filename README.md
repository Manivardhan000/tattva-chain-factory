# Tattva Chain | Factory Edition

**Track an ingredient from the supplier’s delivery to the finished packs that reached a distributor.**

Tattva Chain is a batch-tracking and recall application for packaged-food manufacturers. It connects raw materials, production batches, quality approvals, and shipments. If a supplier flags a problem, the factory can find which products used that ingredient, how much stock is still on hand, and who received the rest.

## A real-world example

Imagine a spice manufacturer in Hyderabad receives 5 kg of chilli under lot number `CH-17`. The factory uses that chilli in two products.

| Product | Ingredients used | Packs produced | Packs dispatched |
| --- | --- | ---: | ---: |
| Masala blend · `MAS-01` | 2 kg of `CH-17` chilli and 1 kg of cumin | 60 | 20 |
| Chilli powder · `MAS-02` | 2 kg of `CH-17` chilli | 40 | 0 |

A few days later, the supplier reports a quality issue with `CH-17`. The quality manager searches for that lot in **Trace & recall** and can account for:

- **1 kg of raw chilli** still in the warehouse.
- **80 finished packs** still at the factory, across two batches.
- **20 dispatched packs**, along with the shipment ID and distributor’s contact details.

The manager can place the affected stock on hold and give the dispatch team a list of shipments to follow up. If the distributor returns 8 packs, the recall record shows **8 returned and 12 still to account for**.

## How the factory uses it

| Stage | What staff do in Tattva Chain |
| --- | --- |
| **Receive ingredients** | Record the supplier, material, lot number, and weight received. |
| **Produce a batch** | Record which lots went into the batch, how much of each was used, and how many packs were produced. One ingredient lot can feed several batches, and one batch can use several ingredients. |
| **Approve quality** | Record the inspection result and attach a lab report when available. The approval stays linked to the batch and the person who approved it. |
| **Dispatch an order** | Enter the distributor, contact details, batch, and quantity. The app checks stock availability, quality approval, and hold status before accepting the shipment. |
| **Investigate a problem** | Search an ingredient lot to find affected products, or search a finished batch to find its ingredients and suppliers. Export the results as a CSV. |
| **Manage a recall** | Place affected stock on hold, record distributor acknowledgements, and track returned quantities. |

Staff can also import purchase, production, and dispatch records from Excel. The included `examples/Factory-drill.xlsx` workbook contains the sample chilli and masala batches for a practice recall.

## Practical use cases

- **Supplier quality alert.** Find every recorded product that used a flagged ingredient, even when the factory used it in different recipes.
- **Retailer complaint.** Start with the batch number on a packet and trace backwards to the supplier lots and quality approval.
- **Mock recall.** Give the quality team a lot number and see how quickly they can account for warehouse stock and shipments. A practice trace leaves stock available.
- **Shipment control.** Prevent staff from recording a dispatch against held stock, an unreleased batch, or a quantity greater than the available balance.
- **QR batch lookup.** Print a label that customers or retailers can scan to see the product, batch ID, and current status. Distributor contacts and lab reports stay in the staff workspace.

## How the records are protected

Production, quality, dispatch, and viewing staff have separate access roles. Each factory event records who submitted it and when. The factory server digitally signs the event and links it to the previous record. An audit can then detect changes to the saved history.

This edition uses one trusted signing server. Staff remain responsible for checking physical deliveries, inspecting products, contacting distributors, and confirming what actually comes back.

## Why it matters to a manufacturer

A factory may already have a purchase sheet showing which ingredients arrived, a production sheet showing what was made, and a dispatch sheet showing what left. During a recall, the hard part is connecting a specific supplier lot to a specific shipment. **Tattva Chain captures those links as the work happens.**

Its strongest fit is a packaged-food manufacturer that uses shared ingredients across several products and sells through multiple distributors. A useful pilot is to choose one recent supplier lot and trace it using both the factory’s usual records and Tattva Chain. Compare how long each trace takes, how much stock the team can account for, and whether every affected distributor can be identified.

The current edition supports a single factory, with raw materials measured in grams and finished goods counted in packs.

## Technology

Python · FastAPI · SQLite · HTML · CSS · JavaScript · SHA-256 hashing · Ed25519 digital signatures · openpyxl · ReportLab

**Live demo:** [Open Tattva Chain Factory Edition](https://tattva-chain-factory.onrender.com/)

Explore the product traceability dashboard, or [open the factory workspace](https://tattva-chain-factory.onrender.com/factory) and sign in with your staff access key to manage batches, shipments, and recalls.
