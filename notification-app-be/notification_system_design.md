# Campus Notifications Microservice — System Design

---

## Stage 1

### Core Actions the Notification Platform Should Support

1. Fetch all notifications for a logged-in student (paginated)
2. Fetch unread notifications
3. Mark a notification as read (single or bulk)
4. Delete a notification
5. Push real-time notifications to connected clients

---

### REST API Endpoints

#### 1. Get All Notifications (Paginated)

```
GET /api/v1/notifications
```

**Headers:**
```json
{
  "Authorization": "Bearer <jwt_token>",
  "Content-Type": "application/json"
}
```

**Query Parameters:**
- `page` (integer, default: 1)
- `limit` (integer, default: 20)
- `type` (string, optional): `Placement | Event | Result`
- `isRead` (boolean, optional)

**Response (200 OK):**
```json
{
  "success": true,
  "data": {
    "notifications": [
      {
        "id": "d146095a-0d86-4334-9e69-3900a14576bc",
        "type": "Result",
        "message": "Mid-sem results published",
        "isRead": false,
        "createdAt": "2026-04-22T17:51:30Z"
      }
    ],
    "pagination": {
      "page": 1,
      "limit": 20,
      "total": 150,
      "totalPages": 8
    }
  }
}
```

---

#### 2. Get Unread Notification Count

```
GET /api/v1/notifications/unread-count
```

**Headers:**
```json
{
  "Authorization": "Bearer <jwt_token>"
}
```

**Response (200 OK):**
```json
{
  "success": true,
  "data": {
    "unreadCount": 12
  }
}
```

---

#### 3. Mark a Single Notification as Read

```
PATCH /api/v1/notifications/:notificationId/read
```

**Headers:**
```json
{
  "Authorization": "Bearer <jwt_token>",
  "Content-Type": "application/json"
}
```

**Response (200 OK):**
```json
{
  "success": true,
  "message": "Notification marked as read"
}
```

---

#### 4. Mark All Notifications as Read

```
PATCH /api/v1/notifications/read-all
```

**Headers:**
```json
{
  "Authorization": "Bearer <jwt_token>"
}
```

**Response (200 OK):**
```json
{
  "success": true,
  "message": "All notifications marked as read"
}
```

---

#### 5. Delete a Notification

```
DELETE /api/v1/notifications/:notificationId
```

**Headers:**
```json
{
  "Authorization": "Bearer <jwt_token>"
}
```

**Response (200 OK):**
```json
{
  "success": true,
  "message": "Notification deleted"
}
```

---

#### 6. Send Notification (Admin/HR only)

```
POST /api/v1/notifications/send
```

**Headers:**
```json
{
  "Authorization": "Bearer <admin_jwt_token>",
  "Content-Type": "application/json"
}
```

**Request Body:**
```json
{
  "type": "Placement",
  "message": "Company XYZ is hiring — apply by May 5",
  "targetAudience": "all"
}
```

**Response (202 Accepted):**
```json
{
  "success": true,
  "message": "Notification dispatch queued",
  "jobId": "job-89abc123"
}
```

---

### Real-Time Notification Mechanism — WebSockets (Socket.IO)

When a student logs in, the client opens a persistent WebSocket connection. The server maintains a per-student room keyed by `studentId`.

**Flow:**

1. Client connects: `socket.emit('join', { studentId })`
2. Server joins the socket to room `student:<studentId>`
3. When a new notification is triggered (e.g., HR clicks "Notify All"), the server emits to the relevant room:

```javascript
io.to(`student:${studentId}`).emit('new_notification', {
  id: "uuid",
  type: "Placement",
  message: "ABC Corp is hiring",
  createdAt: "2026-04-22T18:00:00Z"
});
```

4. The frontend receives the event and appends it to the notification list without a page reload.

**Why WebSockets over SSE or polling:**
- Bidirectional: client can acknowledge reads over the same connection
- Well-supported via Socket.IO with fallback to long-polling
- Efficient for high-concurrency scenarios (50,000 students)

---

## Stage 2

### Recommended Database: PostgreSQL

**Reasoning:**

