"""Join everyone's questions and split them: 1 in 3 for tuning (dev), the rest for the final test.

python -m evaluation.combine_questions samples/retrieval_questions.json samples/questions_manar.json ...
"""

import json
import sys
from pathlib import Path

cases = [case for name in sys.argv[1:] for case in json.loads(Path(name).read_text(encoding="utf-8"))]
ids = [case["id"] for case in cases]
repeated = sorted({i for i in ids if ids.count(i) > 1})
if repeated:
    sys.exit(f"These ids are used twice: {', '.join(repeated)}")
# Split both kinds the same way, so each file has questions with and without an answer.
dev, test = [], []
for group in ([c for c in cases if c["evidence"]], [c for c in cases if not c["evidence"]]):
    dev += group[::3]
    test += [case for number, case in enumerate(group) if number % 3]
for name, part in (("dev", dev), ("test", test)):
    text = json.dumps(part, indent=2, ensure_ascii=False)
    Path(f"samples/questions_{name}.json").write_text(text + "\n", encoding="utf-8")
print(f"{len(dev)} questions for tuning, {len(test)} for the final test")
