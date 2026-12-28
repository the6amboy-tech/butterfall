from butterfly.brain import prompt
from butterfly.safety.gate import normalize_for_deny
from butterfly.tasks import TaskStore
from butterfly.types import Frame


def test_static_template_is_reused_but_language_and_modes_are_per_turn():
    prompt._template.cache_clear()
    english = prompt.system_prompt(platform="macos", visible_drive=True, app_client=True)
    other = prompt.system_prompt(platform="macos", visible_drive=True, app_client=True, language="fr")
    assert other != english
    assert prompt._template.cache_info().hits == 1
    assert prompt.system_prompt(platform="windows") != english
    assert prompt.system_prompt(platform="macos", guide=True) != english
    assert prompt.system_prompt(platform="macos", visible_drive=True, app_client=True) == english


def test_session_planning_does_not_scan_unrelated_completed_history():
    store = TaskStore()
    try:
        store.db.executemany(
            "INSERT INTO tasks(title,status,created,updated) VALUES (?, 'done', 1, 1)",
            [(str(i),) for i in range(3000)],
        )
        current = store.add("Active request")
        store.db.set_progress_handler(lambda: 1, 1000)
        assert store.active() == current
        assert store.planner_summary() == f"#{current.id} [active] Active request"
    finally:
        store.close()


def test_plain_text_normalization_preserves_input_and_quotes_still_normalize():
    for sample in ["", "a " * 1000, "Two lines\nAnother one", "a|b", "Bonjour 👋", "Málaga"]:
        assert normalize_for_deny(sample) == sample
    assert normalize_for_deny("'hello'") == "hello"
    assert normalize_for_deny("hello$IFSworld") == "hello world"


def test_long_request_is_in_full_once_and_corrections_are_preserved():
    task = "Check the six boxes in Preview, " * 10 + "then save."
    store = TaskStore()
    try:
        active = store.add(task)
        queued = store.add("Open Finder")
        summary = store.planner_summary(current_request=task)
        assert f"#{active.id} [active]" in summary and f"#{queued.id} [queued] Open Finder" in summary
        assert task in store.planner_summary(current_request=task + " Wait!")
        assert task in store.summary()
        parts = dict(
            task=task,
            frame=Frame(b"", 100, 80, 0),
            turn=1,
            max_turns=4,
            held="",
            confirmed=[],
            feedback=[],
            tasks_summary=summary,
        )
        text = prompt.build_context(**parts, transcript=[task])
        assert text.startswith("Task: " + task) and text.count(task) == 1
        assert task + " Wait!" in prompt.build_context(**parts, transcript=[task + " Wait!"])
        assert "Wait! | " + task in prompt.build_context(**parts, transcript=["Wait!", task])
    finally:
        store.close()
