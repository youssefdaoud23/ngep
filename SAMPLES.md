# NGEP sample library

Open **Applications → Sample library**. Select Create sample and confirm. Each creates a separate editable draft; inventory also creates its own table. Nothing is automatically published or executed. No external credentials or services are required.

| Sample | Try this | Expected outcome |
| --- | --- | --- |
| Purchase request | Preview, then publish and run. Enter 500 or 1,200 in Amount; fill required fields and confirm on the second page. | Justification hidden below 1,000 and required at/above 1,000. Zero or negative amounts rejected server-side. Local submission only. |
| Inventory dashboard | Publish and Run. Open Stock entry and add a Hardware item with quantity 10, submit, then return to Overview or reopen runtime. | Initial six records and 190 units; after submission seven records and 200 units. Category chart and grid read the local demo table. |
| Approval routing | Inspect the visual graph, publish v1, simulate amount 50 and 1,200. Queue published run and inspect receipt. | Automatic approval below 1,000, manual review at/above it. Persistent run and trace when queued. |
| Incident routing | Simulate critical=true and false; publish and queue a run. | Immediate review for critical, normal queue otherwise. |

Use synthetic values. Workflow samples demonstrate routing decisions only; they do not send notifications, approve purchases, alter real inventory, or trigger SAP/n8n. Run inputs/results persist locally. Existing sample copies and records are not overwritten by creating another copy.
