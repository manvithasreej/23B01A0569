"""
Stage 6 — Priority Inbox
Campus Notifications Microservice

Fetches notifications from the Notification API and returns the top-N
most important unread notifications using a scoring formula:

    score = type_weight * recency_factor

    type_weight : Placement=3, Result=2, Event=1
    recency_factor : 1 / (1 + hours_since_notification)

A min-heap of size N is used so that new incoming notifications can be
evaluated in O(log N) time without re-sorting the full list.
"""
import os 
import heapq
import requests
from dotenv import load_dotenv
from datetime import datetime, timezone

load_dotenv()

API_URL   = "http://4.224.186.213/evaluation-service/notifications"
API_TOKEN = os.getenv("API_TOKEN")
TOP_N     = 10

TYPE_WEIGHT = {
    "Placement": 3,
    "Result":    2,
    "Event":     1,
}
def parse_timestamp(ts: str) -> datetime:
    """Parse the API's timestamp string into a timezone-aware datetime."""
    # Format: "2026-04-22 17:51:30"
    dt = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
    return dt.replace(tzinfo=timezone.utc)
def compute_score(notification: dict) -> float:
    weight = TYPE_WEIGHT.get(notification["Type"], 1)
    now    = datetime.now(tz=timezone.utc)
    ts     = parse_timestamp(notification["Timestamp"])
    hours  = max(0,(now - ts).total_seconds() / 3600.0)
    recency_factor = 1 / (1 + hours)
    return weight * recency_factor
def build_top_n_heap(notifications: list, n: int) -> list:
    """
    Build a min-heap of the top-N scored notifications.

    The heap stores (score, notification) tuples.  A min-heap means the
    *lowest* priority item sits at index 0, making it cheap to evict when
    a higher-priority item arrives.
    """
    heap = []
    for notif in notifications:
        score = compute_score(notif)
        if len(heap) < n:
            heapq.heappush(heap, (score, notif))
        elif score > heap[0][0]:          # better than the current worst
            heapq.heapreplace(heap, (score, notif))
    return heap


def add_notification(heap: list, notif: dict, n: int) -> None:
    """
    Efficiently maintain the top-N heap as new notifications arrive (O log N).
    Call this whenever the WebSocket pushes a new_notification event.
    """
    score = compute_score(notif)
    if len(heap) < n:
        heapq.heappush(heap, (score, notif))
    elif score > heap[0][0]:
        heapq.heapreplace(heap, (score, notif))


def sorted_top_n(heap: list) -> list:
    return sorted(heap, key=lambda x: x[0], reverse=True)
def fetch_notifications() -> list:
    """Fetch notifications from the protected API endpoint."""
    headers = {"Authorization": f"Bearer {API_TOKEN}"}
    resp    = requests.get(API_URL, headers=headers, timeout=10)
    resp.raise_for_status()
    payload = resp.json()
    return payload.get("notifications", [])
def display_top_n(ranked: list) -> None:
    width = 80
    print("=" * width)
    print(f"    PRIORITY INBOX — TOP {len(ranked)} NOTIFICATIONS")
    print("=" * width)
    print(f"  {'#':<4} {'Type':<12} {'Score':>8}   {'Message':<28}  Timestamp")
    print("-" * width)
    for rank, (score, notif) in enumerate(ranked, start=1):
        print(
            f"  {rank:<4} {notif['Type']:<12} {score:>8.5f}   "
            f"{notif['Message'][:27]:<28}  {notif['Timestamp']}"
        )
    print("=" * width)
def main():
    print(f"\nFetching notifications from API…")
    try:
        notifications = fetch_notifications()
    except requests.HTTPError as e:
        print(f"[ERROR] API request failed: {e}")
        print("        Using sample data for demonstration.\n")
        notifications = SAMPLE_NOTIFICATIONS
    print(f"Received {len(notifications)} notification(s).\n")
    heap   = build_top_n_heap(notifications, TOP_N)
    ranked = sorted_top_n(heap)
    display_top_n(ranked)
    print("\n[Simulating new incoming notification via WebSocket…]")
    new_notif = {
        "ID":        "simulate-0001",
        "Type":      "Placement",
        "Message":   "Google hiring — urgent",
        "Timestamp": datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    }
    add_notification(heap, new_notif, TOP_N)
    ranked = sorted_top_n(heap)
    print("Updated priority inbox after new notification:\n")
    display_top_n(ranked)
SAMPLE_NOTIFICATIONS = [
    {"ID": "d146095a", "Type": "Result",    "Message": "mid-sem",                      "Timestamp": "2026-04-22 17:51:30"},
    {"ID": "b283218f", "Type": "Placement", "Message": "CSX Corporation hiring",        "Timestamp": "2026-04-22 17:51:18"},
    {"ID": "81589ada", "Type": "Event",     "Message": "farewell",                      "Timestamp": "2026-04-22 17:51:06"},
    {"ID": "0005513a", "Type": "Result",    "Message": "mid-sem",                      "Timestamp": "2026-04-22 17:50:54"},
    {"ID": "ea836726", "Type": "Result",    "Message": "project-review",               "Timestamp": "2026-04-22 17:50:42"},
    {"ID": "003cb427", "Type": "Result",    "Message": "external",                     "Timestamp": "2026-04-22 17:50:30"},
    {"ID": "e5c4ff20", "Type": "Result",    "Message": "project-review",               "Timestamp": "2026-04-22 17:50:18"},
    {"ID": "1cfce5ee", "Type": "Event",     "Message": "tech-fest",                    "Timestamp": "2026-04-22 17:50:06"},
    {"ID": "cf2885a6", "Type": "Result",    "Message": "project-review",               "Timestamp": "2026-04-22 17:49:54"},
    {"ID": "8a7412bd", "Type": "Placement", "Message": "Advanced Micro Devices hiring", "Timestamp": "2026-04-22 17:49:42"},
]
if __name__ == "__main__":
    main()