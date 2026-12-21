from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, ListFlowable, ListItem, Preformatted, Image
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import os
import unicodedata

try:
    import arabic_reshaper
    from bidi.algorithm import get_display as bidi_get_display
except Exception:
    arabic_reshaper = None
    bidi_get_display = None

out = os.path.join('reports', 'Final_Project_Report.pdf')
os.makedirs('reports', exist_ok=True)

# --- font setup (Arabic-capable) ---
AR_FONT = 'Helvetica'
for font_path, font_name in [
    (r'C:\Windows\Fonts\arial.ttf', 'ArialArabic'),
    (r'C:\Windows\Fonts\tahoma.ttf', 'TahomaArabic'),
    (r'C:\Windows\Fonts\segoeui.ttf', 'SegoeArabic'),
]:
    if os.path.exists(font_path):
        try:
            pdfmetrics.registerFont(TTFont(font_name, font_path))
            AR_FONT = font_name
            break
        except Exception:
            pass

def ar(text: str) -> str:
    """Normalize + reshape + bidi for correct Arabic rendering in ReportLab."""
    t = unicodedata.normalize('NFKC', str(text))
    if arabic_reshaper and bidi_get_display:
        try:
            t = bidi_get_display(arabic_reshaper.reshape(t))
        except Exception:
            pass
    return t

TEAM_MEMBERS_AR = [unicodedata.normalize('NFKC', n) for n in [
    '????? ???? ????? ????? - 23011544',
    '???? ???? ???? ???? - 23011394',
    '???? ???? ???? ???? ????????? - 23011403',
    '???? ???? ????????? ???? ??? ???? - 23011653',
]]
TEAM_MEMBERS_LATIN = [
    'Mostafa Amr Mostafa Yakout - 23011544',
    'Amr Bekhit Mohamed Bekhit - 23011394',
    'Fouad Nabil Fouad Ahmed Abdelrazek - 23011403',
    'Youssef Mohamed Abdelshafy Mohamed Abdallah - 23011653',
]

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name='DocTitle', parent=styles['Title'], alignment=TA_CENTER, fontSize=20, leading=24, spaceAfter=18, textColor=colors.HexColor('#1a365d')))
styles.add(ParagraphStyle(name='Sub', parent=styles['Normal'], alignment=TA_CENTER, fontSize=11, leading=14, spaceAfter=12, textColor=colors.HexColor('#333333')))
styles.add(ParagraphStyle(name='Section', parent=styles['Heading2'], fontSize=13, leading=16, spaceBefore=8, spaceAfter=6, textColor=colors.HexColor('#1a365d')))
styles.add(ParagraphStyle(name='BodyJ', parent=styles['Normal'], fontSize=9.5, leading=12, alignment=TA_JUSTIFY, spaceAfter=6))
styles.add(ParagraphStyle(name='BodySmall', parent=styles['Normal'], fontSize=9, leading=11, spaceAfter=4))
styles.add(ParagraphStyle(name='Cell', parent=styles['Normal'], fontSize=8.5, leading=10))
styles.add(ParagraphStyle(name='CellHdr', parent=styles['Normal'], fontSize=8.5, leading=10, textColor=colors.white, fontName='Helvetica-Bold'))
styles.add(ParagraphStyle(name='Pre', fontName='Courier', fontSize=7.5, leading=9, backColor=colors.HexColor('#f7fafc'), borderPadding=4, spaceAfter=6))
styles.add(ParagraphStyle(name='Arabic', parent=styles['Normal'], fontName=AR_FONT, fontSize=9.5, leading=13, alignment=TA_RIGHT, spaceAfter=2))
styles.add(ParagraphStyle(name='ArabicSmall', parent=styles['Normal'], fontName=AR_FONT, fontSize=8.5, leading=11, alignment=TA_RIGHT, spaceAfter=2))

