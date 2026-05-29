import json
from pathlib import Path

app_data = Path("C:/Users/Welcome/.gemini/antigravity/brain/84bafee4-e731-452e-9f22-e16f5650092b")
transcript_path = app_data / ".system_generated" / "logs" / "transcript.jsonl"

with open(transcript_path, "r", encoding="utf-8", errors="replace") as f:
    for line in f:
        try:
            data = json.loads(line)
            if data.get('step_index') == 1902:
                print("Step 1902 details:")
                print(json.dumps(data, indent=2))
        except Exception:
            pass
