"""CLI worker for the synthetic CRM; no external requests."""
import argparse
import time
from gateway import env_store, work_once

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--outage", action="store_true", help="Simulate CRM outage")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    store = env_store()
    store.setup()
    def deliver(eid, body):
        if args.outage:
            raise OSError("synthetic CRM outage")
        store.write_mock_crm(eid, body)
    while True:
        outcome = work_once(store, deliver)
        print(outcome, flush=True)
        if args.once:
            break
        time.sleep(0.5 if outcome == "idle" else 0.1)

if __name__ == "__main__":
    main()
