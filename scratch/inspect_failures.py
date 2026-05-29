with open("C:/Users/Welcome/.gemini/antigravity/brain/84bafee4-e731-452e-9f22-e16f5650092b/.system_generated/tasks/task-2950.log", encoding="utf-8", errors="replace") as f:
    lines = f.readlines()

in_failures = False
failure_lines = []
for line in lines:
    if "FAILURES" in line:
        in_failures = True
    if in_failures:
        failure_lines.append(line)

print("".join(failure_lines[:150]))
