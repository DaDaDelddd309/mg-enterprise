"""验证 P1-007 FileOperator."""

import sys
import time
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.file import FileOperator

fo = FileOperator()

# 1. exists
r = fo.exists(r"D:\MG_MGX\README.md")
print(f"1. exists: {r.data}")

# 2. read_text
r = fo.read_text(r"D:\MG_MGX\README.md")
text_preview = r.data["text"][:100].replace("\n", " ")
print(f"2. read_text: size={r.data['size']}, preview={text_preview!r}...")

# 3. write_text (原子)
test_file = Path(r"D:\MG_MGX\outputs\test_file_op.txt")
test_file.parent.mkdir(parents=True, exist_ok=True)
r = fo.write_text(test_file, "Hello, MG_MGX!\nThis is a test.\n")
print(f"3. write_text: {r.data}")

# 4. append
r = fo.append_text(test_file, "Appended line.\n")
print(f"4. append_text: {r.data}")

# 5. read 验证
r = fo.read_text(test_file)
print(f"5. read after append: {r.data['text']!r}")

# 6. size & hash
r = fo.size(test_file)
print(f"6. size: {r.data['size']} bytes")
r = fo.hash(test_file)
print(f"7. hash: {r.data['hash'][:16]}... ({r.data['algo']})")

# 8. list_dir
r = fo.list_dir(r"D:\MG_MGX\mg", "*.py")
print(f"8. list_dir mg/*.py: count={r.data['count']}")

# 9. search
r = fo.search(r"D:\MG_MGX\mg", "*.py", content_pattern="Operator", max_results=10)
print(f"9. search: count={r.data['count']}, sample={[p.name for p in r.data['results'][:3]]}")

# 10. 软删除 (到回收站)
r = fo.delete_to_trash(test_file)
print(f"10. delete_to_trash: {r.data}")
print(f"    exists after delete: {test_file.exists()}")

print("\n=== P1-007 OK ===")