story = []
story.append(Spacer(1, 1.2*cm))
story.append(Paragraph('Distributed Banking Transfer System', styles['DocTitle']))
story.append(Paragraph('Distributed Database Systems - Final Project Report', styles['Sub']))
story.append(Paragraph('CockroachDB v23.1 | Python + Psycopg 3 | Flask REST API / CLI | Local 3-node cluster', styles['Sub']))
story.append(Spacer(1, 0.3*cm))

# Team members block (Arabic rendered + Latin fallback)
team_ar_lines = [Paragraph(ar(n), styles['Arabic']) for n in TEAM_MEMBERS_AR]
team_lat_lines = [Paragraph(f'<font size=8 color="#444444">{n}</font>', styles['BodySmall']) for n in TEAM_MEMBERS_LATIN]
team_cell = team_ar_lines + [Spacer(1, 0.1*cm)] + team_lat_lines

meta = [
    [Paragraph('<b>Course</b>', styles['Cell']), Paragraph('Distributed Database Systems (Fall 2026)', styles['Cell'])],
    [Paragraph('<b>Professor / TAs</b>', styles['Cell']), Paragraph('Dr. Hatem / Eng Zeina Sherif, Aly Sewelam', styles['Cell'])],
    [Paragraph('<b>Topic</b>', styles['Cell']), Paragraph('Simple Banking Transfer System', styles['Cell'])],
    [Paragraph('<b>Database</b>', styles['Cell']), Paragraph('CockroachDB v23.1.30 (3-node local cluster)', styles['Cell'])],
    [Paragraph('<b>Team members</b>', styles['Cell']), team_cell],
    [Paragraph('<b>Date</b>', styles['Cell']), Paragraph('2026-12-21 (execution date)', styles['Cell'])],
    [Paragraph('<b>Repository</b>', styles['Cell']), Paragraph('Project folder: ddb final project (GitHub-ready structure)', styles['Cell'])],
]
mt = Table(meta, colWidths=[4*cm, 11*cm])
mt.setStyle(TableStyle([('BACKGROUND',(0,0),(0,-1),colors.HexColor('#f7fafc')),('BOX',(0,0),(-1,-1),0.75,colors.HexColor('#2c5282')),('INNERGRID',(0,0),(-1,-1),0.25,colors.HexColor('#a0aec0')),('VALIGN',(0,0),(-1,-1),'TOP'),('PADDING',(0,0),(-1,-1),5)]))
story.append(mt)
story.append(Spacer(1, 0.5*cm))
story.append(Paragraph('<i>Note: This report documents the implemented system and real execution results. The cluster was run as 3 local cockroach.exe processes on Windows (no Docker, no HAProxy). Docker/HAProxy files were updated but not executed. All numbers below come from actual command outputs saved under reports/.</i>', styles['BodySmall']))
story.append(PageBreak())

def bullets(items, ordered=False):
    return ListFlowable([ListItem(Paragraph(o, styles['BodySmall']), leftIndent=10) for o in items], bulletType='1' if ordered else 'bullet', leftIndent=6)

