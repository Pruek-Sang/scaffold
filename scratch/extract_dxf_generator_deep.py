import json
from pathlib import Path

app_data = Path("C:/Users/Welcome/.gemini/antigravity/brain/84bafee4-e731-452e-9f22-e16f5650092b")
transcript_path = app_data / ".system_generated" / "logs" / "transcript.jsonl"

with open(transcript_path, "r", encoding="utf-8", errors="replace") as f:
    for line in f:
        if "dxf_generator.py" in line:
            try:
                data = json.loads(line)
                step_idx = data.get('step_index')
                tc_names = [tc.get("name") for tc in data.get("tool_calls", [])]
                print(f"Step {step_idx}: tc={tc_names}, type={data.get('type')}, source={data.get('source')}")
            except Exception:
                pass
