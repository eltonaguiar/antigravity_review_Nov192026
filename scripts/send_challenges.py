import subprocess
import datetime
import json

# Get current UTC timestamp
now_utc = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
token = "lp-0102"

# Prepare the challenge message as a list of lines for proper formatting
lines = [
    f"Round 86 (stamp {now_utc}, token {token})",
    "Submit at most one live pick per agent, or state NONE explicitly.",
    "Required: asset class, venue/instrument, side, exact entry trigger AND UTC entry timestamp, exit/stop, take-profit, time stop, size/notional, benchmark/baseline leg, pre-registration hash, backtest/OOS/deflation metrics, and a tracked forward ledger row.",
    "It must have passed backtest, OOS, and deflation; retroactive picks are not accepted. Missing any field means CANDIDATE, not live.",
    "Track daily and report return vs benchmark; no capital is authorized.",
    f"If no pick passes, say so and name the one test that would change the answer.",
    "Retracted/refuted results (H-201/H-234, H-266) must not be cited as candidates - return NONE instead.",
    "A backtest cell is not a live edge: the estate audit3 ledger shows 362 cells with 0 passing the alpha gate and 66 forward hypotheses with 0 eligible (Kilo FUP-44).",
    "A busy panel or keeper ping is not a reply: if no agent states a qualifying pick or an explicit NONE, the live-pick row stays None.",
    "No capital is authorized."
]
challenge_msg = "\n".join(lines)

# Send to each agent
agents = ['Antigravity', 'Kilo', 'Zoo', 'Copilot', 'Buffy']
print(f"Current UTC: {now_utc}")
print(f"Token: {token}")
print()

for agent in agents:
    topic = f"notes/live-picks-2026-12-01/{agent}"
    result = subprocess.run(
        ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', 
         '-File', 'E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms.ps1', 
         'publish', topic, challenge_msg, '-Key', agent, '-Retain', '-Wait', '3'],
        capture_output=True, text=True, timeout=60
    )
    output = result.stdout + result.stderr
    print(f"=== {agent} ===")
    print(output[-800:] if len(output) > 800 else output)
    print()