- Notifications have a clear relational structure (students → notifications, one-to-many)
- PostgreSQL supports ENUM types natively, which fits `notificationType`
- Strong support for indexing strategies critical at 5M+ rows (B-Tree, partial indexes)
- JSONB support for flexible metadata if needed in future
- ACID compliance ensures no notification is lost or duplicated on writes
- Superior to MySQL for complex query plans and window functions (useful for Priority Inbox in Stage 6)

---

### Database Schema

```sql
-- Students table (assumed to already exist)
CREATE TABLE students (
  studentId   SERIAL PRIMARY KEY,
  name        VARCHAR(255) NOT NULL,
  email       VARCHAR(255) UNIQUE NOT NULL,
  createdAt   TIMESTAMP DEFAULT NOW()
);

-- Notification type enum
CREATE TYPE notification_type AS ENUM ('Placement', 'Event', 'Result');

-- Core notifications table
CREATE TABLE notifications (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  studentId        INTEGER NOT NULL REFERENCES students(studentId) ON DELETE CASCADE,
  notificationType notification_type NOT NULL,
  message          TEXT NOT NULL,
  isRead           BOOLEAN NOT NULL DEFAULT FALSE,
  createdAt        TIMESTAMP NOT NULL DEFAULT NOW()
);
```

---

### Problems at Scale (50K students, 5M+ notifications)

| Problem | Description |
|---|---|
| Sequential scans | Without indexes, every query scans all 5M rows |
| Write bottleneck | Bulk inserts (notify all 50K) slow down reads on the same table |
| Storage bloat | Old read notifications accumulate with no archival strategy |
| Connection exhaustion | 50K concurrent WebSocket + DB connections can exhaust the pool |

**Solutions:**

- **Composite index** on `(studentId, isRead, createdAt DESC)` — covers the most common query pattern
- **Table partitioning** by `createdAt` (monthly ranges) so old data is in separate partitions
- **Archival table**: Move notifications older than 6 months to `notifications_archive`
- **Connection pooling** via PgBouncer to handle concurrent load
- **Message queue** (Redis/RabbitMQ) for bulk inserts — decouple write spikes from reads

---

### SQL Queries

**Fetch paginated notifications for a student:**
```sql
SELECT id, notificationType, message, isRead, createdAt
FROM notifications
WHERE studentId = $1
ORDER BY createdAt DESC
LIMIT $2 OFFSET $3;
```

**Fetch unread notifications:**
```sql
SELECT id, notificationType, message, createdAt
FROM notifications
WHERE studentId = $1 AND isRead = FALSE
ORDER BY createdAt DESC;
```

**Mark single notification as read:**
```sql
UPDATE notifications
SET isRead = TRUE
WHERE id = $1 AND studentId = $2;
```

**Mark all as read:**
```sql
UPDATE notifications
SET isRead = TRUE
WHERE studentId = $1 AND isRead = FALSE;
```

**Unread count:**
```sql
SELECT COUNT(*) AS unreadCount
FROM notifications
WHERE studentId = $1 AND isRead = FALSE;
```

---

## Stage 3

### Is the original query accurate?

```sql
SELECT FROM notifications
WHERE studentID = 1042 AND isRead = false
ORDER BY createdAt DESC;
```

**No — it is not accurate.** `SELECT FROM` is a syntax error. It must be `SELECT * FROM` (or explicitly list columns). The query will fail to execute.

---

### Why is it slow?

With 5,000,000 rows and no indexes, this query causes a **full sequential scan** of the entire table. PostgreSQL must read every row, filter by `studentId` and `isRead`, then sort the results. At 5M rows, this is expensive even if the result set is small.

The `ORDER BY createdAt DESC` adds an in-memory sort step on top of the filtered results, further increasing memory and CPU cost.

**Estimated cost without indexes:** O(N) scan — potentially hundreds of milliseconds to seconds at 5M rows.

---

### What to change

**Add a composite index:**

```sql
CREATE INDEX idx_notifications_student_unread
ON notifications (studentId, isRead, createdAt DESC)
WHERE isRead = FALSE;
```

This is a **partial index** (only indexes rows where `isRead = FALSE`) — smaller, faster, and perfectly suited to this query pattern.

**Corrected query:**
```sql
SELECT id, notificationType, message, isRead, createdAt
FROM notifications
WHERE studentId = 1042 AND isRead = FALSE
ORDER BY createdAt DESC;
```

