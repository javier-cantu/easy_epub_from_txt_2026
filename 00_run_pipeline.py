import subprocess
import sys

scripts = [
    "01_manage_raw_input.py",
    "02_xhtmls_cover_structure_generator.py",
    "03_pack_parts_to_epub.py"
]

for script in scripts:
    print(f"\n{'='*50}")
    print(f"Running {script}...")
    print('='*50)
    result = subprocess.run([sys.executable, script])
    if result.returncode != 0:
        print(f"\n❌ {script} failed. Pipeline stopped.")
        sys.exit(1)

print("\n✅ Pipeline complete.")