story.append(Paragraph('1. Project Overview', styles['Section']))
story.append(Paragraph("This project implements a minimal but complete <b>Distributed Banking Transfer System</b> using <b>CockroachDB v23.1</b> as the distributed SQL database. The application supports account creation, balance retrieval, atomic money transfers, and transaction history. It demonstrates key distributed-database concerns: serializable transactions, retry handling for serialization conflicts, idempotent transfer requests, connection failover across cluster nodes, and behavior under node failure and concurrent load.", styles['BodyJ']))
story.append(Paragraph('2. Problem Statement &amp; Objectives', styles['Section']))
story.append(Paragraph('The goal is to build a simple banking application on a distributed database (2-4 nodes) that remains correct under concurrency and partial failures. Objectives:', styles['BodyJ']))
story.append(bullets(['Design a schema suited for a distributed SQL database (CockroachDB).','Execute transfers atomically (debit + credit) with no inconsistent partial state.','Handle CockroachDB retryable transaction errors (SQLSTATE 40001) with bounded retries.','Ensure transfer idempotency so duplicate/retried requests do not double-charge.','Provide connection failover when a node/endpoint is unavailable.','Load test concurrent transfers and stress test node failure and concurrent insertions.','Document architecture, decisions, tests, and limitations honestly.'], ordered=True))
story.append(Paragraph('3. System Architecture', styles['Section']))
story.append(Paragraph('<b>Components:</b> (1) 3-node CockroachDB v23.1.30 cluster (n1-n3) as local cockroach.exe processes; (2) HAProxy config included for Docker profile (NOT executed in this run); (3) Python Flask REST API + CLI using Psycopg 3; (4) load/stress test scripts using concurrent HTTP requests.', styles['BodyJ']))
story.append(Paragraph('<b>Data flow:</b> Client -&gt; API/CLI -&gt; transfer service -&gt; DB transaction (via app-level endpoint failover list) -&gt; CockroachDB Raft-replicated commit. The service validates input, computes a request hash, checks idempotency key, locks account rows in deterministic order (FOR UPDATE), validates business rules, applies debit/credit, inserts a transfer ledger row, and commits. On retryable errors the whole transaction is retried.', styles['BodyJ']))
story.append(Paragraph('<b>Actual deployment (this run):</b> 3 local cockroach.exe processes (n1:26257/26357/8081, n2:26258/26358/8082, n3:26259/26359/8083), insecure mode, joined into one cluster. Docker Compose and HAProxy were not executed. Failover was exercised through the application endpoint list and real node stop/start.', styles['BodyJ']))
story.append(Paragraph('4. Distributed Database Architecture', styles['Section']))
story.append(Paragraph("CockroachDB v23.1 is used as a distributed SQL database. The cluster has 3 nodes (<b>roach1, roach2, roach3</b>) started with --join. Data is replicated using the Raft consensus protocol; ranges have replicas across nodes, enabling the cluster to tolerate a single node failure (majority quorum). The application benefits from distributed execution, automatic replication, strong consistency (serializable isolation by default), and node-level fault tolerance. HAProxy performs TCP health checks and removes unhealthy nodes from routing. The application also maintains a DSN fallback list (HAProxy + direct node endpoints) to reconnect when an endpoint fails.", styles['BodyJ']))
story.append(Paragraph('<b>Transaction behavior:</b> Transfers run as explicit transactions. CockroachDB may return serialization errors (SQLSTATE 40001) under contention; the application retries the full transaction. The schema uses UUID primary keys to reduce sequential-key hotspot risk in a distributed cluster.', styles['BodyJ']))
story.append(Paragraph('<b>Limitations of local test environment:</b> All nodes run on one machine as local processes, so this does not simulate real network latency/partitions or independent machine failures. Insecure mode is used for classroom demo simplicity (not production). In-flight connections to a stopped node fail and must be retried. No HAProxy was running; app-level endpoint failover list was configured.', styles['BodyJ']))
story.append(Paragraph('5. Database Schema &amp; ERD', styles['Section']))
story.append(Paragraph('The schema is defined in <tt>db/init/init.sql</tt> (idempotent). Main tables:', styles['BodyJ']))
schema_rows = [
    [Paragraph('<b>Table</b>',styles['CellHdr']), Paragraph('<b>Purpose</b>',styles['CellHdr']), Paragraph('<b>Key constraints</b>',styles['CellHdr'])],
    [Paragraph('accounts',styles['Cell']), Paragraph('Account identity and current balance',styles['Cell']), Paragraph('PK id UUID; UNIQUE email; balance DECIMAL(19,4) CHECK &gt;=0; status/currency checks',styles['Cell'])],
    [Paragraph('transfers',styles['Cell']), Paragraph('Immutable transfer ledger + idempotency record',styles['Cell']), Paragraph('PK id UUID; UNIQUE idempotency_key; FKs to accounts; amount DECIMAL(19,4) CHECK &gt;0; from!=to; request_hash',styles['Cell'])],
    [Paragraph('audit_log',styles['Cell']), Paragraph('Operational audit events (demo/debug)',styles['Cell']), Paragraph('PK id UUID; JSONB details; event/entity metadata',styles['Cell'])],
    [Paragraph('account_ledger (view)',styles['Cell']), Paragraph('Signed account history (debit/credit view)',styles['Cell']), Paragraph('Derived from transfers; simplifies history queries',styles['Cell'])],
]
st = Table(schema_rows, colWidths=[3.2*cm, 5.0*cm, 7.3*cm])
st.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#2c5282')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white, colors.HexColor('#f7fafc')]),('BOX',(0,0),(-1,-1),0.75,colors.HexColor('#2c5282')),('INNERGRID',(0,0),(-1,-1),0.25,colors.HexColor('#a0aec0')),('VALIGN',(0,0),(-1,-1),'TOP'),('PADDING',(0,0),(-1,-1),4)]))
story.append(st)
story.append(Spacer(1, 0.2*cm))
story.append(Paragraph('<b>ERD:</b> Provided as <tt>docs/erd.svg</tt> (also <tt>docs/erd.png</tt>/<tt>docs/erd.pdf</tt> for portability). Relationships: one account has many outgoing transfers (from_account_id) and many incoming transfers (to_account_id). The transfers table is the authoritative ledger; idempotency_key is unique to prevent duplicate execution.', styles['BodyJ']))
erd_path = os.path.join('docs', 'erd.png')
if os.path.exists(erd_path):
    story.append(Spacer(1, 0.1*cm))
    story.append(Image(erd_path, width=16*cm, height=10.3*cm))
    story.append(Spacer(1, 0.1*cm))