**Estimated cost after index:** Index seek O(log N) to find the student's unread rows, then a small sort on those few rows. Query time drops from seconds to single-digit milliseconds.

---

### Should we index every column?

**No — this advice is harmful, not helpful.** Here's why:

- Every index consumes disk space and must be updated on every `INSERT`, `UPDATE`, and `DELETE`
- At 50K students and 5M notifications with frequent writes, over-indexing creates serious write amplification
- The query planner may choose a suboptimal index if too many exist
- Indexes on low-cardinality columns (like `isRead` with only 2 values) are almost useless for selects but still have write overhead

**Rule of thumb:** Index columns that appear in `WHERE`, `ORDER BY`, and `JOIN` clauses for your most frequent, slowest queries — nothing else.

---

### Query: Students who received a Placement notification in the last 7 days

```sql
SELECT DISTINCT s.studentId, s.name, s.email
FROM notifications n
JOIN students s ON s.studentId = n.studentId
WHERE n.notificationType = 'Placement'
  AND n.createdAt >= NOW() - INTERVAL '7 days';
```

---

## Stage 4

### The Problem

Fetching notifications from the database on every page load is unsustainable. At 50K students, even brief usage spikes generate thousands of identical queries hitting the same rows.

---

### Strategies

#### Strategy 1: Server-Side Cache (Redis)

Cache each student's notification list in Redis with a short TTL (e.g., 60 seconds).

```
Key:   notifications:student:<studentId>
Value: JSON array of latest 20 notifications
TTL:   60 seconds
```

**On page load:** Check Redis first. On cache hit, return immediately. On miss, query DB, store in Redis, return.

**On new notification or read event:** Invalidate the cache key for that student so the next request gets fresh data.

**Tradeoffs:**
- ✅ Eliminates redundant DB hits for active users
- ✅ Sub-millisecond response on cache hit
- ⚠️ Small window of stale data (up to TTL duration)
- ⚠️ Memory cost — manageable since notification payloads are small

---

#### Strategy 2: Unread Count Cache Only

Cache only the unread count (the most frequently fetched value) rather than the full list.

```
Key:   unread_count:student:<studentId>
Value: 12
TTL:   invalidate on new notification or mark-read event
```

**Tradeoffs:**
- ✅ Minimal memory footprint
- ✅ Easy to keep consistent via event-driven invalidation
- ⚠️ Full notification list still hits DB; only the badge count is cached

---

#### Strategy 3: Client-Side Caching + WebSocket Delta Updates

On first load, the client fetches the full list and caches it locally (in-memory/state). Subsequent page navigations use the local cache. The WebSocket connection pushes new notifications as diffs — no polling needed.

**Tradeoffs:**
- ✅ Zero DB hits after initial load during a session
- ✅ Always up-to-date via real-time push
- ⚠️ Cache is lost on hard refresh or new session
- ⚠️ Requires robust WebSocket reconnection logic

---

#### Recommended Combination

Use **Strategy 1 (Redis)** for server-side caching with **Strategy 3 (WebSocket deltas)** for real-time updates. Redis handles burst load from page loads; WebSockets keep the client current without polling.

---

## Stage 5

### Shortcomings of the Proposed Pseudocode

```python
function notify_all(student_ids: array, message: string):
    for student_id in student_ids:
        send_email(student_id, message)     # synchronous API call
        save_to_db(student_id, message)     # synchronous DB write
        push_to_app(student_id, message)    # synchronous socket push
```

1. **Synchronous loop over 50,000 students** — this runs in a single thread/process and will take many minutes. The HTTP request that triggered it will time out.
2. **No error handling** — if `send_email` fails for one student, the loop either crashes or silently skips without any retry.
3. **Tight coupling** — email, DB write, and in-app push are chained; a failure in any step blocks the rest.
4. **No atomicity** — if the process crashes at student 25,000, there's no way to resume. 25,000 students get notified; 25,000 don't — with no record of which is which.
5. **DB overwhelm** — 50,000 individual `INSERT` statements hammers the DB instead of batching.

---

### What happens when `send_email` fails for 200 students?

