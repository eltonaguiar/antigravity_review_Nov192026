"""Bootstrap script for Rise of the Claw state file.

Copies a minimal seed from audit_dashboard/data/seeds/claudes_test_state_min.json
to audit_dashboard/data/claudes_test_state.json, ensuring the state file always
exists with valid minimal data so the quality gate never fails with FileNotFoundError.
"""
import json
import os

SEED_PATH = os.path.join(os.path.dirname(__file__), '..', 'audit_dashboard', 'data', 'seeds', 'claudes_test_state_min.json')
TARGET_PATH = os.path.join(os.path.dirname(__file__), '..', 'audit_dashboard', 'data', 'claudes_test_state.json')

def bootstrap():
    """Copy minimal seed to state file, ensuring the quality gate always has data."""
    # Ensure target directory exists
    os.makedirs(os.path.dirname(TARGET_PATH), exist_ok=True)

    # Read the minimal seed
    with open(SEED_PATH, 'r') as f:
        seed_data = json.load(f)

    # Write the seed as the state file
    with open(TARGET_PATH, 'w') as f:
        json.dump(seed_data, f)

    print(f"Bootstrapped claudes_test_state.json from seed ({os.path.getsize(SEED_PATH)}B)")

if __name__ == '__main__':
    bootstrap()
