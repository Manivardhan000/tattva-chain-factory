# Tattva Chain Factory Edition

Trace a supplier lot into finished batches, warehouse stock and distributor shipments. Follow a complaint backwards to the raw ingredients. Run a mock recall, place affected stock on hold, record acknowledgements and reconcile returns. This version targets a single packaged-food factory with raw materials weighed in grams and finished goods counted in packs.

## 1. Run the project on Windows

1. Install Python 3.12 with the Windows Python launcher. Install VS Code.
2. Right-click the downloaded ZIP and select **Extract All**.
3. In VS Code choose **File → Open Folder**. Open the inner **TattvaFactory** folder. You should see **requirements.txt**, **run.py**, **Dockerfile** and **examples** directly in the left sidebar.
4. Choose **Terminal → New Terminal**. In PowerShell run each line separately.

~~~powershell
dir requirements.txt
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
~~~

5. Leave the terminal open. Copy the local operator key it prints. Open **http://127.0.0.1:8000/factory** in your browser. Paste the key and click **Open workspace**. That key signs you in as the administrator.
6. Next time, open the same folder and run just the last command. Stop the server with Ctrl+C. Data stays in the data folder. Each named staff member uses their own access key. Sign out on shared computers.

**Common setup problems.** If PowerShell cannot find requirements.txt, you opened the outer folder. Open the one containing run.py. If the launcher reports that Python 3.12 is missing, install that version and reopen the terminal. On macOS or Linux use python3.12 to create the environment and .venv/bin/python for the remaining commands.

## 2. Test the features with a ten-minute factory drill

Use a fresh factory database for the example. The older product passport dashboard and its sample products are at the site root. They use a separate ledger.

1. Open **Excel import** as administrator. Upload **examples/Factory-drill.xlsx**. It contains two receipts and two finished batches. Open **Inventory**. CH-17 supplied chilli to both MAS-01 and MAS-02. MAS-01 also consumed cumin from CU-08. Reimporting the same workbook rejects the duplicate IDs. A rejected import rolls back the entire workbook.
2. Open **Quality release**. Enter batch MAS-01 and reference QC-001. Optionally attach a lab report PDF under 3 MB. Submit. The system records the approver and signs the document fingerprint. Staff can download the report from Inventory.
3. Open **Dispatch**. Use shipment DEL-1, batch MAS-01, distributor Demo Dealer, contact demo@example.invalid and quantity 20. Submit.
4. Open **Trace & recall**, enter CH-17 and click **Trace batch**. Expect 1,000 g of raw chilli, 40 packs of MAS-01 and 40 packs of MAS-02 remaining, plus 20 packs in shipment DEL-1. Select **Export trace report** to download a CSV for the quality team. A trace alone leaves stock available.
5. For a backwards trace, enter MAS-01. Its two upstream inputs appear. For the live hold, trace CH-17 again. Enter recall ID R-1 and reason “Supplier quality alert”. Click **Place affected stock on hold**. This holds CH-17 and both downstream batches. Production and dispatch reject further use of held stock.
6. Open **Recall follow-up**. Enter R-1, DEL-1, 8 returned packs and “Dealer acknowledged and returned eight packs”. Returns are cumulative. Returned stock stays quarantined and never goes back into saleable stock. If four more packs arrive, enter 12.
7. Open **Inventory**, choose MAS-01 and print its QR label. Its public passport shows the item, batch ID and hold status. Supplier details, evidence, staff records and distributor contacts require staff access.
8. Open **Audit** and verify all signatures. The drill above creates eight factory events. Uploading a PDF stores the bytes separately. The signed quality release links to them.
9. Open **Staff** and create a quality, production, dispatch or viewer account. Copy its generated key before leaving. Sign out and use that key to check its permissions. Only the administrator creates or revokes keys.

### Automated tests

In a second VS Code terminal run:

~~~powershell
.\.venv\Scripts\python.exe -m unittest -v
~~~

Expect **Ran 12 tests** and **OK**. Tests create temporary databases. They cover both ledgers, a split-and-merge recall, quantity accounting, invalid transitions, duplicate updates, transaction rollback, signature tampering, private evidence, staff permissions and revocation.

## 3. Push it to your GitHub

These steps create a new repository. If you already have a repository containing other work, use a new repository name for this edition.

1. Install Git for Windows and GitHub Desktop. Sign in to GitHub Desktop with your GitHub account.
2. Open the VS Code terminal in the TattvaFactory folder and run:

~~~powershell
git init -b main
git status --short
~~~