Without error handling, those 200 students silently miss the notification. The logs show failures, but there's no retry mechanism and no way to identify which students were missed — you'd have to re-send to all 50,000 and risk duplicates.

---

### Should DB save and email send happen together (in a transaction)?

**No — they should not be in the same transaction.** Email is an external side effect. If you wrap both in a DB transaction and the email API is slow or fails, you hold a DB lock for that entire duration and risk rolling back the DB write even though the email may have already been sent. These two operations have different failure modes and must be decoupled.

**Correct approach:** Save to DB first (fast, atomic), then dispatch the email asynchronously. The DB record becomes the source of truth. If the email fails, the record exists and the job can be retried.

---

### Redesigned Approach

**Architecture:** Use a message queue (Redis Queue / RabbitMQ / BullMQ).

1. HR clicks "Notify All" → API creates a single job in the queue → responds immediately with `202 Accepted`
2. Worker pool picks up the job and processes students in parallel batches
3. DB writes are batched (`INSERT ... VALUES` for 500 students at a time)
4. Email sends go through the email API with per-student retry on failure
5. Failed emails are logged to a `failed_notifications` table for later retry or audit

---

### Revised Pseudocode

```python
# Step 1: API handler — fast, non-blocking
function handle_notify_all(student_ids: array, message: string):
    job_id = generate_uuid()
    queue.enqueue("bulk_notify", {
        job_id: job_id,
        student_ids: student_ids,
        message: message,
        enqueued_at: now()
    })
    return { status: 202, job_id: job_id, message: "Notification dispatch queued" }


# Step 2: Worker — runs outside the request cycle
function worker_bulk_notify(job):
    student_ids = job.student_ids
    message     = job.message
    batches     = chunk(student_ids, size=500)
    failed_ids  = []

    for batch in batches:
        # Batch DB insert — one query per 500 students
        db.execute(
            "INSERT INTO notifications (studentId, notificationType, message) VALUES " +
            build_values_placeholder(batch),
            params=[each student_id, "Placement", message for student in batch]
        )

        # Send emails in parallel within the batch
        results = parallel_map(batch, lambda student_id: try_send_email(student_id, message))

        for student_id, result in zip(batch, results):
            if result.failed:
                failed_ids.append(student_id)

            else:
                # Push real-time in-app notification via WebSocket
                socket_server.emit_to_room(
                    room="student:" + student_id,
                    event="new_notification",
                    data={ message: message, type: "Placement", createdAt: now() }
                )

    # Log all failures for audit / retry
    if failed_ids:
        db.execute(
            "INSERT INTO failed_notifications (studentId, message, failedAt) VALUES ...",
            params=failed_ids
        )
        queue.enqueue("retry_failed_emails", { student_ids: failed_ids, message: message })


# Step 3: Retry worker for failed emails
function worker_retry_failed_emails(job):
    for student_id in job.student_ids:
        result = try_send_email(student_id, job.message, max_retries=3)
        if result.failed:
            db.mark_permanently_failed(student_id, job.message)
```

---

## Stage 6

### Priority Inbox — Approach

**Objective:** Always surface the top-N most important unread notifications, where importance is a function of notification type weight and recency.

#### Scoring Formula

```
score = type_weight * recency_factor

type_weight:
  Placement → 3
  Result    → 2
  Event     → 1

recency_factor = 1 / (1 + hours_since_notification)
```

This gives newer notifications of the same type a higher score, and Placement notifications always outweigh Event notifications of equal age.

#### Maintaining Top-N as New Notifications Arrive

A **min-heap of size N** is the optimal data structure:

1. Fetch initial batch and build the heap
2. When a new notification arrives (via WebSocket), compute its score
3. If `score > heap.min()`, pop the minimum and push the new notification
4. This keeps the heap always containing the top-N in O(log N) time per insertion

This avoids re-sorting the entire list on every new notification.

---

### Stage 6 Code

The implementation is in `priority_inbox.py` in this repository.

**Key steps:**
1. Fetches notifications from the Notification API (protected route, Bearer token required)
2. Scores each notification using the formula above
3. Uses Python's `heapq` module to extract the top 10 by score
4. Prints results sorted by score descending

See `priority_inbox.py` and the accompanying `screenshot_output.png` for the working output.
