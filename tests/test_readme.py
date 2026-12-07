import re
from pathlib import Path

README = Path(__file__).resolve().parents[1] / "README.md"
PYTHON_EXAMPLES = re.compile(r"^```python[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)


def test_readme_python_examples_run():
    examples = PYTHON_EXAMPLES.findall(README.read_text(encoding="utf-8"))
    assert examples, "README.md should contain a Python example"

    for number, example in enumerate(examples, start=1):
        code = compile(example, f"README.md Python example {number}", "exec")
        exec(code, {})