3. In GitHub Desktop choose **File → Add local repository**. Select that same TattvaFactory folder. Click **Add repository**.
4. Review the files under **Changes**. Include the source, static folder, examples, Dockerfile, requirements, guides and tests. The included .gitignore hides the local database, virtual environment and keys. Check that your operator key and any real company files are absent.
5. Enter **Add Tattva Chain factory edition** in Summary. Click **Commit to main**. A commit saves a version on your laptop.
6. Click **Publish repository**. Name it **tattva-chain-factory**, keep the private option selected and click **Publish repository**. Choose **View on GitHub** and check that Dockerfile is visible at the top level.
7. For later changes, review them in GitHub Desktop, write a short summary, click **Commit to main**, then **Push origin**.

GitHub guide: https://docs.github.com/en/desktop/adding-and-cloning-repositories/adding-an-existing-project-to-github-using-github-desktop

## 4. Deploy on Render

Use one service instance and a persistent disk for the SQLite database, factory evidence and signing key. Render charges for disk-backed hosting. Check the price shown in your account before creating the service.

1. Sign in to Render. Select **New → Web Service**. Connect GitHub and select **tattva-chain-factory**.
2. Select branch **main** and runtime **Docker**. Leave Root Directory empty when Dockerfile is at the repository root. Choose a plan that supports a persistent disk.
3. Add a persistent disk mounted at **/var/data**. Under Environment add **DATA_DIR** with value **/var/data/tattva**.
4. Generate a fresh hosted administrator key in your local VS Code terminal:

~~~powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
~~~

5. Save this key privately. Add it to Render as **OPERATOR_KEY**. The hosted factory uses this key for administrator sign-in. Leave UPSTREAM and TRUSTED_KEY unset on this service.
6. Click **Create Web Service** or **Deploy**. Wait for the successful deployment. Copy the HTTPS address shown by Render.
7. Set **PUBLIC_BASE_URL** to that exact address, including https://, with no extra path. Apply the change. Open the address followed by **/factory** and sign in with the hosted administrator key.
8. Hosted storage starts empty. Use fictional records for a trial. Run the drill above and print a fresh label from the hosted site. Scan it from your phone. It should open the HTTPS batch passport. Labels generated on localhost point to the scanning device itself.
9. Restart the service from Render. Confirm the same batches, audit head and documents are still available. If they disappear, check the disk mount and DATA_DIR before entering real records.
10. For future releases, push changes to main. With automatic deploys enabled, Render builds the new commit. Otherwise use **Manual Deploy** and select the latest commit.

Render storage guide: https://render.com/docs/disks

## 5. How the backend works

| File | Purpose |
| --- | --- |
| factory.py | Defines typed records, authorizes staff, signs events, calculates balances, traverses batch inputs in both directions and handles recall, PDF and Excel workflows. |
| app.py | Starts FastAPI, opens storage and attaches the factory routes to the writer. |
| ledger.py | Provides the signing identity, SQLite connection and original product passport ledger. |
| static/factory.html and factory.js | Render the staff screens, submit forms, export recall reports and print labels. |
| test_factory.py and test_tattva.py | Exercise the factory and original passport workflows through local HTTP servers. |
| PASSPORT-GUIDE.md | Describes original product identities, six lifecycle stages and optional passport replication. |

Every factory operation takes a SQLite write lock, verifies the signed history, rebuilds stock from the verified events and checks quantities and permissions. The event, actor, UTC time and preceding hash are signed before commit. The verifier uses the authority public key. Import failures discard every change in that import. The factory audit covers operational events. Staff provisioning is managed in a separate table. Product passport replication covers the original ledger only. Factory records and attachments reside on the writer.

**Pilot scope.** One factory and one trusted signing authority. Finished products use packs, and raw materials use grams. The batch output count is declared by staff. The system does not calculate process yield or validate physical weights. Uploaded reports and acknowledgement notes are supplied by staff. Recall contacts are exported for human follow-up. Live holds stay in force in this release. Processing an event replays the factory ledger, so measure speed at your expected volume before adopting it across a large plant.

**Backups.** Back up the entire stopped service data directory using a disk snapshot or a consistent SQLite backup. The database contains signing material, staff credential hashes and private lab reports. Store backups privately and test restoring a copy before using real factory data. Recovery of factory operations requires the writer backup.

**Upgrading a prior local installation.** Stop the original app and make a private backup of its complete data directory first. Copy that directory into this project as data, then start the new app. It adds the factory tables beside the original passport records. Staff must enter actual batch quantities and links because the older passports did not capture those fields.
