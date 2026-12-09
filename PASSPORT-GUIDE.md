# Tattva Chain

A product passport you can open by scanning a QR label. An operator registers a product and records each handoff. Each handoff becomes a signed block. A second node can verify the blocks and keep an independent copy. The local demo starts with five fictional products.

## 1. Start on your Windows laptop

1. Install Python 3.12 (64-bit) from python.org if you do not already have it. Include the Python launcher in the installer.
2. Right-click the ZIP and choose **Extract All**. Open VS Code and choose **File → Open Folder**. Select the inner **TattvaChain** folder that contains **run.py** and **requirements.txt**.
3. Choose **Terminal → New Terminal**. In PowerShell, run these lines one at a time.

~~~powershell
dir requirements.txt
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
~~~

The first line should show the requirements file. If it says the file is missing, reopen the folder containing run.py before continuing. The second line creates a private Python environment. The third installs the packages. The fourth starts the server. These commands work without activating PowerShell scripts.

4. Open **http://127.0.0.1:8000** on the same laptop. Leave the terminal running. Copy the **local operator key** printed there. It gives permission to add records.
5. On future visits, run only the last command. Press **Ctrl+C** in the terminal to stop. Records persist across restarts. If you prefer to start with no examples, use `run.py --empty` on the first launch and on subsequent launches while the registry is empty.

On macOS or Linux, use `python3.12 -m venv .venv`, then `.venv/bin/python -m pip install -r requirements.txt` and `.venv/bin/python run.py`.

## 2. Try a product from start to finish

| Step | What to do | What you should see |
| --- | --- | --- |
| 1 | On Overview, choose **Register product**. Enter “Deccan cotton shirt”, choose Apparel, enter Warangal, Cotton cooperative, and “Batch C17 harvested”. Paste your operator key and submit. | A passport with its own TC product ID, QR label and first signed block. |
| 2 | Choose **Record Manufacturing**. Enter Tiruppur, Mill team, and “Fabric woven and inspected”. Submit. | The original entry remains and Manufacturing appears underneath. |
| 3 | Add Distribution, Retail, Customer usage, and End-of-life in order. Use team names and fictional notes for the demo. | The passport shows all six stages. At the final stage the add-event button disappears. |
| 4 | Choose **Verify ledger**. Expand **Block proof** on an event. | Verification checks all products. Each block shows its fingerprint, its predecessor and the authority signature. |
| 5 | Choose **Save QR label**. Search for the product by ID in **Find a passport** or by name in **Product registry**. | Each route leads to the same passport. |
| 6 | Restart the app and open the same passport link. | Its history and product ID are still there. |

A QR generated using 127.0.0.1 points back to the device scanning it. For a phone demo, deploy first, set PUBLIC_BASE_URL to your HTTPS address and download a fresh QR from that deployment. Open your phone camera, point at the label and tap the link. Scanning a copied label also opens the same passport. Physical authenticity depends on how you attach and control labels.

## 3. Run the automated tests

Open a second VS Code terminal in the same folder.

~~~powershell
.\.venv\Scripts\python.exe -m unittest -v
~~~

Look for **Ran 12 tests** and **OK**. These tests start temporary local servers and databases. They cover registration, all six stages, authorization, invalid input, simultaneous updates, QR generation, persistence, altered data, replica divergence, invalid signatures and rollback of an invalid batch.

## 4. Try the second node

Keep the first server running. In a second terminal run:

~~~powershell
.\.venv\Scripts\python.exe run.py --replica
~~~

Open **http://127.0.0.1:8001**. This node stores records in its own replica-data folder. Open **Ledger explorer** on both nodes. Record an event on port 8000, wait about five seconds, then refresh port 8001. Compare the latest hashes under **Verify signatures**. They should match. Stop the writer and refresh the replica. Its saved passports remain readable. Its network status changes to “Sync paused” after the next unsuccessful poll.

The local shortcut takes its initial authority key from the writer on your own laptop. For two hosted machines, copy the authority key independently from the trusted writer's ledger explorer and pin it on the replica as described below.

## 5. Understand the backend

| File | Its job |
| --- | --- |
| run.py | Starts a local server, creates fictional examples and prints your local operator key. |
| app.py | Receives web requests, checks the operator key, validates form input, builds QR labels and fetches blocks on replica nodes. |
| ledger.py | Holds lifecycle rules, writes SQLite records, signs blocks and verifies signatures. |
| static/index.html, style.css, app.js | Provide the responsive dashboard, search, registry, timeline, operator forms and ledger explorer. The browser calls the API to load and save real data. |
| test_tattva.py | Exercises the backend through HTTP and checks low-level ledger guarantees. |
| Dockerfile | Packages Python, the server and the interface together for hosting. |

