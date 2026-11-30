from harness_core.kernel.context import estimate_tokens
from harness_core.kernel.memory import MEMORY, USER, MemoryFiles, MemoryLayer


def test_empty_memory_adds_nothing(tmp_path):
    layer = MemoryLayer(MemoryFiles(tmp_path))
    assert layer.render() == "" and layer.message() is None
    assert layer.with_task("do it") == "do it"


def test_both_files_rendered_user_first_with_labels(tmp_path):
    files = MemoryFiles(tmp_path)
    files.append(MEMORY, "agent note")
    files.append(USER, "user note")
    out = MemoryLayer(files).render()
    assert out.index("user note") < out.index("agent note")
    assert "USER.md" in out and "MEMORY.md" in out
    msg = MemoryLayer(files).message()
    assert msg["role"] == "user" and msg["content"] == out


def test_budget_drops_oldest_entries_first_and_says_so(tmp_path):
    files = MemoryFiles(tmp_path, max_chars=100_000)
    for i in range(60):
        files.append(MEMORY, f"note-{i:02d} " + "w" * 60)
    layer = MemoryLayer(files, budget_tokens=200)
    out = layer.render()
    assert "note-59" in out and "note-00" not in out and "older entries omitted" in out
    assert estimate_tokens([{"content": out}]) < 400  # bounded; wrapper adds a small constant
    assert estimate_tokens([{"content": layer.render()}]) < estimate_tokens(
        [{"content": MemoryLayer(files, budget_tokens=5000).render()}]
    )


def test_user_notes_come_first_and_leave_the_rest_for_memory(tmp_path):
    files = MemoryFiles(tmp_path, max_chars=100_000)
    for i in range(30):
        files.append(USER, f"u{i:02d} " + "q" * 80)
    files.append(MEMORY, "agent note")
    out = MemoryLayer(files, budget_tokens=100).render()
    assert "u29" in out and "agent note" not in out