story.append(Paragraph('<b>Money type:</b> DECIMAL(19,4) is used for all monetary values (never floating point) to avoid rounding errors.', styles['BodyJ']))
story.append(Paragraph('6. Transaction Workflow (Atomic Transfer)', styles['Section']))
story.append(bullets(['Validate inputs (UUIDs, positive decimal amount, currency, idempotency key).','Compute canonical request hash (SHA-256 of normalized payload).','BEGIN transaction (via run_tx).','If idempotency key exists: return existing transfer if hash matches; else conflict error.','SELECT both account rows FOR UPDATE ordered by id (deterministic locking).','Validate accounts exist, are active, same currency, and sender has sufficient funds.','UPDATE sender balance = balance - amount (guarded by balance >= amount).','UPDATE receiver balance = balance + amount.','INSERT transfer ledger row (UNIQUE idempotency key). INSERT audit_log row.','COMMIT. On retryable error: ROLLBACK and retry whole transaction (bounded).'], ordered=True))
story.append(Paragraph('Atomicity guarantee: debit/credit/ledger insert are in one DB transaction. If any step fails, rollback leaves no partial transfer. DB CHECK constraints also prevent negative balances.', styles['BodyJ']))
story.append(Paragraph('7. Retry Mechanism (CockroachDB Serialization Errors)', styles['Section']))
story.append(Paragraph("Implemented in <tt>src/bank/db.py</tt>. The run_tx(fn) wrapper connects, runs the transaction function, commits, and on error rolls back. It detects retryable errors by SQLSTATE <b>40001</b> (serialization failure) and <b>40P01</b> (deadlock), and also checks psycopg error classes. For retryable/transient-connection errors before commit, it retries the <b>entire transaction</b> with exponential backoff + jitter (base 0.1s, cap 2s, max 5 attempts by default; configurable via env vars). Non-retryable errors are not retried blindly. This follows CockroachDB guidance that 40001 requires client-side transaction retry and that the full transaction must be re-executed.", styles['BodyJ']))
story.append(Paragraph('<b>Commit uncertainty:</b> if a transient connection error occurs during commit, the outcome may be unknown. The app returns a 503 with guidance to retry the same idempotent transfer request; because the transfer is keyed by idempotency_key, a safe retry returns the original result instead of double-applying.', styles['BodyJ']))
story.append(Paragraph('8. Idempotency Implementation', styles['Section']))
story.append(Paragraph("Transfers require an <tt>Idempotency-Key</tt> (HTTP header or JSON body field). The transfers table enforces UNIQUE(idempotency_key). The service stores a SHA-256 request_hash of the canonical payload (from/to/amount/currency/note). If the same key is received again with the same payload, the stored transfer is returned (idempotent_replay=true). If the same key is reused with a different payload, the API returns 409 idempotency_key_conflict. For concurrent duplicates, the DB unique constraint prevents a second insert; the code catches the unique violation, re-reads the row, and returns it if the hash matches. This makes retries safe under network errors, client retries, and concurrent duplicate submissions.", styles['BodyJ']))
story.append(Paragraph('9. Connection Failover', styles['Section']))
story.append(Paragraph("<b>Infrastructure layer:</b> HAProxy (config/haproxy/haproxy.cfg) listens on 26257 and load-balances TCP connections to roach1/2/3 with health checks (inter 2s fall 2 rise 2). Failed nodes are marked down and removed from routing. on-marked-down shutdown-sessions is configured so failed backend sessions are terminated. <b>Application layer:</b> src/bank/db.py uses a DSN list (DB_ENDPOINTS) that includes HAProxy and direct node ports. connect_with_failover() tries endpoints in order. run_tx() retries the full transaction on transient connection errors (before commit) and surfaces unknown-commit as a safe 503 for idempotent retry. <b>Limitation:</b> in-flight queries on a dead node fail; clients must retry. HAProxy cannot transparently continue an in-flight failed TCP transaction on another node; the app handles this by reconnecting and retrying the transaction.", styles['BodyJ']))
story.append(PageBreak())
story.append(Paragraph('10. Load and Stress Testing Methodology', styles['Section']))
story.append(Paragraph('<b>Load test (scripts/load_test.py):</b> creates N accounts with known balances, generates concurrent transfer requests from multiple worker threads, optionally injects duplicate idempotency-key requests, measures latency/throughput/success/failure/replay counts, and performs a balance conservation check. Output: reports/load_test_result.json.', styles['BodyJ']))
story.append(Paragraph('<b>Stress Test A - Node failure (scripts/stress_test_node_failure.py):</b> starts concurrent transfers, stops one node during execution, continues requests, restarts node, and summarizes before/during/after success rates. Local run used scripts/node_ctl.ps1 to stop/start real cockroach.exe process (n2), not Docker. Output: reports/stress_node_failure_result.json.', styles['BodyJ']))
story.append(Paragraph('<b>Stress Test B - Concurrent insertions/transfers (scripts/stress_test_concurrent_inserts.py):</b> concurrent account creations + concurrent transfers including deliberate duplicate idempotency keys; verifies no duplicate keys in DB, no negative balances, and money conservation. Output: reports/stress_concurrent_result.json.', styles['BodyJ']))
story.append(Paragraph('11. Test Results (Actual / Verified)', styles['Section']))
story.append(Paragraph('<b>Executed (real run, local 3-process CockroachDB v23.1.30 cluster, no Docker/HAProxy):</b>', styles['BodyJ']))
story.append(bullets(['Cluster: 3 nodes live (n1-n2-n3) confirmed by cockroach node status.','Schema applied via db/init/init.sql (bank recreated to apply hash-sharded indexes; USING HASH syntax verified on v23.1.30).','Python compile/pyflakes checks: PASS after fixes.','Unit tests (unittest): 10 tests, 10 PASS, 0 FAIL.','Smoke API+DB test: PASS (create accounts, transfer, idempotent replay same key, overdraft 422, same-account 400, DB sum conserved).','Load test: PASS (315 requests, 0 failed, conservation OK).','Stress B concurrent insertions/transfers: PASS.','Stress A node failure (n2 stopped/started via node_ctl.ps1): PASS, n2 rejoined.']))
story.append(Paragraph('<b>Actual unit test output:</b>', styles['BodySmall']))
unit_output = """test_parse_amount_rejects_float ... ok
test_parse_amount_rejects_garbage ... ok
test_parse_amount_valid ... ok
test_canonical_hash_deterministic ... ok
test_canonical_hash_differs_on_payload_change ... ok
test_retryable_detection ... ok
test_validate_accepts_valid_input ... ok
test_validate_rejects_missing_idempotency_key ... ok
test_validate_rejects_negative_amount ... ok
test_validate_rejects_same_account ... ok
----------------------------------------------------------------------
Ran 10 tests in 0.002s
OK"""
story.append(Preformatted(unit_output, styles['Pre']))

