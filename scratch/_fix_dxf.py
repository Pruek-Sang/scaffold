"""Fix DXF generator broken xdata patterns and remove stubs."""
import re

with open('src/backend/app/services/generators/dxf_generator.py', encoding='utf-8') as f:
    content = f.read()

# Fix broken xdata patterns
broken = 'self.doc.appids.get(APPID_SCAFFOLD) if hasattr(self, "doc") else None or msp.doc.appids.get(APPID_SCAFFOLD)'
fixed = 'APPID_SCAFFOLD'
count = content.count(broken)
print(f"Replacing {count} broken xdata patterns")
content = content.replace(broken, fixed)

# Remove ArchContributor stub
arch_pattern = r'class ArchContributor:\n\s+"""Draws walls, rooms, grids, and dimensions\."""\n\n\s+def contribute\(\n\s+self,\n\s+msp: Any,\n\s+floor: Any,\n\s+offset_x: float,\n\s+offset_y: float,\n\s+audit_tag: str,\n\s+object_counter: int,\n\s+\) -> int:\n\s+return object_counter\n'
arch_match = re.search(arch_pattern, content)
if arch_match:
    print(f"Removing ArchContributor stub")
    content = content[:arch_match.start()] + content[arch_match.end():]
else:
    print("ArchContributor stub not found (may already be removed)")

with open('src/backend/app/services/generators/dxf_generator.py', 'w', encoding='utf-8') as f:
    f.write(content)

# Verify
with open('src/backend/app/services/generators/dxf_generator.py', encoding='utf-8') as f:
    content2 = f.read()
remaining = content2.count(broken)
print(f"Remaining broken patterns: {remaining}")
print(f"ArchContributor present: {'class ArchContributor' in content2}")
