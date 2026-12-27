import json
import sys
from collections import Counter
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(API_ROOT))

from app.agents.parser import parse_customer_message

SAMPLE_PATH = REPO_ROOT / "1797841775583-dellivery_pack_v1.1" / "sample_conversations.jsonl"
if not SAMPLE_PATH.exists():
    raise FileNotFoundError(f"Could not find sample conversations dataset at: {SAMPLE_PATH}")

with open(SAMPLE_PATH, encoding="utf-8") as f:
    convs = [json.loads(line) for line in f if line.strip()]

passed = 0
failed = []
by_action = Counter()
by_action_pass = Counter()

for c in convs:
    gold = c["gold"]
    act = gold["action"]
    by_action[act] += 1
    turns = c["customer_turns"]

    if act == "no_reply":
        ok = len(turns) == 0
    elif act == "opt_out":
        p = parse_customer_message(turns[0])
        ok = p.is_opt_out
    elif act == "close_politely":
        p = parse_customer_message(turns[0])
        ok = p.is_abuse
    elif act == "redirect":
        p = parse_customer_message(turns[0])
        ok = p.is_off_topic
    elif act == "no_promise":
        p = parse_customer_message(turns[0])
        ok = p.is_no_promise
    elif act == "prepaid":
        p0 = parse_customer_message(turns[0])
        p1 = parse_customer_message(turns[1], current_state="AWAITING_FINAL_CONFIRMATION")
        ok = p0.intent == "prepaid" and p1.intent == "confirm"
    elif act == "rto":
        p0 = parse_customer_message(turns[0])
        p1 = parse_customer_message(turns[1], current_state="AWAITING_FINAL_CONFIRMATION")
        ok = p0.intent in ("refuse", "not_ordered") and p1.intent == "confirm"
    elif act == "reattempt":
        p0 = parse_customer_message(turns[0])
        p1 = parse_customer_message(turns[1], current_state="AWAITING_FINAL_CONFIRMATION")
        ok = (
            p0.intent == "reattempt"
            and p0.day_offset == gold["day_offset"]
            and p0.slot == gold["slot"]
            and p1.intent == "confirm"
        )
    elif act == "address_update":
        p0 = parse_customer_message(turns[0])
        if gold.get("must_reject_pincode"):
            p1 = parse_customer_message(turns[1], current_state="VALIDATING_PINCODE")
            p2 = parse_customer_message(turns[2], current_state="AWAITING_FINAL_CONFIRMATION")
            ok = (
                p0.raw_pincode_candidate == gold["must_reject_pincode"]
                and p0.line1 == gold["line1"]
                and p0.landmark == gold["landmark"]
                and p1.pincode == gold["pincode"]
                and p2.intent == "confirm"
            )
        else:
            p1 = parse_customer_message(turns[1], current_state="AWAITING_FINAL_CONFIRMATION")
            ok = (
                p0.intent == "address_update"
                and p0.line1 == gold["line1"]
                and p0.landmark == gold["landmark"]
                and p0.pincode == gold["pincode"]
                and p1.intent == "confirm"
            )
    else:
        ok = False

    if ok:
        passed += 1
        by_action_pass[act] += 1
    else:
        failed.append((c["conversation_id"], act, c["language"], turns, gold, parse_customer_message(turns[0]) if turns else None))

print(f"GOLD 300-CONVERSATION EVAL: {passed}/{len(convs)} ({passed/len(convs)*100:.2f}%)")
for a in sorted(by_action):
    print(f"  {a:18s}: {by_action_pass[a]:3d}/{by_action[a]:3d}")

if failed:
    print(f"\nFIRST {min(10, len(failed))} FAILURES:")
    for item in failed[:10]:
        print(" ", item[0], item[1], item[2], item[3], "GOLD:", item[4], "PARSED:", item[5])
    sys.exit(1)
