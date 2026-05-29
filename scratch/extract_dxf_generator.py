import json
from pathlib import Path

app_data = Path("C:/Users/Welcome/.gemini/antigravity/brain/84bafee4-e731-452e-9f22-e16f5650092b")
transcript_path = app_data / ".system_generated" / "logs" / "transcript.jsonl"

if not transcript_path.exists():
    print("Transcript not found at:", transcript_path)
    exit(1)

print("Reading transcript...")
with open(transcript_path, "r", encoding="utf-8", errors="replace") as f:
    for line in f:
        if "dxf_generator.py" in line:
            try:
                data = json.loads(line)
                step_idx = data.get('step_index')
                tool_calls = data.get("tool_calls", [])
                source = data.get("source", "")
                type_ = data.get("type", "")
                
                print(f"Step {step_idx}: source={source}, type={type_}")
                for tc in tool_calls:
                    name = tc.get("name")
                    args = tc.get("args", {})
                    target = args.get("TargetFile", "") or args.get("AbsolutePath", "") or args.get("CommandLine", "")
                    print(f"  Tool: {name}, target={target}")
            except Exception as e:
                pass