story.append(Paragraph('<b>Smoke test (real):</b> Alice 1000.00, Bob 500.00 created. Transfer 100.00 (Idempotency-Key smoke-key-1) => 201 completed, balances 900/600. Same key replay => 200 idempotent_replay=true same transfer id (ef0ba3cb-745b-45a2-a634-ee7fac61ccc5). Overdraft => 422 insufficient_funds. Same-account => 400 validation_error. DB: sum(balance)=1500.0000, 1 transfer row, no duplicate keys. (reports/smoke_test.txt)', styles['BodySmall']))

# results tables
story.append(Paragraph('<b>Load test (real):</b> scripts/load_test.py --clients 10 --transfers 300 (limited RAM; 5% duplicate idempotency requests injected by script).', styles['BodySmall']))
load_rows = [
    [Paragraph('<b>Metric</b>',styles['CellHdr']), Paragraph('<b>Value</b>',styles['CellHdr'])],
    [Paragraph('Total requests',styles['Cell']), Paragraph('315',styles['Cell'])],
    [Paragraph('Successful / Failed',styles['Cell']), Paragraph('315 / 0',styles['Cell'])],
    [Paragraph('Created transfers / Idempotent replays',styles['Cell']), Paragraph('300 / 15',styles['Cell'])],
    [Paragraph('Duration / Throughput',styles['Cell']), Paragraph('131.917 s / 2.39 req/s',styles['Cell'])],
    [Paragraph('Latency ms (min/avg/p50/p95/p99/max)',styles['Cell']), Paragraph('4034.79 / 4116.38 / 4112.15 / 4183.92 / 4201.45 / 4226.74',styles['Cell'])],
    [Paragraph('Conservation check',styles['Cell']), Paragraph('expected 1000000.0, actual 1000000.0, balanced=true',styles['Cell'])],
]
lt = Table(load_rows, colWidths=[7*cm, 8.5*cm])
lt.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#2c5282')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white, colors.HexColor('#f7fafc')]),('BOX',(0,0),(-1,-1),0.75,colors.HexColor('#2c5282')),('INNERGRID',(0,0),(-1,-1),0.25,colors.HexColor('#a0aec0')),('PADDING',(0,0),(-1,-1),4)]))
story.append(lt)
story.append(Spacer(1,0.1*cm))
story.append(Paragraph('<b>Stress B - concurrent insertions/transfers (real):</b> --accounts 8 --workers 20 --transfers 200 --duplicate-pairs 30', styles['BodySmall']))
conc_rows = [
    [Paragraph('<b>Metric</b>',styles['CellHdr']), Paragraph('<b>Value</b>',styles['CellHdr'])],
    [Paragraph('Requests sent (incl. 30 deliberate duplicates)',styles['Cell']), Paragraph('230',styles['Cell'])],
    [Paragraph('Successful / Failed',styles['Cell']), Paragraph('230 / 0',styles['Cell'])],
    [Paragraph('Created / Idempotent replays',styles['Cell']), Paragraph('200 / 30',styles['Cell'])],
    [Paragraph('Unique transfer records / dup keys in DB',styles['Cell']), Paragraph('200 / 0',styles['Cell'])],
    [Paragraph('Negative balances / Conservation',styles['Cell']), Paragraph('none / 80000.0 == 80000.0 (pass)',styles['Cell'])],
    [Paragraph('Duration',styles['Cell']), Paragraph('49.638 s',styles['Cell'])],
]
ct = Table(conc_rows, colWidths=[7*cm, 8.5*cm])
ct.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#2c5282')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white, colors.HexColor('#f7fafc')]),('BOX',(0,0),(-1,-1),0.75,colors.HexColor('#2c5282')),('INNERGRID',(0,0),(-1,-1),0.25,colors.HexColor('#a0aec0')),('PADDING',(0,0),(-1,-1),4)]))
story.append(ct)
story.append(Spacer(1,0.1*cm))
story.append(Paragraph('<b>Stress A - node failure (real):</b> n2 stopped/started via scripts/node_ctl.ps1 while transfers continued. Stop: STOPPED n2 PID=2636. Start: STARTED n2 PID=2452. Node status after test: all 3 live.', styles['BodySmall']))
nf_rows = [
    [Paragraph('<b>Window</b>',styles['CellHdr']), Paragraph('<b>Total</b>',styles['CellHdr']), Paragraph('<b>OK</b>',styles['CellHdr']), Paragraph('<b>Fail</b>',styles['CellHdr']), Paragraph('<b>Success %</b>',styles['CellHdr']), Paragraph('<b>Avg ms</b>',styles['CellHdr'])],
    [Paragraph('Before failure',styles['Cell']), Paragraph('16',styles['Cell']), Paragraph('16',styles['Cell']), Paragraph('0',styles['Cell']), Paragraph('100.0',styles['Cell']), Paragraph('4211.91',styles['Cell'])],
    [Paragraph('During failure (n2 stopped)',styles['Cell']), Paragraph('10',styles['Cell']), Paragraph('10',styles['Cell']), Paragraph('0',styles['Cell']), Paragraph('100.0',styles['Cell']), Paragraph('6945.59',styles['Cell'])],
    [Paragraph('After recovery',styles['Cell']), Paragraph('45',styles['Cell']), Paragraph('45',styles['Cell']), Paragraph('0',styles['Cell']), Paragraph('100.0',styles['Cell']), Paragraph('4253.71',styles['Cell'])],
    [Paragraph('Overall',styles['Cell']), Paragraph('71',styles['Cell']), Paragraph('71',styles['Cell']), Paragraph('0',styles['Cell']), Paragraph('100.0',styles['Cell']), Paragraph('4623.43',styles['Cell'])],
]
nt = Table(nf_rows, colWidths=[4.2*cm,1.5*cm,1.2*cm,1.2*cm,2.0*cm,2.0*cm])
nt.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#2c5282')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white, colors.HexColor('#f7fafc')]),('BOX',(0,0),(-1,-1),0.75,colors.HexColor('#2c5282')),('INNERGRID',(0,0),(-1,-1),0.25,colors.HexColor('#a0aec0')),('PADDING',(0,0),(-1,-1),3)]))
story.append(nt)
story.append(Spacer(1,0.1*cm))
story.append(Paragraph('<b>Post-test DB verification:</b> total_balance=1681500.0000, accounts=26, transfers=572, distinct idempotency keys=572, duplicate-key query returned no rows. All 3 nodes live after recovery.', styles['BodySmall']))
story.append(Paragraph('12. Performance Metrics', styles['Section']))
story.append(Paragraph('Real metrics from load_test_result.json (local 3-node CockroachDB v23.1.30, Windows, 10 clients / 300 transfers / 5% duplicate idempotency): throughput 2.39 req/s, latency min/avg/p50/p95/p99/max = 4034.79/4116.38/4112.15/4183.92/4201.45/4226.74 ms, 315/315 successful (300 created + 15 idempotent replays), 0 failed, balance conservation true. The modest throughput/latency reflect a low-resource local 3-process cluster on one machine with small cache/memory settings and per-transaction connection setup; not a production benchmark.', styles['BodyJ']))
story.append(Paragraph('13. Limitations / Honest Notes', styles['Section']))
story.append(bullets(['Local insecure cluster is for demo only (no TLS/certs/auth hardening).','Single-machine 3-process cluster does not model real network partitions or datacenter failures.','Docker Compose and HAProxy were NOT executed (Docker unavailable). HAProxy config was fixed in-repo (retry loop, HTTP health check) but untested at runtime.','No HAProxy/round-robin gateway was used; observed SQL sessions were on node 1 (gateway concentration). Replicas/leaseholders were distributed across all 3 nodes (SHOW RANGES evidence in reports/node_utilization_evidence.txt).','In-flight queries on a stopped node fail; app-level retry/failover handles this. A forced 40001 serialization conflict demo was not captured; retry logic is implemented and unit-tested.','Commit-ack loss can create unknown outcome; mitigated by idempotency keys for transfers (safe replay).','Simple connection-per-transaction (no pooling) and local resource limits affected latency/throughput.']))
story.append(Paragraph('14. Design Decisions', styles['Section']))
story.append(bullets(['UUID primary keys (gen_random_uuid) to avoid sequential-key hotspots.','DECIMAL(19,4) for money; CHECK constraints for non-negative balances and positive transfer amounts.','Hash-sharded created_at indexes (USING HASH WITH bucket_count=16, verified on v23.1.30) for append-heavy time indexes; trade-off: less optimal pure time-order scans.','Deterministic lock ordering (SELECT ... FOR UPDATE ORDER BY id) to reduce deadlocks.','Idempotency via UNIQUE idempotency_key + SHA-256 request_hash (same key+same payload replay; same key+different payload conflict).','Full-transaction retry with exponential backoff+jitter on SQLSTATE 40001/40P01; bounded attempts; persistent retryable failure returns 503.','App-level endpoint failover across node SQL endpoints; safe retry for unknown commit outcome on idempotent transfers.']))