**Follow one click.** When you choose **Record Manufacturing**, the browser sends the product ID, event details, operator key and last hash it saw. FastAPI validates the fields. SQLite gives the writer exclusive write access for that transaction. The ledger checks the expected product head and next stage. If another operator already advanced the product, the request gets a conflict and the existing history is preserved.

**Follow one block.** Each block contains a height, previous block hash, product ID, name, category, stage, actor, location, note and UTC timestamp. The backend serializes these fields consistently and calculates a SHA-256 fingerprint. It signs the fingerprint with an Ed25519 private key. Other nodes use the matching public key to verify it. The previous hash connects every event across all products into one ordered chain. The passport filters that chain down to one product.

**Follow the data.** The writer stores blocks and its signing key in data/ledger.sqlite3. Its local operator key lives in data/operator.key unless supplied as an environment variable. Replicas store their own database and public key. Each sync checks continuity against the replica's current tip and validates a whole batch before saving it.

**Trust model.** This is a single-authority permissioned blockchain. One writer decides what enters the chain. Replicas verify and retain independent copies. There is no multi-validator consensus, tenant isolation or individual operator identity. The team name is entered by the operator. Verification confirms the recorded bytes and signature. The real-world handoff still depends on the people reporting it. An isolated node cannot detect removal of a valid suffix on its own. Compare a separately retained replica or trusted checkpoint to detect rollback. Someone with the signing key can sign alternative history. Protect the writer database, restrict operator access and back up the database using SQLite's backup API or a clean stopped-service backup. Passport data is readable by anyone who can reach the service.

### Explore the API

Visit **http://127.0.0.1:8000/docs** for interactive Swagger documentation.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /api/workspace | Products, counts, recent events and node information |
| POST | /api/products | Register a product in Raw materials |
| GET | /api/products/{id} | Read the ordered product history |
| POST | /api/products/{id}/events | Advance exactly one stage with the latest expected hash |
| GET | /api/products/{id}/qr.svg | Download the QR image |
| GET | /api/verify | Recalculate the full ledger and identify the first failing block |
| GET | /api/blocks?after=0 | Read up to 100 signed blocks after the supplied block height |

Both POST routes require the X-Operator-Key header. New records return 201. A wrong key returns 401, a replica write returns 403, an unknown passport returns 404, a stale update or invalid transition returns 409, and invalid fields return 422.

## 6. Deploy on Render

This path uses one Docker web service and a persistent disk. Render documents persistent disks as a paid feature. Pick the plan and region yourself. A live deployment requires your hosting account.

1. Create a GitHub repository. Upload the project files with the **Dockerfile**, **app.py**, **ledger.py**, **requirements.txt** and **static/** directly at the repository root. Preserve the static folder structure. Keep .venv, data, replica-data, operator keys and database files private.
2. In Render, choose **New → Web Service**, connect the repository and select the **Docker** runtime. Choose one service instance.
3. Add a persistent disk mounted at **/var/data**. Set **DATA_DIR** to **/var/data/tattva**. This stores both the history and the signing key across deployments.
4. Set the secret environment variable **OPERATOR_KEY** to a long randomly generated value. To generate one on your laptop, run `.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"`. Keep the value private. Leave UPSTREAM and TRUSTED_KEY unset on the writer.
5. Deploy. The Dockerfile starts the app on the port supplied by the host. Open the service's HTTPS address. Set **PUBLIC_BASE_URL** to that exact address and apply the change. The hosted registry starts empty. Register your first product using the hosted operator key.
6. Open its QR on a phone. Record a stage, run **Verify ledger**, restart the service through Render, then reopen the passport. The same ID, history and signing authority should still be present.

**Optional hosted replica.** Create a second Docker service from the same repository with its own persistent disk and DATA_DIR. Set **UPSTREAM** to the writer's HTTPS address and **TRUSTED_KEY** to the writer's authority public key. Set PUBLIC_BASE_URL to the reader URL if its labels should point to the replica. Leave OPERATOR_KEY unset. Open the new URL, wait for sync, and compare both ledger heads. Place the replica under separate administrative control when independence matters.

**Docker on a laptop.** From the project folder, run the following in PowerShell. The named volume retains your data. This starts a separate, empty registry. Replace the placeholder with your generated operator key.

~~~powershell
docker build -t tattva-chain .
docker run --rm --name tattva -p 127.0.0.1:8080:8000 -v tattva-data:/app/data -e OPERATOR_KEY="replace-with-your-generated-key" tattva-chain
~~~

Open http://127.0.0.1:8080. Stop with Ctrl+C. To restart, run the same docker run command with the same volume and key.

Hosting reference: https://render.com/docs/disks