story.append(Paragraph('15. Setup and Execution (Summary)', styles['Section']))
story.append(Paragraph('See README.md for full commands. Local run used 3 cockroach.exe processes (n1-n3), cockroach init, db/init/init.sql, .venv, python -m src.bank.app, then smoke/load/stress scripts. Docker/HAProxy files are included but were not executed.', styles['BodyJ']))
story.append(Paragraph('16. References', styles['Section']))
story.append(bullets(['CockroachDB v23.1 docs / local cluster concepts (project assignment).','Transaction retry error reference: https://www.cockroachlabs.com/docs/stable/transaction-retry-error-reference','Transaction retry error example: https://www.cockroachlabs.com/docs/stable/transaction-retry-error-example','Psycopg 3 documentation: https://www.psycopg.org/psycopg3/docs/','Psycopg 3 transactions: https://www.psycopg.org/psycopg3/docs/basic/transactions.html','Psycopg 3 errors: https://www.psycopg.org/psycopg3/docs/api/errors.html','HAProxy 3.4 intro/docs: https://docs.haproxy.org/3.4/intro.html','Raft consensus: https://raft.github.io/']))
story.append(Spacer(1,0.3*cm))
story.append(Paragraph('<i>End of report.</i>', styles['BodySmall']))

doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=1.6*cm, rightMargin=1.6*cm, topMargin=1.5*cm, bottomMargin=1.5*cm)
doc.build(story)
print('wrote', out)
